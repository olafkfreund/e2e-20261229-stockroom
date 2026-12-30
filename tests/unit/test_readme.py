# Criterion (AC#12): README.md explains how to install, start and test the service.
# README must mention install, start (python -m stockroom) and test (pytest) instructions.

from pathlib import Path

import pytest


def _find_readme() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        for candidate in (parent / "README.md", parent / ".worktree" / "README.md"):
            if candidate.is_file():
                return candidate
    cwd_candidate = Path.cwd() / "README.md"
    if cwd_candidate.is_file():
        return cwd_candidate
    pytest.fail("README.md does not exist")


@pytest.fixture
def readme_text() -> str:
    return _find_readme().read_text(encoding="utf-8")


def test_readme_exists_is_non_empty(readme_text):
    assert readme_text.strip() != ""


def test_readme_mentions_install_instructions(readme_text):
    assert "install" in readme_text.lower()


def test_readme_mentions_start_command(readme_text):
    assert "python -m stockroom" in readme_text


def test_readme_mentions_pytest_command(readme_text):
    assert "pytest" in readme_text
