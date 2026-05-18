from __future__ import annotations

from pathlib import Path

import typer
from rich.table import Table

from cp2kpal.cli.output import CliError, console, fail
from cp2kpal.research import (
    StoreError,
    create_experiment,
    create_project,
    create_run,
    find_research_root,
    get_experiment,
    get_project,
    get_run,
    import_hpc_run,
    list_experiments,
    list_projects,
    list_runs,
    remove_experiment,
    remove_project,
    remove_run,
)

app = typer.Typer(
    help="Manage research projects, experiments, and runs.",
    rich_markup_mode="rich",
)

RESEARCH_DIR_HELP = (
    "Research root directory (default: auto-detect from CWD or $CP2KPAL_RESEARCH_DIR)"
)


def _resolve_root(research_dir: str | None) -> Path:
    try:
        if research_dir:
            return Path(research_dir).resolve()
        return find_research_root()
    except StoreError as exc:
        raise typer.Exit(code=1) from fail(
            CliError(
                exc.code,
                str(exc),
                path=str(exc.path) if exc.path else None,
                suggestion="Set $CP2KPAL_RESEARCH_DIR or create a research/ directory.",
            )
        )


def _handle_error(exc: StoreError) -> None:
    fail(
        CliError(
            exc.code,
            str(exc),
            path=str(exc.path) if exc.path else None,
        )
    )


# ── Projects ─────────────────────────────────────────────────────────────────


@app.command("list")
def list_cmd(
    research_dir: str | None = typer.Option(
        None, "--research-dir", "-r", help=RESEARCH_DIR_HELP
    ),
) -> None:
    """List all research projects."""
    root = _resolve_root(research_dir)
    try:
        projects = list_projects(root=root)
    except StoreError as exc:
        _handle_error(exc)
        return

    if not projects:
        console.print("[yellow]No research projects found.[/yellow]")
        console.print("  Create one: [bold]cp2kpal research create <name>[/bold]")
        return

    table = Table(show_header=True)
    table.add_column("Project", style="cyan")
    table.add_column("Description", overflow="fold")
    table.add_column("Experiments")
    table.add_column("Created")

    for p in projects:
        exp_dir = root / p.name / "exps"
        exp_count = (
            len([d for d in exp_dir.iterdir() if d.is_dir() and not d.name.startswith(".")])
            if exp_dir.is_dir()
            else 0
        )
        table.add_row(
            p.name,
            p.description,
            str(exp_count),
            p.created_at[:10] if p.created_at else "",
        )

    console.print(table)


@app.command("create")
def create_cmd(
    name: str = typer.Argument(..., help="Project name"),
    description: str = typer.Option("", "--description", "-d", help="Project description"),
    research_dir: str | None = typer.Option(
        None, "--research-dir", "-r", help=RESEARCH_DIR_HELP
    ),
) -> None:
    """Create a new research project."""
    root = _resolve_root(research_dir) if research_dir else None
    try:
        project = create_project(root=root, name=name, description=description)
    except StoreError as exc:
        _handle_error(exc)
        return

    console.print(f"[green]Created project '{project.name}'[/green]")


@app.command("show")
def show_cmd(
    name: str = typer.Argument(..., help="Project name"),
    research_dir: str | None = typer.Option(
        None, "--research-dir", "-r", help=RESEARCH_DIR_HELP
    ),
) -> None:
    """Show project details."""
    root = _resolve_root(research_dir)
    try:
        project = get_project(root=root, name=name)
    except StoreError as exc:
        _handle_error(exc)
        return

    console.print(f"[bold cyan]Project:[/bold cyan] {project.name}")
    console.print(f"  Description: {project.description}")
    console.print(f"  Created: {project.created_at}")

    try:
        exps = list_experiments(root=root, project_name=name)
        console.print(f"  Experiments: {len(exps)}")
        for e in exps:
            runs = list_runs(root=root, project_name=name, exp_name=e.name)
            console.print(f"    [yellow]{e.name}[/yellow] ({len(runs)} runs)")
            console.print(f"      {e.description}")
    except StoreError:
        pass


@app.command("delete")
def delete_cmd(
    name: str = typer.Argument(..., help="Project name"),
    force: bool = typer.Option(False, "--force", "-f", help="Force delete (non-empty)"),
    research_dir: str | None = typer.Option(
        None, "--research-dir", "-r", help=RESEARCH_DIR_HELP
    ),
) -> None:
    """Delete a research project."""
    root = _resolve_root(research_dir)
    try:
        remove_project(root=root, name=name, force=force)
    except StoreError as exc:
        _handle_error(exc)
        return

    console.print(f"[green]Deleted project '{name}'[/green]")


# ── Experiments ──────────────────────────────────────────────────────────────


exp_app = typer.Typer(
    help="Manage experiments within a project.",
    rich_markup_mode="rich",
)
app.add_typer(exp_app, name="exp")


@exp_app.command("list")
def exp_list_cmd(
    project: str = typer.Argument(..., help="Project name"),
    research_dir: str | None = typer.Option(
        None, "--research-dir", "-r", help=RESEARCH_DIR_HELP
    ),
) -> None:
    """List experiments in a project."""
    root = _resolve_root(research_dir)
    try:
        experiments = list_experiments(root=root, project_name=project)
    except StoreError as exc:
        _handle_error(exc)
        return

    if not experiments:
        console.print(f"[yellow]No experiments in project '{project}'.[/yellow]")
        console.print(
            f"  Create one: [bold]cp2kpal research exp create {project} <name>[/bold]"
        )
        return

    table = Table(show_header=True)
    table.add_column("Experiment", style="cyan")
    table.add_column("Description", overflow="fold")
    table.add_column("Runs")
    table.add_column("Tags")
    table.add_column("Created")

    for e in experiments:
        runs_dir = root / project / "exps" / e.name / "runs"
        run_count = (
            len([d for d in runs_dir.iterdir() if d.is_dir()])
            if runs_dir.is_dir()
            else 0
        )
        tags_str = ", ".join(f"{k}={v}" for k, v in e.tags.items()) if e.tags else ""
        table.add_row(
            e.name,
            e.description,
            str(run_count),
            tags_str,
            e.created_at[:10] if e.created_at else "",
        )

    console.print(table)


@exp_app.command("create")
def exp_create_cmd(
    project: str = typer.Argument(..., help="Project name"),
    name: str = typer.Argument(..., help="Experiment name"),
    description: str = typer.Option("", "--description", "-d", help="Experiment description"),
    tag: list[str] = typer.Option([], "--tag", "-t", help="Tags (key=val)"),
    research_dir: str | None = typer.Option(
        None, "--research-dir", "-r", help=RESEARCH_DIR_HELP
    ),
) -> None:
    """Create a new experiment in a project."""
    root = _resolve_root(research_dir) if research_dir else None
    tags: dict[str, str] = {}
    for t in tag:
        if "=" in t:
            k, v = t.split("=", 1)
            tags[k.strip()] = v.strip()

    try:
        experiment = create_experiment(
            root=root,
            project_name=project,
            name=name,
            description=description,
            tags=tags or None,
        )
    except StoreError as exc:
        _handle_error(exc)
        return

    console.print(
        f"[green]Created experiment '{experiment.name}' in project '{project}'[/green]"
    )


@exp_app.command("show")
def exp_show_cmd(
    project: str = typer.Argument(..., help="Project name"),
    name: str = typer.Argument(..., help="Experiment name"),
    research_dir: str | None = typer.Option(
        None, "--research-dir", "-r", help=RESEARCH_DIR_HELP
    ),
) -> None:
    """Show experiment details."""
    root = _resolve_root(research_dir)
    try:
        experiment = get_experiment(root=root, project_name=project, exp_name=name)
    except StoreError as exc:
        _handle_error(exc)
        return

    console.print(f"[bold cyan]Experiment:[/bold cyan] {project}/{name}")
    console.print(f"  Description: {experiment.description}")
    console.print(f"  Created: {experiment.created_at}")
    if experiment.tags:
        console.print(f"  Tags: {experiment.tags}")

    try:
        runs = list_runs(root=root, project_name=project, exp_name=name)
        console.print(f"  Runs: {len(runs)}")
        for r in runs:
            src = f" ({r.source})" if r.source else ""
            console.print(f"    [yellow]{r.run_id}[/yellow]{src}")
    except StoreError:
        pass


@exp_app.command("delete")
def exp_delete_cmd(
    project: str = typer.Argument(..., help="Project name"),
    name: str = typer.Argument(..., help="Experiment name"),
    force: bool = typer.Option(False, "--force", "-f", help="Force delete (non-empty)"),
    research_dir: str | None = typer.Option(
        None, "--research-dir", "-r", help=RESEARCH_DIR_HELP
    ),
) -> None:
    """Delete an experiment."""
    root = _resolve_root(research_dir)
    try:
        remove_experiment(root=root, project_name=project, exp_name=name, force=force)
    except StoreError as exc:
        _handle_error(exc)
        return

    console.print(f"[green]Deleted experiment '{project}/{name}'[/green]")


# ── Runs ─────────────────────────────────────────────────────────────────────


run_app = typer.Typer(
    help="Manage runs within an experiment.",
    rich_markup_mode="rich",
)
app.add_typer(run_app, name="run")


@run_app.command("list")
def run_list_cmd(
    project: str = typer.Argument(..., help="Project name"),
    exp: str = typer.Argument(..., help="Experiment name"),
    research_dir: str | None = typer.Option(
        None, "--research-dir", "-r", help=RESEARCH_DIR_HELP
    ),
) -> None:
    """List runs in an experiment."""
    root = _resolve_root(research_dir)
    try:
        runs = list_runs(root=root, project_name=project, exp_name=exp)
    except StoreError as exc:
        _handle_error(exc)
        return

    if not runs:
        console.print(f"[yellow]No runs in '{project}/{exp}'.[/yellow]")
        return

    table = Table(show_header=True)
    table.add_column("Run ID", style="cyan")
    table.add_column("Source")
    table.add_column("Description", overflow="fold")
    table.add_column("Created")

    for r in runs:
        table.add_row(
            r.run_id,
            r.source or "-",
            r.description,
            r.created_at[:10] if r.created_at else "",
        )

    console.print(table)


@run_app.command("create")
def run_create_cmd(
    project: str = typer.Argument(..., help="Project name"),
    exp: str = typer.Argument(..., help="Experiment name"),
    run_id: str = typer.Argument(..., help="Run identifier"),
    description: str = typer.Option("", "--description", "-d", help="Run description"),
    source: str = typer.Option("", "--source", help="Source (pipeline, manual, etc.)"),
    research_dir: str | None = typer.Option(
        None, "--research-dir", "-r", help=RESEARCH_DIR_HELP
    ),
) -> None:
    """Create an empty run directory."""
    root = _resolve_root(research_dir) if research_dir else None
    try:
        info = create_run(
            root=root,
            project_name=project,
            exp_name=exp,
            run_id=run_id,
            description=description,
            source=source,
        )
    except StoreError as exc:
        _handle_error(exc)
        return

    console.print(
        f"[green]Created run '{info.run_id}' in '{project}/{exp}/runs/'[/green]"
    )


@run_app.command("import")
def run_import_cmd(
    project: str = typer.Argument(..., help="Project name"),
    exp: str = typer.Argument(..., help="Experiment name"),
    source_path: str = typer.Argument(..., help="Path to HPC download directory"),
    run_id: str | None = typer.Option(None, "--run-id", help="Override run ID (default: source dir name)"),
    research_dir: str | None = typer.Option(
        None, "--research-dir", "-r", help=RESEARCH_DIR_HELP
    ),
) -> None:
    """Import data from an HPC download directory as a new run."""
    root = _resolve_root(research_dir) if research_dir else None
    src = Path(source_path).resolve()
    if not src.is_dir():
        fail(
            CliError(
                "SOURCE_NOT_FOUND",
                f"Source path '{source_path}' is not a directory",
                path=str(src),
            )
        )
        return

    try:
        info = import_hpc_run(
            root=root,
            project_name=project,
            exp_name=exp,
            source_path=src,
            run_id=run_id,
        )
    except StoreError as exc:
        _handle_error(exc)
        return

    console.print(
        f"[green]Imported run '{info.run_id}' from '{source_path}'[/green]"
    )


@run_app.command("show")
def run_show_cmd(
    project: str = typer.Argument(..., help="Project name"),
    exp: str = typer.Argument(..., help="Experiment name"),
    run_id: str = typer.Argument(..., help="Run ID"),
    research_dir: str | None = typer.Option(
        None, "--research-dir", "-r", help=RESEARCH_DIR_HELP
    ),
) -> None:
    """Show run details."""
    root = _resolve_root(research_dir)
    try:
        info = get_run(root=root, project_name=project, exp_name=exp, run_id=run_id)
    except StoreError as exc:
        _handle_error(exc)
        return

    console.print(f"[bold cyan]Run:[/bold cyan] {project}/{exp}/{run_id}")
    console.print(f"  Source: {info.source or '-'}")
    console.print(f"  Description: {info.description or '-'}")
    console.print(f"  Created: {info.created_at or '-'}")
    if info.path:
        console.print(f"  Path: {info.path}")


@run_app.command("delete")
def run_delete_cmd(
    project: str = typer.Argument(..., help="Project name"),
    exp: str = typer.Argument(..., help="Experiment name"),
    run_id: str = typer.Argument(..., help="Run ID"),
    force: bool = typer.Option(False, "--force", "-f", help="Force delete (non-empty)"),
    research_dir: str | None = typer.Option(
        None, "--research-dir", "-r", help=RESEARCH_DIR_HELP
    ),
) -> None:
    """Delete a run."""
    root = _resolve_root(research_dir)
    try:
        remove_run(
            root=root, project_name=project, exp_name=exp, run_id=run_id, force=force
        )
    except StoreError as exc:
        _handle_error(exc)
        return

    console.print(f"[green]Deleted run '{project}/{exp}/{run_id}'[/green]")
