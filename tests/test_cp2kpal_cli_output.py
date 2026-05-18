from __future__ import annotations

import json

import typer
from typer.testing import CliRunner

from cp2kpal.cli import CliError, fail, print_data

runner = CliRunner()


def test_cli_error_fields() -> None:
    err = CliError("TEST_CODE", "test message", path="a.b.c", suggestion="try harder")
    assert err.code == "TEST_CODE"
    assert err.message == "test message"
    assert err.path == "a.b.c"
    assert err.suggestion == "try harder"


def test_fail_exits_with_code_1() -> None:
    app = typer.Typer()

    @app.command()
    def cmd() -> None:
        fail(CliError("ERR", "boom"))

    result = runner.invoke(app, [])
    assert result.exit_code == 1
    assert "ERR" in result.stdout


def test_print_data_json(capsys) -> None:
    print_data([{"a": 1, "b": 2}], output_format="json")
    captured = capsys.readouterr()
    parsed = json.loads(captured.out)
    assert parsed == [{"a": 1, "b": 2}]


def test_print_data_human_table(capsys) -> None:
    print_data([{"col1": "val1", "col2": "val2"}], output_format="human")
    captured = capsys.readouterr()
    assert "col1" in captured.out
    assert "val1" in captured.out
