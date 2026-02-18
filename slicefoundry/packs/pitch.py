"""
Pitch-pack plugin adapter.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Optional

from .base import PackPlugin


def _get_repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _run_tool(tool_name: str, args: list[str]) -> int:
    root = _get_repo_root()
    tool_path = root / "tools" / tool_name

    if not tool_path.exists():
        print(f"Error: Tool not found: {tool_path}", file=sys.stderr)
        return 1

    cmd = [sys.executable, str(tool_path)] + args
    result = subprocess.run(cmd, cwd=str(root))
    return result.returncode


def pitch_create(codename: str, title: Optional[str], minutes: int) -> int:
    from ..console import print_info, print_success

    root = _get_repo_root()
    template_dir = root / "docs" / "pitches" / "_TEMPLATE"
    target_dir = root / "docs" / "pitches" / codename

    if target_dir.exists():
        print(f"Error: Pack already exists: {target_dir}", file=sys.stderr)
        return 1

    if not template_dir.exists():
        print(f"Error: Template not found: {template_dir}", file=sys.stderr)
        return 1

    target_dir.mkdir(parents=True)

    derived_title = title or codename.replace("_", " ").title()
    for template_file in template_dir.iterdir():
        if not template_file.is_file():
            continue
        content = template_file.read_text(encoding="utf-8")
        content = content.replace("{{TITLE}}", derived_title)
        content = content.replace("{{CODENAME}}", codename)
        content = content.replace("{{ TITLE }}", derived_title)
        content = content.replace("{{ CODENAME }}", codename)
        (target_dir / template_file.name).write_text(content, encoding="utf-8")

    print_success(f"Created new pitch pack: {target_dir}")
    print_info(f"Title: {derived_title}")
    print("\nNext steps:")
    print(f"  1. Edit the files in {target_dir}")
    print(f"  2. Run: slicefoundry validate {target_dir}")
    print(f"  3. Run: slicefoundry score {target_dir}")
    return 0


def pitch_validate(pack_path: Path) -> int:
    return _run_tool("validate_pitch_pack.py", [str(pack_path)])


def pitch_score(
    pack_path: Path,
    threshold: int,
    json_output: bool,
    quiet: bool,
    brief: bool,
    no_history: bool,
) -> int:
    from ..config import ensure_data_dir
    from ..console import (
        print_comparison,
        print_error,
        print_scoring_report,
    )
    from ..history import get_history_db
    from ..scoring import score_pack
    from ..types import REQUIRED_FILES

    ensure_data_dir()
    if not pack_path.is_dir():
        print_error(f"Not a directory: {pack_path}")
        return 2

    missing = [name for name in REQUIRED_FILES if not (pack_path / name).exists()]
    if missing:
        print_error(f"Missing required files: {', '.join(missing)}")
        return 2

    try:
        report = score_pack(
            pack_path,
            threshold=threshold,
            record_history=not no_history,
        )
        report.pack_type = "pitch_pack"

        if json_output:
            output = {
                "pack": str(report.pack_path),
                "pack_name": report.pack_name,
                "total_score": report.total_score,
                "threshold": report.threshold,
                "passed": report.passed,
                "breakdown": {
                    cat.value: {
                        "score": score.score,
                        "max": score.max_score,
                        "feedback_count": len(score.feedback),
                    }
                    for cat, score in report.breakdown.items()
                },
                "feedback": [
                    {
                        "file": f.file,
                        "line": f.line,
                        "severity": f.severity.value,
                        "rule_id": f.rule_id,
                        "message": f.message,
                        "fix_hint": f.fix_hint,
                    }
                    for f in report.feedback
                ],
            }
            print(json.dumps(output, indent=2))
        elif quiet:
            print(report.total_score)
        else:
            print_scoring_report(report, show_feedback=not brief)
            if not no_history:
                comparison = get_history_db().compare_to_previous(report)
                if comparison:
                    print_comparison(comparison)

        return 0 if report.passed else 1
    except Exception as exc:
        print_error(str(exc))
        return 2


def pitch_export(pack_path: Path) -> int:
    return _run_tool("export_notebooklm_bundle.py", [str(pack_path)])


def pitch_deck(pack_path: Path, output: Optional[str], theme: Optional[str]) -> int:
    from ..console import print_error, print_info, print_success

    try:
        from ..export.deck import generate_deck
    except ImportError:
        print_error("Deck export requires python-pptx. Install with: pip install slicefoundry[deck]")
        return 1

    if not pack_path.is_dir():
        print_error(f"Not a directory: {pack_path}")
        return 2

    output_path = output or f"{pack_path.name}_pitch.pptx"
    print_info(f"Generating pitch deck: {output_path}")

    try:
        generate_deck(
            pack_path=pack_path,
            output_path=output_path,
            theme=theme or "minimal",
        )
        print_success(f"Created deck: {output_path}")
        return 0
    except Exception as exc:
        print_error(str(exc))
        return 1


PITCH_PLUGIN = PackPlugin(
    plugin_id="pitch_pack",
    aliases=("pitch", "pitch_pack"),
    signature_files=(
        "PITCH_ONE_PAGER.md",
        "SLICE_SPEC.md",
        "ACT1_LEVEL_GRAPH.md",
        "BUILD_TICKETS.md",
        "PLAYTEST_SCRIPT.md",
    ),
    create=pitch_create,
    validate=pitch_validate,
    score=pitch_score,
    export=pitch_export,
    deck=pitch_deck,
)
