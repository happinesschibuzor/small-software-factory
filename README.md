# Small Software Factory

**An AI-powered software engineering agent that turns development tickets into tested, reviewed, and GitHub-ready code changes.**

Small Software Factory is a Python-based AI software engineering system designed to automate parts of the software development lifecycle. It takes a development task, inspects an existing repository, implements the requested changes, runs tests inside an isolated Docker environment, validates acceptance criteria, reviews the resulting changes, and can commit, push, and create a GitHub pull request.

The system is designed around a controlled engineering workflow: AI agents perform implementation and analysis, automated checks verify the results, and human approval remains part of the final delivery process.

---

## Table of Contents

- [Overview](#overview)
- [Key Features](#key-features)
- [How It Works](#how-it-works)
- [Architecture](#architecture)
- [Technology Stack](#technology-stack)
- [Project Structure](#project-structure)
- [Requirements](#requirements)
- [Installation](#installation)
- [Configuration](#configuration)
- [Running the Project](#running-the-project)
- [Testing](#testing)
- [GitHub Integration](#github-integration)
- [Security and Reliability](#security-and-reliability)
- [Current Limitations](#current-limitations)
- [Development Roadmap](#development-roadmap)
- [Contributing](#contributing)
- [License](#license)

---

## Overview

Traditional software development requires engineers to understand a task, inspect the codebase, implement changes, execute tests, debug failures, review modifications, and prepare changes for integration.

Small Software Factory explores how an AI engineering system can automate this process while maintaining important software engineering controls.

Instead of simply generating code from a prompt, the system follows a multi-stage workflow:

1. Understand the development ticket.
2. Inspect the target repository.
3. Implement the requested changes.
4. Execute automated tests in Docker.
5. Attempt bounded repairs when tests fail.
6. Validate the implementation against acceptance criteria.
7. Review the resulting code changes.
8. Create a Git feature branch.
9. Commit approved changes.
10. Optionally push the branch and open a GitHub pull request.

The goal is not merely to generate code. It is to produce changes that can be tested, inspected, reviewed, and submitted through a structured development workflow.

## Key Features

### 1. AI-powered code implementation

The coding agent uses the OpenAI API to interpret development tickets and interact with the repository through controlled tools.

Supported repository operations include:

- Listing repository files.
- Reading file contents.
- Creating files.
- Replacing existing content.
- Deleting files.

The agent operates within an allowlisted tool interface rather than receiving unrestricted direct access to the host filesystem.

### 2. Repository inspection

The repository inspection tools help the agent understand the existing project before making modifications.

The inspection process includes:

- Discovering relevant source files.
- Reading existing implementation.
- Understanding project structure.
- Excluding selected generated and sensitive files.
- Applying file access and size restrictions.

### 3. Docker-based test execution

The project uses Docker to execute automated tests in an isolated container environment.

The sandbox applies restrictions including:

- Non-root container execution.
- Read-only container root filesystem.
- Disabled network access.
- CPU and memory limits.
- Process limits.
- Restricted Linux capabilities.
- A bounded temporary filesystem.
- Execution timeouts.

These controls reduce the risk of executing untrusted code directly on the host machine.

### 4. Automated test and repair workflow

When implementation tests fail, the factory can provide sanitized test evidence to the coding agent for a limited repair cycle.

The repair process is bounded to avoid unlimited execution.

The system then reruns the relevant validation workflow rather than assuming that a code modification fixed the problem.

### 5. Acceptance criteria validation

The acceptance validator evaluates whether the implementation satisfies the requirements described in the development ticket.

It considers:

- The original task requirements.
- Repository evidence.
- Implementation summaries.
- Test execution results.

The validation outcome can be:

- `passed`
- `failed`
- `needs_review`

A successful test run alone does not automatically establish that every acceptance criterion has been satisfied.

### 6. Automated code review

The change reviewer evaluates the proposed changes against the development ticket.

Review considerations include:

- Functional correctness.
- Security issues.
- Scope violations.
- Potential regressions.
- Maintainability.
- Test coverage and evidence.

Review outcomes include:

- `approved`
- `rejected`
- `needs_review`

Changes that receive critical or high-severity findings are not approved.

### 7. Git integration

The Git manager provides controlled Git operations, including:

- Repository initialization.
- Change detection.
- Feature branch creation.
- Diff generation.
- Change fingerprinting.
- Approved file staging.
- Commit creation.

The commit workflow verifies that the reviewed changes have not been modified before committing them.

Feature branches use unique identifiers to reduce collisions between repeated runs.

### 8. GitHub integration

The GitHub integration supports:

- Repository authentication.
- Repository cloning.
- Branch pushing.
- Pull request creation.
- Pull request status reporting.

The system does not automatically merge pull requests. Human review remains necessary before changes are integrated into a protected branch.

---

## How It Works

The software factory follows this execution pipeline:

```mermaid
flowchart TD
    A["Development Ticket"] --> B["Input Validation"]
    B --> C["Repository Inspection"]
    C --> D["AI Coding Agent"]
    D --> E["Docker Test Execution"]
    E --> F{"Tests Passed?"}
    F -->|No| G["Bounded Repair Cycle"]
    G --> D
    F -->|Yes| H["Acceptance Criteria Validation"]
    H --> I{"Acceptance Passed?"}
    I -->|No| J["Stop / Manual Review"]
    I -->|Yes| K["Git Change Report"]
    K --> L["AI Change Reviewer"]
    L --> M{"Review Approved?"}
    M -->|No| J
    M -->|Yes| N["Create Feature Branch"]
    N --> O["Commit Changes"]
    O --> P{"GitHub Mode?"}
    P -->|Yes| Q["Push Feature Branch"]
    Q --> R["Create Pull Request"]
    P -->|No| S["Return Execution Report"]
    R --> S
```

### Workflow stages

| Stage | Responsibility |
|---|---|
| Input validation | Validates the ticket and execution parameters. |
| Repository inspection | Examines the existing codebase. |
| Coding agent | Implements the requested changes. |
| Docker sandbox | Executes tests in a restricted environment. |
| Repair cycle | Attempts a bounded number of corrections. |
| Acceptance validator | Checks the implementation against requirements. |
| Git manager | Generates a change report and manages commits. |
| Change reviewer | Reviews the proposed implementation. |
| GitHub client | Pushes approved changes and creates pull requests. |

---

## Architecture

The project uses a modular architecture that separates agent reasoning, repository operations, sandbox execution, Git operations, and GitHub integration.

### Core components

**Agents**

The agents handle implementation, acceptance validation, code review, and overall workflow orchestration.

**Tools**

Repository tools expose controlled file operations to the coding agent.

**Sandbox**

The Docker sandbox manages container creation, execution restrictions, test execution, and cleanup.

**Git manager**

The Git manager handles branches, change reports, diff fingerprints, and commits.

**GitHub client**

The GitHub client handles authentication, repository operations, branch pushing, and pull request creation.

### Technology Stack

| Technology | Purpose |
|---|---|
| Python 3.13+ | Primary programming language |
| OpenAI API | AI-powered coding, validation, and review |
| Docker | Isolated test execution |
| Git | Version control |
| GitHub API | Repository and pull request integration |
| Pydantic | Structured data validation |
| pytest | Automated testing |
| Ruff | Linting and code quality |
| uv | Python dependency and environment management |

---

## Project Structure

```text
small-software-factory/
│
├── src/
│   └── small_software_factory/
│       │
│       ├── agents/
│       │   ├── acceptance_validator.py
│       │   ├── change_reviewer.py
│       │   ├── coding_agent.py
│       │   ├── repository_agent.py
│       │   ├── schemas.py
│       │   ├── software_factory.py
│       │   ├── tool_definitions.py
│       │   └── tool_executor.py
│       │
│       ├── sandbox/
│       │   ├── docker_manager.py
│       │   └── test_runner.py
│       │
│       ├── tools/
│       │   └── repository.py
│       │
│       ├── github/
│       │   └── __init__.py
│       │
│       ├── config.py
│       ├── git_manager.py
│       ├── github_client.py
│       ├── main.py
│       └── __init__.py
│
├── tests/
│   ├── test_acceptance_validator.py
│   ├── test_agent_docker_integration.py
│   ├── test_change_reviewer.py
│   ├── test_change_reviewer_decisions.py
│   ├── test_coding_agent.py
│   ├── test_docker_sandbox.py
│   ├── test_file_modification.py
│   ├── test_github_client.py
│   ├── test_github_clone.py
│   ├── test_github_connection.py
│   ├── test_github_pull_request.py
│   ├── test_github_push.py
│   ├── test_git_commits.py
│   ├── test_git_manager.py
│   ├── test_git_safe_commits.py
│   ├── test_repository.py
│   ├── test_software_factory.py
│   ├── test_software_factory_github_live.py
│   ├── test_test_runner.py
│   └── test_tool_executor.py
│
├── Dockerfile.sandbox
├── pyproject.toml
├── uv.lock
└── README.md
```

---

## Requirements

Before installing the project, ensure you have:

- Python 3.13 or later.
- [uv](https://docs.astral.sh/uv/).
- [Docker Desktop](https://www.docker.com/products/docker-desktop/) or a compatible Docker Engine.
- Git.
- An OpenAI API key.
- A GitHub personal access token if using GitHub integration.

Docker must be running before executing workflows that use the sandbox.

---

## Installation

### 1. Clone the repository

```bash
git clone https://github.com/happinesschibuzor/small-software-factory.git
```

### 2. Enter the project directory

```bash
cd small-software-factory
```

### 3. Install dependencies

```bash
uv sync
```

### 4. Verify the Python environment

```bash
uv run python --version
```

The project requires Python 3.13 or later.

### 5. Verify Docker

```bash
docker version
```

Check that Docker can build and run containers before starting the software factory.

### 6. Build the sandbox image

Use the project's sandbox Dockerfile:

```bash
docker build -f Dockerfile.sandbox -t small-software-factory-sandbox .
```

Use the image name and configuration expected by the current Docker manager if they differ from this example.

---

## Configuration

The application uses environment-based configuration for external services.

Create a local `.env` file if your current configuration module loads environment variables from it.

Example configuration template:

```env
OPENAI_API_KEY=your_openai_api_key

GITHUB_TOKEN=your_github_token
GITHUB_OWNER=your_github_username
GITHUB_REPO=your_repository_name
```

**Important:** These are illustrative variable names. Confirm the exact names expected by `config.py` and `github_client.py` before using this template.

Do not commit `.env` files, API keys, GitHub tokens, or other credentials to version control.

Keep secrets in environment variables or an appropriate secrets manager.

---

## Running the Project

The main workflow is exposed through the software factory orchestration module.

A local repository workflow can be invoked programmatically through `run_software_factory`.

Example usage pattern:

```python
from small_software_factory.agents.software_factory import (
    run_software_factory,
)

ticket = """
Add a subtract function to app.py.

Requirements:
1. The function must accept two numbers.
2. It must return the difference.
3. Add automated tests.
4. Do not modify unrelated files.
"""

result = run_software_factory(
    ticket=ticket,
    repository_path="path/to/target/repository",
    max_repair_attempts=2,
)

print(result)
```

The exact arguments and return structure should be checked against the current `software_factory.py` implementation.

### GitHub workflow

The project also supports a GitHub-backed workflow in which the target repository is cloned, changes are implemented in an isolated workspace, and approved changes can be pushed to a feature branch.

The GitHub workflow requires valid credentials and repository permissions.

See the GitHub integration section for the expected operational safeguards.

---

## Testing

Automated tests are maintained under the `tests/` directory.

### Run Ruff

```bash
uv run ruff check src tests
```

### Run the full test suite

```bash
uv run pytest tests -v
```

### Run a specific test module

```bash
uv run pytest tests/test_coding_agent.py -v
```

### Run the Docker sandbox tests

```bash
uv run pytest tests/test_docker_sandbox.py -v
```

### Run Git security tests

```bash
uv run pytest tests/test_git_safe_commits.py -v
```

### Run GitHub integration tests

```bash
uv run pytest tests/test_github_client.py -v
```

### Run live GitHub integration tests

Live tests require configured credentials and access to the test repository.

```bash
uv run pytest tests/test_software_factory_github_live.py -v -s
```

Some integration tests may require additional environment variables or Docker services. Review their test setup before running them.

---

## GitHub Integration

The software factory can interact with GitHub to submit approved implementation changes.

The intended workflow is:

1. Authenticate with GitHub.
2. Clone the target repository.
3. Create an isolated working copy.
4. Implement and test the requested changes.
5. Validate acceptance criteria.
6. Review the proposed diff.
7. Create a unique feature branch.
8. Commit the approved changes.
9. Push the branch to GitHub.
10. Create a pull request.

### Pull request workflow

The system prepares a pull request for human review.

It does not automatically merge the pull request.

This design preserves a human approval step before changes enter the main development branch.

---

## Security and Reliability

Security is an important part of the software factory architecture.

The implementation includes several defensive controls.

### Docker sandbox controls

- Non-root container execution.
- Disabled container networking.
- Read-only container root filesystem.
- Resource limits.
- Process limits.
- Capability restrictions.
- Execution timeouts.
- Workspace cleanup.

### Repository security

- Restricted repository file operations.
- Path traversal checks.
- Symlink and hard-link checks.
- Sensitive file exclusions.
- File size limits.
- Controlled tool execution.

### Git security

- Protected branch restrictions.
- Feature branch validation.
- Approved file staging.
- Diff fingerprint verification.
- Rejection of unapproved changes.
- No force-push workflow.

### GitHub security

- Token validation and redaction.
- Repository and branch validation.
- Remote origin verification.
- Restricted Git operations.
- No automatic pull request merging.

### Agent security

- Tool allowlisting.
- Bounded tool execution.
- Limited repair attempts.
- Sanitized test evidence.
- Structured acceptance validation.
- Change review before commit.

These measures reduce risk but do not guarantee complete security. In particular, filesystem race conditions, prompt injection, incomplete secret detection, and weaknesses in external dependencies remain areas for ongoing assessment.

---

## Current Limitations

Small Software Factory is an evolving engineering project.

Known limitations and areas requiring further work include:

- Current implementation and testing focus primarily on Python repositories.
- AI-generated code still requires careful review.
- Acceptance validation and AI code review are not substitutes for human engineering judgment.
- Secret redaction uses pattern-based detection and cannot identify every possible credential.
- Filesystem validation may remain exposed to time-of-check/time-of-use race conditions.
- Docker isolation does not provide complete host-level isolation.
- Repository-specific dependencies and test commands may require additional configuration.
- Large or complex development tickets may exceed the current agent's practical execution limits.
- Live GitHub workflows depend on API availability, repository permissions, and network connectivity.

---

## Development Roadmap

Potential areas for future development include:

- Improved support for additional programming languages.
- More sophisticated repository understanding.
- Better dependency discovery and installation.
- Advanced test selection and execution.
- Improved agent observability and execution tracing.
- More robust recovery from interrupted workflows.
- Support for more testing frameworks.
- Better handling of complex multi-file changes.
- Human approval interfaces.
- CI/CD integration.
- Persistent execution history and reporting.

---

## Contributing

Contributions, bug reports, and suggestions are welcome.

To contribute:

1. Fork the repository.
2. Create a feature branch.
3. Implement your changes.
4. Add or update automated tests.
5. Run Ruff.
6. Run the relevant pytest tests.
7. Submit a pull request describing the changes.

Please avoid committing secrets, local environment files, generated caches, or unrelated changes.

---

## License

A license has not yet been specified.

Add a `LICENSE` file before distributing the project or accepting external contributions. Until then, do not assume that the repository is open source or that others have permission to redistribute or modify it.

---

## Author

**Happiness Chibuzor**

GitHub: [@happinesschibuzor](https://github.com/happinesschibuzor)

---

**Small Software Factory — From development ticket to tested, reviewed, and GitHub-ready code changes.**