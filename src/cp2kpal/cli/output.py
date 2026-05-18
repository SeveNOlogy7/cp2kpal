from __future__ import annotations

import json
from typing import Any

import typer
from rich.console import Console
from rich.table import Table

console = Console(width=240)


class CliError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        *,
        path: str | None = None,
        suggestion: str | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.path = path
        self.suggestion = suggestion


def fail(error: CliError) -> None:
    console.print(f"[red]{error.code}[/red]: {error.message}")
    if error.path:
        console.print(f"Path/key: {error.path}")
    if error.suggestion:
        console.print(f"Next: {error.suggestion}")
    raise typer.Exit(code=1) from error


def print_data(data: Any, *, output_format: str = "human") -> None:
    if output_format == "json":
        console.print(json.dumps(data, indent=2, default=str))
        return
    if output_format == "csv" and isinstance(data, list) and data:
        keys = list(data[0].keys())
        console.print(",".join(keys))
        for item in data:
            console.print(",".join(str(item.get(key, "")) for key in keys))
        return
    if isinstance(data, list) and data and isinstance(data[0], dict):
        table = Table(show_header=True)
        for key in data[0].keys():
            table.add_column(str(key), overflow="fold")
        for item in data:
            table.add_row(*(str(item.get(key, "")) for key in data[0].keys()))
        console.print(table)
    else:
        console.print(data)
