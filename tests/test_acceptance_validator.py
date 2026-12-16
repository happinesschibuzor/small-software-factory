
from pathlib import Path

from small_software_factory.agents import acceptance_validator
from small_software_factory.agents.acceptance_validator import (
    AcceptanceValidation,
    CriterionResult,
    collect_repository_evidence,
    validate_acceptance_criteria,
)


def create_test_repository(repository: Path):
    """Create a small repository for validator testing."""

    (repository / "app.py").write_text(
        "def subtract(a, b):\n"
        "    return a - b\n",
        encoding="utf-8",
    )

    tests_dir = repository / "tests"
    tests_dir.mkdir()

    (tests_dir / "test_app.py").write_text(
        "from app import subtract\n\n"
        "def test_subtract():\n"
        "    assert subtract(5, 3) == 2\n",
        encoding="utf-8",
    )

    (repository / ".env").write_text(
        "SECRET_KEY=do-not-expose\n",
        encoding="utf-8",
    )


def test_collect_repository_evidence(tmp_path):
    create_test_repository(tmp_path)

    evidence = collect_repository_evidence(str(tmp_path))

    assert "app.py" in evidence
    assert "test_app.py" in evidence
    assert "def subtract" in evidence

    # Secret files must not be included.
    assert "do-not-expose" not in evidence
    assert "SECRET_KEY" not in evidence

    print("\nRepository evidence collection passed!")


def test_acceptance_validation_passed(tmp_path, monkeypatch):
    create_test_repository(tmp_path)

    expected_result = AcceptanceValidation(
        criteria=[
            CriterionResult(
                criterion="Add a subtract function.",
                status="satisfied",
                evidence="app.py contains subtract(a, b).",
                explanation="The function implements subtraction.",
            ),
            CriterionResult(
                criterion="Return the difference between two numbers.",
                status="satisfied",
                evidence="The function returns a - b.",
                explanation="The implementation matches the requirement.",
            ),
        ],
        summary="All acceptance criteria are satisfied.",
    )

    class FakeResponse:
        output_parsed = expected_result

    class FakeResponses:
        def parse(self, **kwargs):
            return FakeResponse()

    class FakeClient:
        responses = FakeResponses()

    monkeypatch.setattr(
        acceptance_validator,
        "client",
        FakeClient(),
    )

    result = validate_acceptance_criteria(
        ticket="Add a subtract function that returns the difference.",
        repository_path=str(tmp_path),
        implementation_summary="Added subtract function and tests.",
        test_results=[
            {
                "status": "passed",
                "exit_code": 0,
                "stdout": "2 passed",
                "stderr": "",
            }
        ],
    )

    assert result["status"] == "passed"
    assert result["tests_passed"] is True
    assert len(result["criteria"]) == 2

    print("\nSuccessful acceptance validation passed!")


def test_acceptance_validation_needs_review(tmp_path, monkeypatch):
    create_test_repository(tmp_path)

    expected_result = AcceptanceValidation(
        criteria=[
            CriterionResult(
                criterion="Add a subtract function.",
                status="uncertain",
                evidence="Function exists, but behavior is not fully verified.",
                explanation="Additional evidence is needed.",
            )
        ],
        summary="The requirement needs further review.",
    )

    class FakeResponse:
        output_parsed = expected_result

    class FakeResponses:
        def parse(self, **kwargs):
            return FakeResponse()

    class FakeClient:
        responses = FakeResponses()

    monkeypatch.setattr(
        acceptance_validator,
        "client",
        FakeClient(),
    )

    result = validate_acceptance_criteria(
        ticket="Add a subtract function.",
        repository_path=str(tmp_path),
        implementation_summary="Added subtract function.",
        test_results=[
            {
                "status": "passed",
                "exit_code": 0,
                "stdout": "1 passed",
                "stderr": "",
            }
        ],
    )

    assert result["status"] == "needs_review"
    assert result["criteria"][0]["status"] == "uncertain"

    print("\nNeeds-review validation passed!")


def test_acceptance_validation_fails_when_tests_fail(tmp_path, monkeypatch):
    create_test_repository(tmp_path)

    expected_result = AcceptanceValidation(
        criteria=[
            CriterionResult(
                criterion="Add a subtract function.",
                status="satisfied",
                evidence="Function exists.",
                explanation="The function is present.",
            )
        ],
        summary="The code appears to satisfy the requirement.",
    )

    class FakeResponse:
        output_parsed = expected_result

    class FakeResponses:
        def parse(self, **kwargs):
            return FakeResponse()

    class FakeClient:
        responses = FakeResponses()

    monkeypatch.setattr(
        acceptance_validator,
        "client",
        FakeClient(),
    )

    result = validate_acceptance_criteria(
        ticket="Add a subtract function.",
        repository_path=str(tmp_path),
        implementation_summary="Added subtract function.",
        test_results=[
            {
                "status": "failed",
                "exit_code": 1,
                "stdout": "",
                "stderr": "AssertionError",
            }
        ],
    )

    assert result["status"] == "failed"
    assert result["tests_passed"] is False

    print("\nFailed-test validation passed!")
