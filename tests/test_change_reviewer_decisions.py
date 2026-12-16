
from unittest.mock import MagicMock, patch

from small_software_factory.agents.change_reviewer import (
    review_changes,
)


def valid_git_report():
    return {
        "total_changes": 1,
        "changes": {
            "added": [],
            "modified": ["app.py"],
            "deleted": [],
            "renamed": [],
        },
        "diff": """
diff --git a/app.py b/app.py
--- a/app.py
+++ b/app.py
+def subtract(a, b):
+    return a - b
""",
        "has_changes": True,
    }


def mock_review(status, findings=None):
    review = MagicMock()

    review.model_dump.return_value = {
        "status": status,
        "summary": "Mocked review result.",
        "scope_assessment": "Changes match the ticket.",
        "reviewed_files": ["app.py"],
        "findings": findings or [],
    }

    response = MagicMock()
    response.output_parsed = review

    return response


@patch(
    "small_software_factory.agents.change_reviewer.OpenAI"
)
def test_clean_changes_are_approved(mock_openai):
    client = MagicMock()
    client.responses.parse.return_value = mock_review("approved")

    mock_openai.return_value = client

    result = review_changes(
        ticket="Add a subtract function.",
        git_report=valid_git_report(),
    )

    assert result["status"] == "approved"


@patch(
    "small_software_factory.agents.change_reviewer.OpenAI"
)
def test_high_severity_findings_are_rejected(mock_openai):
    findings = [
        {
            "severity": "high",
            "category": "security",
            "file_path": "app.py",
            "description": "Hardcoded API key.",
            "recommendation": "Move the key into an environment variable.",
        }
    ]

    client = MagicMock()
    client.responses.parse.return_value = mock_review(
        "approved",
        findings,
    )

    mock_openai.return_value = client

    result = review_changes(
        ticket="Add a subtract function.",
        git_report=valid_git_report(),
    )

    # The reviewer must override an unsafe approval.
    assert result["status"] == "rejected"


@patch(
    "small_software_factory.agents.change_reviewer.OpenAI"
)
def test_medium_severity_findings_require_review(mock_openai):
    findings = [
        {
            "severity": "medium",
            "category": "maintainability",
            "file_path": "app.py",
            "description": "The function lacks documentation.",
            "recommendation": "Add a docstring.",
        }
    ]

    client = MagicMock()
    client.responses.parse.return_value = mock_review(
        "needs_review",
        findings,
    )

    mock_openai.return_value = client

    result = review_changes(
        ticket="Add a subtract function.",
        git_report=valid_git_report(),
    )

    assert result["status"] == "needs_review"
