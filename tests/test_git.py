import subprocess
from pathlib import Path

import pytest

from runtimetruth.collectors.errors import CollectionError
from runtimetruth.collectors.git import NotRepositoryError, collect_git_repository


def _git(repository: Path, *arguments: str) -> str:
    completed = subprocess.run(
        ["git", "-C", str(repository), *arguments],
        check=True,
        capture_output=True,
        text=True,
    )
    return completed.stdout.strip()


def _repository(tmp_path: Path) -> tuple[Path, str]:
    repository = tmp_path / "repo"
    repository.mkdir()

    subprocess.run(
        ["git", "init", "-q", "-b", "main", str(repository)],
        check=True,
    )
    _git(repository, "config", "user.name", "RuntimeTruth Tests")
    _git(repository, "config", "user.email", "tests@example.invalid")

    tracked = repository / "tracked.txt"
    tracked.write_text("baseline\n", encoding="utf-8")
    _git(repository, "add", "tracked.txt")
    _git(repository, "commit", "-q", "-m", "initial")

    return repository, _git(repository, "rev-parse", "HEAD")


def test_collector_reports_commit_branch_and_clean_state(tmp_path: Path) -> None:
    repository, head_commit = _repository(tmp_path)

    evidence = collect_git_repository(str(repository))

    assert evidence.plane == "live"
    assert evidence.kind == "git.repository"
    assert evidence.source.collector == "git"
    assert evidence.data == {
        "repository_root": str(repository.resolve()),
        "head_commit": head_commit,
        "branch": "main",
        "detached": False,
        "dirty": False,
    }


def test_collector_detects_dirty_working_tree(tmp_path: Path) -> None:
    repository, _ = _repository(tmp_path)
    (repository / "untracked.txt").write_text("local change\n", encoding="utf-8")

    evidence = collect_git_repository(str(repository))

    assert evidence.data["dirty"] is True


@pytest.mark.parametrize("suffix", [" ", "\t", "\n"], ids=["space", "tab", "newline"])
@pytest.mark.parametrize("sibling_exists", [False, True], ids=["alone", "with-sibling"])
def test_collector_preserves_repository_path_whitespace(
    tmp_path: Path, suffix: str, sibling_exists: bool
) -> None:
    repository, head_commit = _repository(tmp_path)
    repository = repository.rename(tmp_path / f"repo{suffix}")
    (repository / "untracked.txt").write_text("local change\n", encoding="utf-8")
    if sibling_exists:
        sibling, _ = _repository(tmp_path)
        _git(sibling, "commit", "-q", "--allow-empty", "-m", "different repository")

    evidence = collect_git_repository(str(repository))

    assert evidence.data["repository_root"] == str(repository.resolve())
    assert evidence.data["head_commit"] == head_commit
    assert evidence.data["dirty"] is True


@pytest.mark.parametrize("ignore", ["all", "dirty"])
@pytest.mark.parametrize("change", ["tracked", "untracked"])
def test_collector_detects_submodule_changes_hidden_by_ignore_settings(
    tmp_path: Path, ignore: str, change: str
) -> None:
    repository, _ = _repository(tmp_path)
    source_parent = tmp_path / "source"
    source_parent.mkdir()
    source, _ = _repository(source_parent)
    _git(
        repository,
        "-c",
        "protocol.file.allow=always",
        "submodule",
        "add",
        str(source),
        "dependency",
    )
    _git(repository, "commit", "-q", "-am", "add dependency")
    _git(repository, "config", "submodule.dependency.ignore", ignore)

    assert collect_git_repository(str(repository)).data["dirty"] is False

    changed_path = "tracked.txt" if change == "tracked" else "untracked.txt"
    (repository / "dependency" / changed_path).write_text("local change\n", encoding="utf-8")

    assert collect_git_repository(str(repository)).data["dirty"] is True


def test_collector_represents_detached_head(tmp_path: Path) -> None:
    repository, head_commit = _repository(tmp_path)
    _git(repository, "checkout", "-q", "--detach", head_commit)

    evidence = collect_git_repository(str(repository))

    assert evidence.data["head_commit"] == head_commit
    assert evidence.data["branch"] is None
    assert evidence.data["detached"] is True


def test_collector_rejects_non_repository_path(tmp_path: Path) -> None:
    directory = tmp_path / "plain"
    directory.mkdir()

    with pytest.raises(NotRepositoryError, match="not inside a Git work tree"):
        collect_git_repository(str(directory))


def test_missing_path_remains_collection_error(tmp_path: Path) -> None:
    with pytest.raises(CollectionError, match="does not exist"):
        collect_git_repository(str(tmp_path / "missing"))


@pytest.mark.parametrize("suffix", ["\r", "\r\n"], ids=["cr", "crlf"])
def test_collector_preserves_carriage_returns_in_repository_path(
    tmp_path: Path, suffix: str
) -> None:
    repository, head_commit = _repository(tmp_path)
    repository = repository.rename(tmp_path / f"repo{suffix}")
    (repository / "untracked.txt").write_text("local change\n", encoding="utf-8")
    sibling, _ = _repository(tmp_path)
    _git(sibling, "commit", "-q", "--allow-empty", "-m", "different repository")
    sibling.rename(tmp_path / "repo\n")

    evidence = collect_git_repository(str(repository))

    assert evidence.data["repository_root"] == str(repository.resolve())
    assert evidence.data["head_commit"] == head_commit
    assert evidence.data["dirty"] is True
