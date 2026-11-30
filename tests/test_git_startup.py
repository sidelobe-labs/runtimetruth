from pathlib import Path

import pytest

from runtimetruth.cli import main
from runtimetruth.collectors.errors import CollectionError
from runtimetruth.collectors.git import NotRepositoryError, collect_git_repository


@pytest.fixture(params=["permission", "format"])
def broken_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, request) -> Path:
    executable = tmp_path / "git"
    executable.write_text("invalid executable\n", encoding="utf-8")
    executable.chmod(0o644 if request.param == "permission" else 0o755)
    monkeypatch.setenv("PATH", str(tmp_path))
    return tmp_path


def test_git_start_failure_is_not_repository_absence(broken_git: Path) -> None:
    with pytest.raises(CollectionError, match="could not start git") as caught:
        collect_git_repository(str(broken_git))

    assert not isinstance(caught.value, NotRepositoryError)


def test_git_start_failure_uses_cli_error_output(broken_git: Path, capsys) -> None:
    assert main(["inspect", "git", str(broken_git)]) == 1

    output = capsys.readouterr()
    assert output.out == ""
    assert output.err.startswith("runtimetruth: error: could not start git:")
