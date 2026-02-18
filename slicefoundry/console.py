"""
Rich console output formatting for SliceFoundry.

Provides consistent, beautiful CLI output using the rich library.
"""

from typing import Optional

from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn
from rich.table import Table
from rich.text import Text
from rich.theme import Theme
from rich.tree import Tree

from .types import (
    LineFeedback,
    ScoringReport,
    Severity,
    ScoreCategory,
    HistoryEntry,
)

# =============================================================================
# Theme and Console Setup
# =============================================================================

SLICEFOUNDRY_THEME = Theme({
    "info": "cyan",
    "success": "green",
    "warning": "yellow",
    "error": "red bold",
    "score.high": "green bold",
    "score.medium": "yellow",
    "score.low": "red",
    "category": "blue bold",
    "file": "cyan",
    "line": "dim",
    "rule": "magenta",
    "hint": "dim italic",
})

console = Console(theme=SLICEFOUNDRY_THEME)
err_console = Console(stderr=True, theme=SLICEFOUNDRY_THEME)


# =============================================================================
# Progress Indicators
# =============================================================================

def create_progress() -> Progress:
    """Create a progress bar for multi-step operations."""
    return Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        console=console,
    )


def create_spinner() -> Progress:
    """Create a simple spinner for indeterminate operations."""
    return Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    )


# =============================================================================
# Score Display
# =============================================================================

def score_color(score: int, max_score: int) -> str:
    """Get the color style for a score."""
    pct = (score / max_score * 100) if max_score > 0 else 0
    if pct >= 70:
        return "score.high"
    elif pct >= 50:
        return "score.medium"
    else:
        return "score.low"


def score_bar(score: int, max_score: int, width: int = 10) -> str:
    """Create a visual score bar."""
    filled = int((score / max_score) * width) if max_score > 0 else 0
    empty = width - filled
    return f"[{score_color(score, max_score)}]{'█' * filled}[/][dim]{'░' * empty}[/]"


def category_label(report: ScoringReport, category: ScoreCategory) -> str:
    """Get display label for a score category."""
    if (
        report.pack_type == "movie_storyboard_pack"
        and category == ScoreCategory.PLAYTESTABILITY
    ):
        return "Watchability"
    return category.value.title()


def print_scoring_report(report: ScoringReport, show_feedback: bool = True) -> None:
    """
    Print a complete scoring report with rich formatting.

    Args:
        report: The scoring report to display
        show_feedback: Whether to show detailed feedback items
    """
    # Header panel
    title = f"SliceFoundry Score: {report.pack_name}"

    header = Text()
    header.append(f"\nTotal Score: ", style="bold")
    header.append(f"{report.total_score}", style=score_color(report.total_score, 100))
    header.append(f"/100  ")
    if report.passed:
        header.append("PASS", style="success")
    else:
        header.append("FAIL", style="error")
    header.append("\n")

    console.print(Panel(header, title=title, border_style="blue"))

    # Category breakdown table
    table = Table(show_header=True, header_style="bold", box=None)
    table.add_column("Category", style="category", width=20)
    table.add_column("Score", justify="right", width=8)
    table.add_column("", width=12)  # Bar
    table.add_column("Issues", justify="right", width=8)

    for category, cat_score in report.breakdown.items():
        issue_count = len(cat_score.feedback)
        issue_text = f"[warning]{issue_count}[/]" if issue_count > 0 else "[dim]0[/]"

        table.add_row(
            category_label(report, category),
            f"[{score_color(cat_score.score, cat_score.max_score)}]{cat_score.score}/{cat_score.max_score}[/]",
            score_bar(cat_score.score, cat_score.max_score),
            issue_text,
        )

    console.print(table)
    console.print()

    # Feedback section
    if show_feedback and report.feedback:
        console.print(f"[bold]Feedback ({len(report.feedback)} items)[/]")
        console.print("─" * 60)

        for feedback in report.feedback:
            print_feedback_item(feedback)

    # Summary
    if report.summary:
        console.print()
        console.print(Panel(report.summary, title="Summary", border_style="dim"))


def print_feedback_item(feedback: LineFeedback) -> None:
    """Print a single feedback item."""
    # Severity icon
    icons = {
        Severity.ERROR: "[error]✗[/]",
        Severity.WARNING: "[warning]⚠[/]",
        Severity.SUGGESTION: "[info]○[/]",
    }
    icon = icons.get(feedback.severity, "•")

    # Location
    location = f"[file]{feedback.file}[/]:[line]{feedback.line}[/]"
    if feedback.related_file:
        location += f" ↔ [file]{feedback.related_file}[/]"
        if feedback.related_line:
            location += f":[line]{feedback.related_line}[/]"

    # Rule ID
    rule = f"[rule][{feedback.rule_id}][/]"

    console.print(f" {icon} {location} {rule}")
    console.print(f"    {feedback.message}")

    if feedback.fix_hint:
        console.print(f"    [hint]→ {feedback.fix_hint}[/]")

    console.print()


# =============================================================================
# History Display
# =============================================================================

def print_history(entries: list[HistoryEntry], pack_name: Optional[str] = None) -> None:
    """Print scoring history in a table."""
    if not entries:
        console.print("[dim]No history found.[/]")
        return

    title = f"Score History: {pack_name}" if pack_name else "Score History"
    table = Table(title=title, show_header=True, header_style="bold")

    table.add_column("Date", style="dim", width=20)
    table.add_column("Pack", width=20)
    table.add_column("Score", justify="right", width=8)
    table.add_column("Status", width=8)
    table.add_column("Commit", width=10)

    for entry in entries:
        status = "[success]PASS[/]" if entry.passed else "[error]FAIL[/]"
        commit = entry.git_commit[:7] if entry.git_commit else "[dim]—[/]"
        date = entry.timestamp.strftime("%Y-%m-%d %H:%M")

        table.add_row(
            date,
            entry.pack_name,
            f"[{score_color(entry.score, 100)}]{entry.score}[/]",
            status,
            commit,
        )

    console.print(table)


def print_score_trend(trend: list[tuple], pack_name: str) -> None:
    """Print a simple ASCII trend chart."""
    if not trend:
        console.print("[dim]No trend data available.[/]")
        return

    console.print(f"\n[bold]Score Trend: {pack_name}[/]\n")

    # Simple sparkline representation
    scores = [score for _, score in trend]
    min_score = min(scores)
    max_score = max(scores)
    range_score = max_score - min_score or 1

    chart_height = 5
    chart_width = len(scores)

    # Build the chart
    for row in range(chart_height, -1, -1):
        threshold = min_score + (row / chart_height) * range_score
        line = ""
        for score in scores:
            if score >= threshold:
                line += f"[{score_color(int(score), 100)}]█[/]"
            else:
                line += " "

        # Add axis label
        if row == chart_height:
            console.print(f" {max_score:3d} │{line}")
        elif row == 0:
            console.print(f" {min_score:3d} │{line}")
        else:
            console.print(f"     │{line}")

    # X-axis
    console.print(f"     └{'─' * chart_width}")

    # Latest score
    latest = scores[-1] if scores else 0
    delta = scores[-1] - scores[0] if len(scores) > 1 else 0
    delta_str = f"+{delta}" if delta > 0 else str(delta)
    delta_style = "success" if delta > 0 else "error" if delta < 0 else "dim"

    console.print(f"\n Latest: [{score_color(int(latest), 100)}]{int(latest)}[/]  Change: [{delta_style}]{delta_str}[/]")


def print_comparison(comparison: dict) -> None:
    """Print a score comparison with the previous result."""
    if not comparison:
        console.print("[dim]No previous score to compare.[/]")
        return

    delta = comparison["delta"]
    arrow = "↑" if delta > 0 else "↓" if delta < 0 else "→"
    delta_style = "success" if delta > 0 else "error" if delta < 0 else "dim"

    console.print(f"\n[bold]Comparison with Previous[/]")
    console.print(f"  Previous: {comparison['previous_score']}/100")
    console.print(f"  Current:  {comparison['current_score']}/100")
    console.print(f"  Change:   [{delta_style}]{arrow} {abs(delta)} points[/]")

    if comparison.get("previous_commit"):
        console.print(f"  Commit:   {comparison['previous_commit']}")


# =============================================================================
# Validation Display
# =============================================================================

def print_validation_results(errors: list[str], warnings: list[str]) -> None:
    """Print validation results."""
    if not errors and not warnings:
        console.print("[success]✓ Validation passed[/]")
        return

    if errors:
        console.print(f"\n[error]Errors ({len(errors)})[/]")
        for error in errors:
            console.print(f"  [error]✗[/] {error}")

    if warnings:
        console.print(f"\n[warning]Warnings ({len(warnings)})[/]")
        for warning in warnings:
            console.print(f"  [warning]⚠[/] {warning}")


# =============================================================================
# Pack Display
# =============================================================================

def print_pack_tree(pack_path: str, files: dict[str, bool]) -> None:
    """Print a tree view of pack files."""
    from pathlib import Path

    pack_name = Path(pack_path).name
    tree = Tree(f"[bold]{pack_name}[/]")

    for filename, exists in sorted(files.items()):
        if exists:
            tree.add(f"[success]✓[/] [file]{filename}[/]")
        else:
            tree.add(f"[error]✗[/] [dim]{filename}[/] (missing)")

    console.print(tree)


def print_pack_list(packs: list[dict]) -> None:
    """Print a list of packs with their status."""
    if not packs:
        console.print("[dim]No packs found.[/]")
        return

    table = Table(show_header=True, header_style="bold")
    table.add_column("Pack", width=25)
    table.add_column("Latest Score", justify="right", width=12)
    table.add_column("Status", width=8)
    table.add_column("Entries", justify="right", width=8)
    table.add_column("Last Updated", width=20)

    for pack in packs:
        status = "[success]PASS[/]" if pack.get("latest_passed") else "[error]FAIL[/]"
        score = pack.get("latest_score", 0)

        table.add_row(
            pack["pack_name"],
            f"[{score_color(score, 100)}]{score}[/]",
            status,
            str(pack.get("entry_count", 0)),
            pack.get("latest_timestamp", "—")[:16],
        )

    console.print(table)


# =============================================================================
# General Utilities
# =============================================================================

def print_success(message: str) -> None:
    """Print a success message."""
    console.print(f"[success]✓[/] {message}")


def print_error(message: str) -> None:
    """Print an error message to stderr."""
    err_console.print(f"[error]✗ Error:[/] {message}")


def print_warning(message: str) -> None:
    """Print a warning message."""
    console.print(f"[warning]⚠[/] {message}")


def print_info(message: str) -> None:
    """Print an info message."""
    console.print(f"[info]ℹ[/] {message}")


def confirm(message: str, default: bool = False) -> bool:
    """Ask for user confirmation."""
    from rich.prompt import Confirm
    return Confirm.ask(message, default=default, console=console)
