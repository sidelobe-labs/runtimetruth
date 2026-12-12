import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from runtimetruth import cli
from runtimetruth.attestation import AttestationError, load_statement
from runtimetruth.model import Snapshot, SnapshotFormatError


@pytest.fixture
def oversized_integer_json() -> Iterator[str]:
    original_limit = sys.get_int_max_str_digits()
    limit = sys.int_info.str_digits_check_threshold
    sys.set_int_max_str_digits(limit)
    try:
        yield '{"schema_version":' + "1" * (limit + 1) + "}"
    finally:
        sys.set_int_max_str_digits(original_limit)


def test_snapshot_integer_limit_is_a_format_error(oversized_integer_json: str) -> None:
    with pytest.raises(SnapshotFormatError, match="integer string conversion"):
        Snapshot.from_json(oversized_integer_json)


@pytest.mark.parametrize("command", ["digest", "diff", "verify"])
def test_snapshot_integer_limit_is_a_cli_error(
    tmp_path, capsys, oversized_integer_json: str, command: str
) -> None:
    path = tmp_path / "oversized.json"
    path.write_text(oversized_integer_json, encoding="utf-8")
    args = [command, str(path)]
    if command != "digest":
        args.append(str(Path(__file__).parent / "fixtures" / "snapshots" / "before.json"))

    assert cli.main(args) == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert str(path) in captured.err
    assert "integer string conversion" in captured.err


def test_statement_integer_limit_is_an_attestation_error(tmp_path, oversized_integer_json) -> None:
    path = tmp_path / "oversized.intoto.json"
    path.write_text(oversized_integer_json, encoding="utf-8")

    with pytest.raises(AttestationError, match="integer string conversion"):
        load_statement(str(path))
