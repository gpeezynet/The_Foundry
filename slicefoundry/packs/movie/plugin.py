"""
Movie storyboard pack plugin.
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path
from typing import Optional

from ..base import PackPlugin
from .scoring import score_movie_pack
from .validator import MOVIE_REQUIRED_FILES, compute_budget, validate_movie_pack


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _template_dir() -> Path:
    return _repo_root() / "docs" / "packs" / "movie_storyboard_pack" / "_TEMPLATE"


def _replace_placeholders(content: str, codename: str, title: str, minutes: int) -> str:
    target, min_scenes, max_scenes = compute_budget(minutes)
    content = content.replace("{{TITLE}}", title)
    content = content.replace("{{CODENAME}}", codename)
    content = content.replace("{{MINUTES}}", str(minutes))
    content = content.replace("{{SCENES_TARGET}}", str(target))
    content = content.replace("{{MIN_SCENES}}", str(min_scenes))
    content = content.replace("{{MAX_SCENES}}", str(max_scenes))
    return content


def movie_create(codename: str, title: Optional[str], minutes: int) -> int:
    from ...console import print_error, print_info, print_success

    if minutes <= 0:
        print_error("--minutes must be a positive integer")
        return 2

    template_dir = _template_dir()
    if not template_dir.exists():
        print_error(f"Template not found: {template_dir}")
        return 1

    target_dir = (Path.cwd() / codename).resolve()
    if target_dir.exists():
        print_error(f"Pack already exists: {target_dir}")
        return 1

    target_dir.mkdir(parents=True)
    resolved_title = title or codename.replace("_", " ").title()

    for template_file in template_dir.iterdir():
        if not template_file.is_file():
            continue
        content = template_file.read_text(encoding="utf-8")
        rendered = _replace_placeholders(content, codename, resolved_title, minutes)
        (target_dir / template_file.name).write_text(rendered, encoding="utf-8")

    pack_toml = (
        f'type = "movie"\n'
        f'minutes = {minutes}\n'
        f'title = "{resolved_title}"\n'
        f'plugin_id = "movie_storyboard_pack"\n'
    )
    (target_dir / "pack.toml").write_text(pack_toml, encoding="utf-8")

    print_success(f"Created new movie pack: {target_dir}")
    print_info(f"Title: {resolved_title}")
    print_info(f"Runtime target minutes: {minutes}")
    print("\nNext steps:")
    print(f"  1. Edit the files in {target_dir}")
    print(f"  2. Run: slicefoundry validate {target_dir}")
    print(f"  3. Run: slicefoundry score {target_dir}")
    return 0


def movie_validate(pack_path: Path) -> int:
    from ...console import print_error, print_success, print_warning

    if not pack_path.is_dir():
        print_error(f"Not a directory: {pack_path}")
        return 2

    try:
        result = validate_movie_pack(pack_path, write_report=True)
    except Exception as exc:
        print_error(str(exc))
        return 2

    if result.passed:
        print_success("Movie pack validation passed")
        return 0

    print_warning(f"Movie pack validation failed ({len(result.issues)} issue(s))")
    for issue in result.issues:
        print(
            f"- {issue.location()} [{issue.rule_id}] {issue.message} | Fix: {issue.fix_hint}"
        )
    return 1


def movie_score(
    pack_path: Path,
    threshold: int,
    json_output: bool,
    quiet: bool,
    brief: bool,
    no_history: bool,
) -> int:
    from ...console import print_comparison, print_error, print_scoring_report
    from ...history import get_history_db

    if not pack_path.is_dir():
        print_error(f"Not a directory: {pack_path}")
        return 2

    try:
        report = score_movie_pack(
            pack_path=pack_path,
            threshold=threshold,
            record_history=not no_history,
        )
    except Exception as exc:
        print_error(str(exc))
        return 2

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


def movie_export(pack_path: Path) -> int:
    from ...console import print_error, print_info, print_success

    if not pack_path.is_dir():
        print_error(f"Not a directory: {pack_path}")
        return 2

    export_dir = _repo_root() / "exports" / pack_path.name
    export_dir.mkdir(parents=True, exist_ok=True)
    zip_path = export_dir / f"{pack_path.name}.zip"

    files_to_include = [name for name in MOVIE_REQUIRED_FILES if (pack_path / name).exists()]
    for config_name in ("pack.toml", "foundry_pack.toml"):
        if (pack_path / config_name).exists():
            files_to_include.append(config_name)

    try:
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
            for name in files_to_include:
                bundle.write(pack_path / name, arcname=name)
    except Exception as exc:
        print_error(str(exc))
        return 1

    print_info(f"Exporting movie pack ZIP for: {pack_path.name}")
    print_success(f"Created ZIP: {zip_path}")
    return 0


def movie_deck(pack_path: Path, output: Optional[str], theme: Optional[str]) -> int:
    print("Movie deck export not supported in v0.1. Use `slicefoundry export <pack>` (ZIP).")
    return 1


MOVIE_PLUGIN = PackPlugin(
    plugin_id="movie_storyboard_pack",
    aliases=("movie", "movie_storyboard_pack"),
    signature_files=("MOVIE_ONE_PAGER.md", "BEAT_SHEET.md", "SCENE_LIST.md"),
    create=movie_create,
    validate=movie_validate,
    score=movie_score,
    export=movie_export,
    deck=movie_deck,
)
