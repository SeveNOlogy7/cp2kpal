from __future__ import annotations

import typer

from cp2kpal import __version__
from cp2kpal.cli.commands.research import app as research_app
from cp2kpal.cli.commands.submit import register as register_submit
from cp2kpal.cli.commands.analysis import register as register_analysis
from cp2kpal.cli.commands.track import register as register_track

app = typer.Typer(
    help="CP2K workflow infrastructure: manage research projects, experiments, and runs.",
    rich_markup_mode="rich",
)

app.add_typer(research_app, name="research")
register_submit(app)
register_analysis(app)
register_track(app)


def version_callback(value: bool) -> None:
    if value:
        typer.echo(__version__)
        raise typer.Exit()


@app.callback()
def main(
    version: bool = typer.Option(
        False, "--version", callback=version_callback, is_eager=True
    ),
) -> None:
    pass


if __name__ == "__main__":
    app()
