import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check-release-tag.sh"


@pytest.mark.parametrize(
    ("git_status", "expected_status", "output"),
    [(0, 0, "publish=false"), (2, 0, "publish=true"), (128, 128, "")],
)
def test_release_requires_a_successful_tag_lookup(
    tmp_path, git_status, expected_status, output
) -> None:
    git = tmp_path / "git"
    git.write_text(
        "#!/bin/sh\n"
        '[ "$*" = "ls-remote --exit-code --tags origin refs/tags/v1.0.0" ] || exit 99\n'
        f"exit {git_status}\n",
        encoding="utf-8",
    )
    git.chmod(0o755)
    result = subprocess.run(
        ["bash", str(SCRIPT), "v1.0.0"],
        capture_output=True,
        text=True,
        env={**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}"},
    )
    assert result.returncode == expected_status
    assert result.stdout.strip() == output
