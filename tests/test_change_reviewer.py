
import pytest

from small_software_factory.agents.change_reviewer import (
    _extract_changed_files,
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


def test_empty_ticket_is_rejected():
    with pytest.raises(ValueError, match="Ticket cannot be empty"):
        review_changes("", valid_git_report())


def test_invalid_git_report_is_rejected():
    with pytest.raises(TypeError, match="Git report"):
        review_changes("Add subtraction", None)


def test_no_changes_are_rejected():
    report = valid_git_report()
    report["has_changes"] = False

    with pytest.raises(ValueError, match="no changes"):
        review_changes("Add subtraction", report)


def test_empty_diff_is_rejected():
    report = valid_git_report()
    report["diff"] = ""

    with pytest.raises(ValueError, match="Git diff is empty"):
        review_changes("Add subtraction", report)


def test_large_diff_requires_human_review(monkeypatch):
    report = valid_git_report()
    report["diff"] = "x" * 50_001

    result = review_changes(
        ticket="Add subtraction",
        git_report=report,
    )

    assert result["status"] == "needs_review"
    assert "exceeds" in result["summary"]


def test_extract_standard_git_diff():
    diff = """\
diff --git a/app.py b/app.py
index 1234567..abcdef0 100644
--- a/app.py
+++ b/app.py
@@ -1 +1 @@
-old
+new
"""
    assert _extract_changed_files(diff) == {"app.py"}


def test_extract_new_file_without_git_prefix():
    diff = """\
--- /dev/null
+++ app.py
@@ -0,0 +1,2 @@
+print("hello")
"""
    assert _extract_changed_files(diff) == {"app.py"}


def test_extract_new_file_with_git_prefix():
    diff = """\
--- /dev/null
+++ b/app.py
@@ -0,0 +1,2 @@
+print("hello")
"""
    assert _extract_changed_files(diff) == {"app.py"}


def test_extract_deleted_file():
    diff = """\
--- a/old_app.py
+++ /dev/null
@@ -1 +0,0 @@
-print("old")
"""
    assert _extract_changed_files(diff) == {"old_app.py"}


def test_extract_renamed_file():
    diff = """\
--- a/old_app.py
+++ b/new_app.py
@@ -1 +1 @@
-old
+new
"""
    assert _extract_changed_files(diff) == {
        "old_app.py",
        "new_app.py",
    }


def test_extract_multiple_changed_files():
    diff = """\
--- a/app.py
+++ b/app.py
@@ -1 +1 @@
-old
+new
--- /dev/null
+++ tests/test_app.py
@@ -0,0 +1 @@
+assert True
"""
    assert _extract_changed_files(diff) == {
        "app.py",
        "tests/test_app.py",
    }
