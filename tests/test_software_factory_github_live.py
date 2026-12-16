
from small_software_factory.agents.software_factory import (
    run_software_factory,
)


def test_software_factory_github_live():
    ticket = """
    Add a new function called multiply(a, b) to app.py.

    Requirements:
    1. The function must return the product of a and b.
    2. It must support integers and floating-point numbers.
    3. Add automated pytest tests for the function.
    4. Do not modify unrelated functionality.
    """

    result = run_software_factory(
        ticket=ticket,
        github_owner="happinesschibuzor",
        github_repository="software-factory-test",
        github_base_branch="main",
        max_repair_attempts=2,
    )

    print("\n========== LIVE GITHUB WORKFLOW RESULT ==========")
    print("Status:", result["status"])
    print("Branch:", result.get("branch"))
    print("Commit:", result.get("commit"))
    print("GitHub push:", result.get("github_push"))
    print("Pull Request:", result.get("pull_request"))
    print("Recovery path:", result.get("recovery_path"))
    print("Error:", result.get("error"))

    assert result["status"] == "passed"
    assert result["github_push"] is not None
    assert result["pull_request"] is not None

    assert result["github_push"]["pushed"] is True
    assert result["pull_request"]["state"] == "open"
