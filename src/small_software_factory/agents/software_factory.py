
import shutil
import tempfile
from pathlib import Path

from small_software_factory.agents.acceptance_validator import (
    validate_acceptance_criteria,
)
from small_software_factory.agents.change_reviewer import review_changes
from small_software_factory.agents.coding_agent import run_coding_agent
from small_software_factory.git_manager import (
    commit_changes,
    create_feature_branch,
    generate_branch_name,
    get_change_report,
    initialize_git_repository,
)
from small_software_factory.github_client import GitHubClient
from small_software_factory.sandbox.docker_manager import DockerSandbox
from small_software_factory.sandbox.test_runner import run_python_tests


def _validate_inputs(
    ticket: str,
    repository_path: str | None,
    max_repair_attempts: int,
    github_owner: str | None,
    github_repository: str | None,
    github_base_branch: str,
) -> bool:
    """Validate inputs and determine whether GitHub mode is enabled."""

    if not isinstance(ticket, str) or not ticket.strip():
        raise ValueError("Ticket cannot be empty.")

    if (
        not isinstance(max_repair_attempts, int)
        or isinstance(max_repair_attempts, bool)
        or max_repair_attempts < 0
    ):
        raise ValueError(
            "Repair attempts must be a non-negative integer."
        )

    github_mode = (
        github_owner is not None
        or github_repository is not None
    )

    if github_mode:
        if (
            not isinstance(github_owner, str)
            or not github_owner.strip()
        ):
            raise ValueError(
                "GitHub owner is required in GitHub mode."
            )

        if (
            not isinstance(github_repository, str)
            or not github_repository.strip()
        ):
            raise ValueError(
                "GitHub repository is required in GitHub mode."
            )

        if repository_path is not None:
            raise ValueError(
                "Do not provide repository_path in GitHub mode."
            )

        if (
            not isinstance(github_base_branch, str)
            or not github_base_branch.strip()
            or github_base_branch.startswith("-")
            or "\x00" in github_base_branch
        ):
            raise ValueError("Invalid GitHub base branch.")

    else:
        if (
            not isinstance(repository_path, str)
            or not repository_path.strip()
        ):
            raise ValueError(
                "Repository path is required in local mode."
            )

    return github_mode


def _build_repair_ticket(
    ticket: str,
    test_result: dict,
    validation: dict,
) -> str:
    """Build explicit, evidence-based instructions for repairing failed checks."""

    exit_code = test_result.get("exit_code")
    stdout = test_result.get("stdout", "")
    stderr = test_result.get("stderr", "")

    no_tests_collected = (
        exit_code == 5
        or "collected 0 items" in str(stdout).lower()
        or "no tests ran" in str(stdout).lower()
    )

    if no_tests_collected:
        test_diagnosis = """
CRITICAL TEST-DISCOVERY FAILURE:

Pytest did not discover any tests (pytest exit code 5 / zero tests collected).
This is not a successful test run and must not be treated as a minor test
configuration issue.

You must:
1. Inspect the complete current repository file list.
2. Inspect the README and any relevant project/configuration files.
3. Determine whether the requested implementation exists. Do not assume it
   exists merely because the repository contains a README.
4. Implement every requirement in the ORIGINAL ticket.
5. Create the missing implementation file(s) when the repository has no
   suitable implementation. Do not wait for an existing source file.
6. Create at least one correctly named pytest test module (for example,
   test_<feature>.py or tests/test_<feature>.py) containing meaningful tests
   for the requested behavior.
7. Use the available write_file / replace_in_file tools to make real changes.
8. After writing, call list_files and read_file on the files you created or
   modified to verify that the implementation and tests were actually saved.

Do not respond with a completion summary after only inspecting files.
Unless the original ticket is already fully implemented and tests are present,
you must make the necessary file changes before returning.
"""
    else:
        test_diagnosis = """
TEST-DIAGNOSIS:
Use the exact test output below to identify the failing tests and relevant
implementation defects. Make the smallest changes that satisfy the original
ticket, then verify the changed files by reading them back.
"""

    return f"""
You are repairing an implementation in the repository. The original ticket
remains the source of truth. Do not replace it with a narrower interpretation.

ORIGINAL SOFTWARE DEVELOPMENT TICKET:
{ticket}

LATEST TEST RESULTS:
Exit code: {exit_code}

Standard output:
{stdout}

Standard error:
{stderr}

ACCEPTANCE VALIDATION:
Overall status: {validation.get("status")}
Validation summary: {validation.get("summary")}
Individual criteria: {validation.get("criteria")}

{test_diagnosis}

REQUIRED WORKFLOW:
1. Inspect the current repository with list_files.
2. Read relevant implementation, tests, README, and project configuration.
3. Map each original ticket requirement to a concrete implementation change
   and a corresponding test.
4. Implement missing functionality; create files if they do not exist.
5. Add or update meaningful automated pytest tests for the requirements.
6. Preserve existing behavior and tests. Never weaken or delete tests merely
   to make the suite pass.
7. Use repository tools to write the changes. You cannot execute shell
   commands or run pytest.
8. Read back every changed file and list the repository again to verify that
   the changes were saved.
9. Report exactly what changed and any requirements you could not satisfy.

IMPORTANT:
- Inspection alone is not implementation.
- A README-only repository is not a reason to stop. Create the required source
  and test files when the ticket calls for them.
- Do not claim that tests passed; the external test runner will execute them.
- Do not return a success summary if you have not made the required changes,
  unless you can point to existing code and tests that already satisfy every
  requirement.

Make only changes needed for the original ticket.
"""


def _build_pull_request_body(
    ticket: str,
    implementation: str,
    test_results: list,
    validation: dict,
    review: dict,
    commit_hash: str,
) -> str:
    """Build a detailed Pull Request description."""

    test_summary = "\n".join(
        f"- Execution {index}: {result.get('status', 'unknown')}"
        for index, result in enumerate(test_results, start=1)
    )

    return f"""## Summary

{ticket.strip()}

## Implementation

{implementation or "Implementation completed."}

## Test Results

{test_summary or "No test results available."}

## Acceptance Validation

Status: {validation.get("status", "unknown")}

{validation.get("summary", "No validation summary available.")}

## Code Review

Status: {review.get("status", "unknown")}

{review.get("summary", "No review summary available.")}

## Commit

`{commit_hash}`

---

This Pull Request was generated by Small Software Factory.
"""


def _preserve_recovery_workspace(workspace: Path) -> str:
    """
    Copy a failed GitHub push workspace to a persistent local directory.

    The Docker sandbox can then be cleaned without losing the commit.
    """

    recovery_root = (
        Path.home() / "software-factory-recovery"
    )

    recovery_root.mkdir(
        parents=True,
        exist_ok=True,
    )

    recovery_directory = Path(
        tempfile.mkdtemp(
            prefix="failed-github-push-",
            dir=str(recovery_root),
        )
    )

    recovery_repository = recovery_directory / "repository"

    shutil.copytree(
        workspace,
        recovery_repository,
    )

    return str(recovery_repository)


def run_software_factory(
    ticket: str,
    repository_path: str | None = None,
    max_repair_attempts: int = 2,
    github_owner: str | None = None,
    github_repository: str | None = None,
    github_base_branch: str = "main",
) -> dict:
    """
    Implement a software ticket in an isolated workspace.

    Local mode:
        - Copy the supplied local repository.
        - Initialize Git.
        - Implement, test, validate, review, and commit changes.

    GitHub mode:
        - Clone the specified GitHub repository.
        - Preserve its Git history.
        - Implement, test, validate, review, and commit changes.
        - Push the feature branch.
        - Open a Pull Request.

    The original repository is never modified directly.
    """

    github_mode = _validate_inputs(
        ticket=ticket,
        repository_path=repository_path,
        max_repair_attempts=max_repair_attempts,
        github_owner=github_owner,
        github_repository=github_repository,
        github_base_branch=github_base_branch,
    )

    github_client = (
        GitHubClient()
        if github_mode
        else None
    )

    sandbox = DockerSandbox(
        image="software-factory-python:latest",
        timeout=300,
    )

    report = {
        "status": "failed",
        "source": "github" if github_mode else "local",
        "ticket": ticket,
        "github_repository": (
            f"{github_owner}/{github_repository}"
            if github_mode
            else None
        ),
        "implementation": None,
        "repair_attempts": 0,
        "test_results": [],
        "acceptance_validation": None,
        "git_changes": None,
        "change_review": None,
        "reviewed_diff_sha256": None,
        "branch": None,
        "commit": None,
        "github_push": None,
        "pull_request": None,
        "recovery_path": None,
        "error": None,
    }

    try:
        # 1. Prepare the source repository.

        if github_mode:
            print(
                "\n[SOFTWARE FACTORY] "
                "Cloning GitHub repository..."
            )

            with tempfile.TemporaryDirectory(
                prefix="software-factory-clone-"
            ) as clone_directory:

                clone_path = (
                    Path(clone_directory) / "repository"
                )

                clone_result = github_client.clone_repository(
                    owner=github_owner,
                    repository=github_repository,
                    destination=str(clone_path),
                    branch=github_base_branch,
                )

                if not clone_result.get("cloned"):
                    raise RuntimeError(
                        "GitHub repository cloning failed."
                    )

                print(
                    "[SOFTWARE FACTORY] "
                    "GitHub repository cloned."
                )

                workspace = Path(
                    sandbox.create_workspace(
                        str(clone_path),
                        preserve_git=True,
                    )
                ).resolve()

            if not (workspace / ".git").exists():
                raise RuntimeError(
                    "Git metadata was not preserved in the workspace."
                )

            print(
                "[SOFTWARE FACTORY] "
                "Git history preserved."
            )

        else:
            print(
                "\n[SOFTWARE FACTORY] "
                "Creating local repository workspace..."
            )

            workspace = Path(
                sandbox.create_workspace(repository_path)
            ).resolve()

            print(
                "\n[SOFTWARE FACTORY] "
                "Initializing Git repository..."
            )

            git_message = initialize_git_repository(
                str(workspace)
            )

            print(
                f"[SOFTWARE FACTORY] {git_message}"
            )

        print(
            "\n[SOFTWARE FACTORY] Workspace created."
        )
        print(
            f"[SOFTWARE FACTORY] Workspace path: {workspace}"
        )

        # 2. Start Docker.

        sandbox.start_container()

        print(
            "\n[SOFTWARE FACTORY] Docker container started."
        )

        # 3. Implement the original ticket.

        implementation = run_coding_agent(
            ticket=ticket,
            repository_path=str(workspace),
        )

        report["implementation"] = implementation

        print(
            "\n[SOFTWARE FACTORY] "
            "Initial implementation completed."
        )

        # 4. Test, validate, and repair.

        for attempt in range(max_repair_attempts + 1):

            print(
                f"\n[SOFTWARE FACTORY] "
                f"Running tests (execution {attempt + 1})..."
            )

            try:
                test_result = run_python_tests(sandbox)

                print("\n========== TEST STDOUT ==========")
                print(test_result.get("stdout"))

                print("\n========== TEST STDERR ==========")
                print(test_result.get("stderr"))

                print("\n========== TEST EXIT CODE ==========")
                print(test_result.get("exit_code"))

            except TimeoutError as error:
                test_result = {
                    "status": "failed",
                    "exit_code": 124,
                    "stdout": "",
                    "stderr": str(error),
                    "timed_out": True,
                }

            report["test_results"].append(test_result)

            print(
                f"[SOFTWARE FACTORY] "
                f"Test status: {test_result['status']}"
            )

            print(
                "\n[SOFTWARE FACTORY] "
                "Validating acceptance criteria..."
            )

            validation = validate_acceptance_criteria(
                ticket=ticket,
                repository_path=str(workspace),
                implementation_summary=report["implementation"],
                test_results=[test_result],
            )

            report["acceptance_validation"] = validation

            print(
                "[SOFTWARE FACTORY] "
                f"Acceptance status: {validation['status']}"
            )

            if (
                test_result["status"] == "passed"
                and validation["status"] == "passed"
            ):
                report["status"] = "passed"

                print(
                    "\n[SOFTWARE FACTORY] "
                    "Tests and acceptance validation passed."
                )

                break

            if attempt >= max_repair_attempts:
                print(
                    "\n[SOFTWARE FACTORY] "
                    "Maximum repair attempts reached."
                )
                break

            report["repair_attempts"] += 1

            print(
                f"\n[SOFTWARE FACTORY] "
                f"Repair attempt {report['repair_attempts']}..."
            )

            repair_ticket = _build_repair_ticket(
                ticket=ticket,
                test_result=test_result,
                validation=validation,
            )

            repair_result = run_coding_agent(
                ticket=repair_ticket,
                repository_path=str(workspace),
            )

            report["implementation"] += (
                f"\n\nREPAIR ATTEMPT "
                f"{report['repair_attempts']}:\n"
                f"{repair_result}"
            )

        # 5. Generate Git change report.

        print(
            "\n[SOFTWARE FACTORY] "
            "Generating Git change report..."
        )

        git_report = get_change_report(str(workspace))

        report["git_changes"] = git_report

        print(
            "\n[SOFTWARE FACTORY] Git Change Summary:"
        )

        print(
            f"Total changed files: "
            f"{git_report['total_changes']}"
        )

        for change_type, files in git_report["changes"].items():
            if files:
                print(f"\n{change_type.upper()}:")

                for file_path in files:
                    print(f"  - {file_path}")

        print("\n[SOFTWARE FACTORY] Git Diff:")
        print(git_report["diff"])

        # 6. Review the changes.

        print(
            "\n[SOFTWARE FACTORY] "
            "Checking whether changes are reviewable..."
        )

        if not git_report["reviewable"]:
            reasons = git_report.get(
                "manual_review_reasons",
                [],
            )

            review = {
                "status": "needs_review",
                "summary": (
                    "Some changes cannot be safely reviewed automatically."
                ),
                "scope_assessment": (
                    "Automated review and commit have been blocked."
                ),
                "reviewed_files": [],
                "findings": [],
                "error": "; ".join(reasons),
            }

            print(
                "\n[SOFTWARE FACTORY] "
                "Automatic review blocked."
            )

            for reason in reasons:
                print(f"  - {reason}")

        elif not git_report["has_changes"]:
            review = {
                "status": "needs_review",
                "summary": "No Git changes were detected.",
                "scope_assessment": (
                    "No changes available to review."
                ),
                "reviewed_files": [],
                "findings": [],
            }

        else:
            print(
                "\n[SOFTWARE FACTORY] "
                "Starting independent change review..."
            )

            try:
                review = review_changes(
                    ticket=ticket,
                    git_report=git_report,
                    implementation_summary=(
                        report["implementation"] or ""
                    ),
                )

            except Exception as error:  # noqa: BLE001 - Review failures must block commits and require human review.
                review = {
                    "status": "needs_review",
                    "summary": (
                        "Automatic change review failed. "
                        "Human review is required."
                    ),
                    "scope_assessment": (
                        "Review could not be completed."
                    ),
                    "reviewed_files": [],
                    "findings": [],
                    "error": (
                        f"{type(error).__name__}: {error}"
                    ),
                }

        report["change_review"] = review

        print(
            "\n[SOFTWARE FACTORY] "
            f"Change review status: {review['status']}"
        )

        print(f"[REVIEW] {review['summary']}")

        # 7. Approval gates.

        if report["status"] != "passed":
            print(
                "\n[SOFTWARE FACTORY] "
                "Commit blocked: tests or acceptance validation failed."
            )

        elif not git_report["reviewable"]:
            report["status"] = "needs_review"

            print(
                "\n[SOFTWARE FACTORY] "
                "Commit blocked: changes are not safely reviewable."
            )

        elif not git_report["has_changes"]:
            report["status"] = "needs_review"

            print(
                "\n[SOFTWARE FACTORY] "
                "Commit blocked: no changes were detected."
            )

        elif review["status"] == "rejected":
            report["status"] = "rejected"

            print(
                "\n[SOFTWARE FACTORY] "
                "Commit blocked: changes were rejected."
            )

        elif review["status"] != "approved":
            report["status"] = "needs_review"

            print(
                "\n[SOFTWARE FACTORY] "
                "Commit blocked: changes were not approved."
            )

        else:
            changed_paths = set(git_report["changed_paths"])

            reviewed_files = review.get("reviewed_files", [])

            if (
                not isinstance(reviewed_files, list)
                or not all(
                    isinstance(path, str) and path.strip()
                    for path in reviewed_files
                )
            ):
                reviewed_paths = set()

            else:
                reviewed_paths = set(reviewed_files)

            if (
                not reviewed_paths
                or len(reviewed_paths) != len(reviewed_files)
                or reviewed_paths != changed_paths
            ):
                report["status"] = "needs_review"

                print(
                    "\n[SOFTWARE FACTORY] "
                    "Commit blocked: reviewed files do not exactly "
                    "match the changed files."
                )

            else:
                reviewed_diff_sha256 = git_report["diff_sha256"]

                report["reviewed_diff_sha256"] = (
                    reviewed_diff_sha256
                )

                print(
                    "\n[SOFTWARE FACTORY] "
                    f"Reviewed diff SHA-256: "
                    f"{reviewed_diff_sha256}"
                )

                # 8. Create feature branch.

                branch_name = generate_branch_name(ticket)

                print(
                    "\n[SOFTWARE FACTORY] "
                    f"Creating feature branch: {branch_name}"
                )

                branch = create_feature_branch(
                    str(workspace),
                    branch_name,
                )

                report["branch"] = branch

                # 9. Commit only the exact reviewed diff.

                print(
                    "\n[SOFTWARE FACTORY] "
                    "Verifying reviewed changes and committing..."
                )

                try:
                    commit_result = commit_changes(
                        repository_path=str(workspace),
                        commit_message=f"feat: {ticket.strip()}",
                        file_paths=reviewed_files,
                        expected_diff_sha256=reviewed_diff_sha256,
                    )

                except ValueError as error:
                    report["status"] = "needs_review"
                    report["error"] = str(error)

                    print(
                        "\n[SOFTWARE FACTORY] "
                        f"Commit blocked: {error}"
                    )

                else:
                    report["commit"] = commit_result

                    print(
                        "\n[SOFTWARE FACTORY] "
                        f"Commit created: "
                        f"{commit_result['commit_hash']}"
                    )

                    print(
                        "[SOFTWARE FACTORY] "
                        f"Branch: {commit_result['branch']}"
                    )

                    # 10. Push branch to GitHub.

                    if github_mode:
                        print(
                            "\n[SOFTWARE FACTORY] "
                            "Pushing feature branch to GitHub..."
                        )

                        try:
                            push_result = github_client.push_branch(
                                repository_path=str(workspace),
                                owner=github_owner,
                                repository=github_repository,
                                branch=branch,
                            )

                            report["github_push"] = push_result

                            print(
                                "[SOFTWARE FACTORY] "
                                "GitHub push successful."
                            )

                            print(
                                f"[GITHUB] "
                                f"Repository: "
                                f"{github_owner}/{github_repository}"
                            )

                            print(
                                f"[GITHUB] Branch: {branch}"
                            )

                        except Exception as error:  # noqa: BLE001 - Preserve the committed workspace when any push failure occurs.
                            report["status"] = "push_failed"
                            report["error"] = (
                                f"{type(error).__name__}: {error}"
                            )

                            print(
                                "\n[SOFTWARE FACTORY] "
                                "GitHub push failed."
                            )

                            print(
                                f"[GITHUB] Error: {error}"
                            )

                            try:
                                recovery_path = (
                                    _preserve_recovery_workspace(
                                        workspace
                                    )
                                )

                                report["recovery_path"] = recovery_path

                                print(
                                    "[RECOVERY] "
                                    "Committed workspace preserved."
                                )

                                print(
                                    f"[RECOVERY] {recovery_path}"
                                )

                            except Exception as recovery_error:  # noqa: BLE001 - Record recovery failures without hiding the original push error.
                                report["error"] += (
                                    "\nRecovery copy also failed: "
                                    f"{type(recovery_error).__name__}: "
                                    f"{recovery_error}"
                                )

                                print(
                                    "[RECOVERY] "
                                    "Could not preserve workspace: "
                                    f"{recovery_error}"
                                )

                        else:
                            # 11. Create Pull Request.

                            print(
                                "\n[SOFTWARE FACTORY] "
                                "Creating GitHub Pull Request..."
                            )

                            validation = (
                                report["acceptance_validation"] or {}
                            )

                            review = report["change_review"] or {}

                            pr_body = _build_pull_request_body(
                                ticket=ticket,
                                implementation=(
                                    report["implementation"] or ""
                                ),
                                test_results=report["test_results"],
                                validation=validation,
                                review=review,
                                commit_hash=commit_result["commit_hash"],
                            )

                            pr_title = (
                                f"feat: {ticket.strip()}"
                            )[:256]

                            try:
                                pull_request = (
                                    github_client.create_pull_request(
                                        owner=github_owner,
                                        repository=github_repository,
                                        head=branch,
                                        base=github_base_branch,
                                        title=pr_title,
                                        body=pr_body,
                                        draft=False,
                                        maintainer_can_modify=True,
                                    )
                                )

                                report["pull_request"] = pull_request

                                print(
                                    "\n[SOFTWARE FACTORY] "
                                    "Pull Request created successfully."
                                )

                                print(
                                    f"[GITHUB] PR #{pull_request['number']}"
                                )

                                print(
                                    f"[GITHUB] URL: "
                                    f"{pull_request['url']}"
                                )

                            except Exception as error:  # noqa: BLE001 - Report PR failures while preserving the successfully pushed branch.
                                report["status"] = "pr_failed"
                                report["error"] = (
                                    f"{type(error).__name__}: {error}"
                                )

                                print(
                                    "\n[SOFTWARE FACTORY] "
                                    "Branch pushed, but PR creation failed."
                                )

                                print(
                                    f"[GITHUB] Error: {error}"
                                )

        # 12. Final report.

        print(
            "\n[SOFTWARE FACTORY] "
            f"Final status: {report['status']}"
        )

        if report["github_push"]:
            print(
                f"[GITHUB] Branch pushed: {report['branch']}"
            )

        if report["pull_request"]:
            print(
                f"[GITHUB] Pull Request: "
                f"{report['pull_request']['url']}"
            )

        if report["recovery_path"]:
            print(
                f"[RECOVERY] Workspace: "
                f"{report['recovery_path']}"
            )

        return report


    finally:
        sandbox.cleanup()

        print(
            "\n[SOFTWARE FACTORY] Sandbox cleaned up."
        )
