import sys
from pathlib import Path

import pytest

from runtimetruth.cli import main
from runtimetruth.policy import PolicyError, load_policy

_FIXTURES = Path(__file__).parent / "fixtures" / "snapshots"


@pytest.fixture
def oversized_integer() -> str:
    limit = sys.get_int_max_str_digits()
    if limit == 0:
        pytest.skip("Python integer digit limit is disabled")
    return "9" * (limit + 1)


@pytest.mark.parametrize("field", ["version", "extra"])
def test_policy_integer_limit_is_a_contextual_input_error(
    tmp_path, oversized_integer, field
) -> None:
    path = tmp_path / "policy.toml"
    path.write_text(
        f'{field} = {oversized_integer}\nprotect = ["codex.thread.model"]\n',
        encoding="utf-8",
    )

    with pytest.raises(PolicyError, match="invalid policy") as error:
        load_policy(str(path))

    assert str(path) in str(error.value)


def test_verify_reports_policy_integer_limit_without_a_traceback(
    tmp_path, capsys, oversized_integer
) -> None:
    path = tmp_path / "policy.toml"
    path.write_text(f"version = {oversized_integer}\n", encoding="utf-8")

    result = main(
        [
            "verify",
            str(_FIXTURES / "before.json"),
            str(_FIXTURES / "after.json"),
            "--policy",
            str(path),
        ]
    )

    assert result == 1
    output = capsys.readouterr()
    assert output.out == ""
    assert "invalid policy" in output.err
    assert str(path) in output.err
