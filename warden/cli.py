"""
cli.py
The command-line face of Warden. Built to feel like a real ops tool you'd
trust on a server: a clean banner, color-coded severity, no clutter.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import click
import yaml
from dotenv import load_dotenv
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich import box

from .ai import assess_change
from .scraper import RobotsDisallowedError, ScraperError, fetch
from .storage import SnapshotStore

console = Console()

BANNER = r"""
[bold #4fd1c5] __      __            __        __    __  [/]
[bold #4fd1c5]/  \    /  \ ____ _____|  |    __/  |__/  |_[/]
[bold #4fd1c5]\   \/\/   //    \\__  \  |   /  \   __\   __\[/]
[bold #4fd1c5] \        /   |  \/ __ \|  |__\  /|  |  |  |[/]
[bold #4fd1c5]  \__/\  /|___|  (____  /____/\/ |__|  |__|[/]
[bold #4fd1c5]       \/      \/     \/[/]
[dim]encrypted change-intelligence for the pages that matter[/dim]
"""

SEVERITY_STYLE = {
    "routine": ("ROUTINE", "dim"),
    "minor": ("MINOR", "#7fb3d5"),
    "notable": ("NOTABLE", "#e6b35c"),
    "significant": ("SIGNIFICANT", "bold #e05c5c"),
}


def _load_config(path: str) -> dict:
    p = Path(path)
    if not p.exists():
        console.print(f"[bold #e05c5c]No config found at {path}.[/] Run [bold]warden init[/] first.")
        sys.exit(1)
    with p.open() as f:
        return yaml.safe_load(f) or {}


def _get_passphrase() -> str:
    passphrase = os.environ.get("WARDEN_PASSPHRASE")
    if not passphrase:
        console.print("[bold #e6b35c]WARDEN_PASSPHRASE not set in your environment/.env file.[/]")
        passphrase = click.prompt("Enter a passphrase to encrypt local snapshots", hide_input=True)
    return passphrase


@click.group()
def cli():
    load_dotenv()


@cli.command()
@click.option("--config", default="config.yaml", help="Where to write the starter config.")
def init(config: str):
    """Create a starter config.yaml and remind you to set your secrets."""
    console.print(Panel.fit(BANNER, border_style="#4fd1c5"))
    if Path(config).exists():
        console.print(f"[#e6b35c]{config} already exists — leaving it alone.[/]")
    else:
        Path(config).write_text(
            "targets:\n"
            "  - name: \"Example: a vendor's status page\"\n"
            "    url: \"https://example.com/status\"\n"
            "    selector: \"main\"\n"
        )
        console.print(f"[bold #4fd1c5]Created {config}.[/] Add the pages you want to watch.")
    console.print(
        "\nSet these before your first run (in a [bold].env[/] file or your shell):\n"
        "  [bold]WARDEN_PASSPHRASE[/]   — encrypts everything Warden saves locally\n"
        "  [bold]ANTHROPIC_API_KEY[/]  — optional, enables AI-written change summaries\n"
    )


@cli.command()
@click.option("--config", default="config.yaml", help="Path to config.yaml.")
@click.option("--data-dir", default=".warden_data", help="Where encrypted snapshots are stored.")
@click.option("--ignore-robots", is_flag=True, help="Bypass robots.txt checks. Only use with explicit permission.")
def run(config: str, data_dir: str, ignore_robots: bool):
    """Fetch every target, diff it against the last encrypted snapshot, and report what changed."""
    console.print(Panel.fit(BANNER, border_style="#4fd1c5"))
    cfg = _load_config(config)
    targets = cfg.get("targets", [])
    if not targets:
        console.print("[#e6b35c]No targets in config. Add some under `targets:` first.[/]")
        return

    passphrase = _get_passphrase()
    store = SnapshotStore(data_dir, passphrase)

    table = Table(box=box.SIMPLE_HEAVY, show_lines=False)
    table.add_column("Target", style="bold")
    table.add_column("Status")
    table.add_column("Severity")
    table.add_column("Summary", overflow="fold")

    for target in targets:
        name = target.get("name", target["url"])
        with console.status(f"[#4fd1c5]Checking {name}..."):
            try:
                result = fetch(
                    target["url"],
                    selector=target.get("selector"),
                    ignore_robots=ignore_robots,
                )
                diff = store.diff(target["url"], result.text)

                if not diff.changed:
                    table.add_row(name, "[dim]no change[/]", "—", "—")
                    continue

                assessment = assess_change(diff.unified_diff, diff.old_text, diff.new_text)
                store.save(target["url"], result.text)

                label, style = SEVERITY_STYLE.get(assessment.severity, ("MINOR", "white"))
                table.add_row(name, "[bold #4fd1c5]changed[/]", f"[{style}]{label}[/]", assessment.summary)

            except RobotsDisallowedError as exc:
                table.add_row(name, "[#e6b35c]skipped[/]", "—", str(exc))
            except ScraperError as exc:
                table.add_row(name, "[bold #e05c5c]error[/]", "—", str(exc))

    console.print(table)
    console.print(
        f"\n[dim]Snapshots stored encrypted in ./{data_dir} — "
        f"only readable with your WARDEN_PASSPHRASE.[/dim]"
    )


@cli.command(name="list")
@click.option("--config", default="config.yaml", help="Path to config.yaml.")
def list_targets(config: str):
    """List the pages currently being watched."""
    cfg = _load_config(config)
    targets = cfg.get("targets", [])
    if not targets:
        console.print("[#e6b35c]No targets configured yet.[/]")
        return
    table = Table(box=box.SIMPLE_HEAVY)
    table.add_column("Name", style="bold")
    table.add_column("URL")
    table.add_column("Selector")
    for t in targets:
        table.add_row(t.get("name", "—"), t["url"], t.get("selector") or "(whole page)")
    console.print(table)


def main():
    cli()


if __name__ == "__main__":
    main()
