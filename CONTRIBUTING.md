# Contributing to HoppyBrew

Thank you for your interest in contributing to HoppyBrew! This document provides guidelines and best practices for contributing to this project.

## Table of Contents
- [Getting Started](#getting-started)
- [Development Setup](#development-setup)
- [Coding Standards](#coding-standards)
- [Testing](#testing)
- [Pull Request Process](#pull-request-process)
- [AI Agent Collaboration](#ai-agent-collaboration)

## Getting Started

**Start with an issue.** Pick an [open issue](https://github.com/hoppybrew/hoppybrew/issues)
or open a new one, and wait for a reply before you write code. HoppyBrew has
one maintainer who reads every line before it is merged, so a pull request
that nobody asked for may be closed, however good it is.

- Small fixes to typos and translations are welcome without an issue.
- For a speed-up, show what is slow: a measurement before and after, with a
  realistic amount of data.
- Security problems do not go in an issue: see [SECURITY.md](SECURITY.md).

Then:

1. Fork the repository
2. Clone your fork: `git clone https://github.com/YOUR_USERNAME/HoppyBrew.git`
3. Create a new branch: `git checkout -b feature/your-feature-name`
4. Make your changes
5. Test your changes thoroughly
6. Commit your changes with descriptive messages
7. Push to your fork: `git push origin feature/your-feature-name`
8. Create a Pull Request

## Development Setup

### Prerequisites
- Python 3.11+
- Node.js 20+
- Docker (optional, for containerized development)
- PostgreSQL (for production) or SQLite (for development/testing)

### Backend Setup
```bash
cd services/backend
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### Frontend Setup
```bash
cd services/nuxt3-shadcn
yarn install
```

### Running Tests
```bash
# Backend tests
cd services/backend
pytest -v

# Frontend tests (when available)
cd services/nuxt3-shadcn
yarn test
```

## Coding Standards

### Python (Backend)
- Follow [PEP 8](https://pep8.org/) style guide
- Use type hints for function parameters and return values
- Maximum line length: 88 characters (Black formatter default)
- Use meaningful variable and function names
- Add docstrings to all public functions and classes

### JavaScript/TypeScript (Frontend)
- Use TypeScript for type safety
- Follow the existing code style
- Use meaningful component and variable names
- Add JSDoc comments for complex functions

### General Guidelines
- Write self-documenting code
- Keep functions small and focused (single responsibility)
- Avoid code duplication (DRY principle)
- Use dependency injection instead of module-level singletons
- Handle errors gracefully with appropriate logging

## Testing

### Backend Testing
- All new features must include tests
- Aim for >80% code coverage
- Test files should be in `services/backend/tests/`
- Use pytest fixtures for common test setup
- Mock external dependencies

Example test structure:
```python
def test_feature_name(client, db_session):
    # Arrange
    test_data = {"key": "value"}
    
    # Act
    response = client.post("/endpoint", json=test_data)
    
    # Assert
    assert response.status_code == 200
    assert response.json()["key"] == "value"
```

### Frontend Testing
- Component tests for all UI components
- Integration tests for complex workflows
- E2E tests for critical user journeys

## Pull Request Process

1. **Before Submitting**
   - Ensure all tests pass: `pytest -v`
   - Run code formatters (Black for Python)
   - Update documentation if needed
   - Add/update tests for your changes

2. **PR Description**
   - Clearly describe what your PR does
   - Reference any related issues (#issue-number)
   - Include screenshots for UI changes
   - List any breaking changes

3. **Code Review**
   - Address all review comments
   - Keep the PR focused on a single feature/fix
   - Rebase on main if needed to resolve conflicts

4. **Merging**
   - PRs require at least one approval
   - All CI/CD checks must pass
   - Squash commits when merging to keep history clean

## Versioning & Releases

The version has a **single source of truth**: the repo-root `VERSION` file. It is
propagated to the three consumers that carry a copy of it:

- `services/backend/VERSION` — read by the FastAPI app (`app_version.py`); the
  backend reports it at `GET /version` (and in the OpenAPI schema).
- `services/nuxt3-shadcn/package.json` (`version`) — shown in the UI sidebar.
- `package.json` at the repo root (`version`) — the repo's own manifest.

Never hand-edit those consumers directly. To bump the version:

```bash
./scripts/bump-version.sh [major|minor|patch]   # updates VERSION + all consumers
python scripts/check_versions.py                # verify they agree (CI runs this)
python scripts/check_versions.py --sync         # re-sync consumers from VERSION
```

The **Version Consistency** CI check fails the build if `VERSION` and any of
those consumers drift apart, or if a `VERSION` file or a `package.json` with a
`version` turns up that `scripts/check_versions.py` has not been told about.
After bumping, update `CHANGELOG.md`, commit, tag `vX.Y.Z`, and push the tag.

## AI Agent Collaboration

This project supports multi-agent AI collaboration. If you're an AI agent:

1. Review [`AGENTS.md`](AGENTS.md) for collaboration guidelines
2. Check [`ROADMAP.md`](ROADMAP.md) for project direction
3. Look at the open [GitHub issues](https://github.com/hoppybrew/hoppybrew/issues) for actionable tasks
4. Follow the same coding standards as human contributors
5. Include detailed commit messages explaining your changes
6. Run all tests before committing
7. Document any assumptions or limitations in your implementation

## Issue Reporting

[Open an issue](https://github.com/hoppybrew/hoppybrew/issues/new/choose) and
pick the form that fits: something is wrong, an idea, or the documentation. The
form asks for what is needed. Before you start on a larger change, say so in an
issue first, so that nobody does the same work twice.

Issues are public. A security problem somebody could use goes
[here instead](SECURITY.md).

### How work is tracked
Found something else while working on a change? Make an issue for it instead of
adding it to the same pull request. [How work is tracked](.github/LABELS.md)
says what to write, and explains the labels, the milestones and the order.

## Code of Conduct

This project follows the [Contributor Covenant Code of Conduct](CODE_OF_CONDUCT.md).
By taking part you agree to it. In short:

- Be respectful and inclusive
- Focus on constructive feedback
- Help others learn and grow
- Give credit where credit is due

## Questions?

- See [SUPPORT.md](SUPPORT.md) for where to ask
- Open an Issue for bugs, feature requests or questions
- Check existing documentation in [`documents/`](documents/)

Thank you for contributing to HoppyBrew! 🍺
