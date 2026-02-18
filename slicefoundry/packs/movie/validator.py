"""
Validation for movie storyboard packs.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


MOVIE_REQUIRED_FILES = [
    "MOVIE_ONE_PAGER.md",
    "STORY_BIBLE.md",
    "BEAT_SHEET.md",
    "SCENE_LIST.md",
    "SHOTLIST.md",
    "STORYBOARD_PROMPTS.md",
    "ASSET_MANIFEST.yml",
    "PRODUCTION_TICKETS.md",
    "VALIDATION_REPORT.md",
]

BEAT_HEADINGS = [
    "Inciting Incident",
    "Act 1 Turn",
    "Midpoint",
    "All Is Lost",
    "Climax",
    "Resolution",
]

REQUIRED_PHASES = [
    "Pre-pro",
    "Production",
    "Post",
    "Review",
    "Final export",
]

SCENE_FIELD_LABELS = ["Location", "Characters", "Goal", "Conflict", "Turn", "Outcome"]

PLACEHOLDER_PATTERNS = [
    re.compile(r"\[\[TODO\]\]", re.IGNORECASE),
    re.compile(r"<<TODO>>", re.IGNORECASE),
    re.compile(r"\bTBD\b", re.IGNORECASE),
    re.compile(r"TO BE DETERMINED", re.IGNORECASE),
]


@dataclass
class ValidationIssue:
    file: str
    rule_id: str
    message: str
    fix_hint: str
    line: Optional[int] = None
    section: Optional[str] = None

    def location(self) -> str:
        if self.line is not None:
            return f"{self.file}:{self.line}"
        if self.section:
            return f"{self.file}:{self.section}"
        return self.file


@dataclass
class ValidationResult:
    passed: bool
    minutes: int
    scenes_target: int
    min_scenes: int
    max_scenes: int
    actual_scenes: int
    issues: list[ValidationIssue] = field(default_factory=list)


@dataclass
class ParsedScene:
    number: int
    title: str
    line: int
    fields: dict[str, tuple[str, int]]


def _load_toml(path: Path) -> dict:
    import sys

    toml_text = path.read_text(encoding="utf-8-sig")

    if sys.version_info >= (3, 11):
        import tomllib

        return tomllib.loads(toml_text)
    import tomli

    return tomli.loads(toml_text)


def read_minutes(pack_path: Path, default_minutes: int = 90) -> int:
    for name in ("pack.toml", "foundry_pack.toml"):
        config_path = pack_path / name
        if not config_path.exists():
            continue
        try:
            data = _load_toml(config_path)
        except Exception:
            continue
        value = data.get("minutes")
        if value is None and isinstance(data.get("pack"), dict):
            value = data["pack"].get("minutes")
        if isinstance(value, int) and value > 0:
            return value
    return default_minutes


def compute_budget(minutes: int) -> tuple[int, int, int]:
    scenes_target = max(25, min(60, round(minutes / 2.0)))
    min_scenes = math.floor(scenes_target * 0.8)
    max_scenes = math.ceil(scenes_target * 1.2)
    return scenes_target, min_scenes, max_scenes


def _line_number(content: str, pattern: str, flags: int = 0) -> int:
    match = re.search(pattern, content, flags)
    if not match:
        return 1
    return content[: match.start()].count("\n") + 1


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig")


def _has_placeholder(text: str) -> bool:
    return any(pattern.search(text) for pattern in PLACEHOLDER_PATTERNS)


def _scan_placeholders(content: str) -> list[tuple[int, str]]:
    hits: list[tuple[int, str]] = []
    for lineno, line in enumerate(content.splitlines(), 1):
        for pattern in PLACEHOLDER_PATTERNS:
            if pattern.search(line):
                hits.append((lineno, line.strip()))
                break
    return hits


def _parse_scenes(scene_text: str) -> list[ParsedScene]:
    lines = scene_text.splitlines()
    scenes: list[ParsedScene] = []
    scene_indices: list[tuple[int, int, str]] = []
    heading_re = re.compile(r"^##\s+S(\d+)\b(?:\s*[—-]\s*(.*))?$")

    for idx, line in enumerate(lines):
        match = heading_re.match(line.strip())
        if match:
            scene_indices.append((idx, int(match.group(1)), (match.group(2) or "").strip()))

    for i, (start_idx, number, title) in enumerate(scene_indices):
        end_idx = scene_indices[i + 1][0] if i + 1 < len(scene_indices) else len(lines)
        fields: dict[str, tuple[str, int]] = {}
        for row in range(start_idx + 1, end_idx):
            stripped = lines[row].strip()
            field_match = re.match(
                r"^(Location|Characters|Goal|Conflict|Turn|Outcome):\s*(.+)$", stripped
            )
            if not field_match:
                continue
            fields[field_match.group(1)] = (field_match.group(2).strip(), row + 1)
        scenes.append(
            ParsedScene(
                number=number,
                title=title,
                line=start_idx + 1,
                fields=fields,
            )
        )

    return scenes


def _count_yaml_list_items(text: str, key: str) -> int:
    lines = text.splitlines()
    count = 0
    for idx, line in enumerate(lines):
        if not re.match(rf"^{re.escape(key)}:\s*$", line.strip()):
            continue
        for row in range(idx + 1, len(lines)):
            current = lines[row]
            if not current.strip():
                continue
            if re.match(r"^\S", current):
                break
            if re.match(r"^\s*-\s+", current):
                count += 1
        break
    return count


def _parse_phases(text: str) -> dict[str, tuple[int, str]]:
    lines = text.splitlines()
    phases: dict[str, tuple[int, str]] = {}
    headings: list[tuple[int, str]] = []
    for idx, line in enumerate(lines):
        match = re.match(r"^##\s+(.+?)\s*$", line.strip())
        if match:
            headings.append((idx, match.group(1).strip()))

    for i, (start, name) in enumerate(headings):
        end = headings[i + 1][0] if i + 1 < len(headings) else len(lines)
        body = "\n".join(lines[start + 1 : end]).strip()
        phases[name] = (start + 1, body)
    return phases


def validate_movie_pack(
    pack_path: Path,
    minutes_override: Optional[int] = None,
    write_report: bool = True,
) -> ValidationResult:
    pack_path = Path(pack_path).resolve()
    minutes = minutes_override if minutes_override is not None else read_minutes(pack_path)
    scenes_target, min_scenes, max_scenes = compute_budget(minutes)
    issues: list[ValidationIssue] = []
    actual_scenes = 0

    if not pack_path.is_dir():
        raise ValueError(f"Not a directory: {pack_path}")

    for name in MOVIE_REQUIRED_FILES:
        if not (pack_path / name).is_file():
            issues.append(
                ValidationIssue(
                    file=name,
                    line=1,
                    rule_id="validation-missing-file",
                    message=f"Required file is missing: {name}",
                    fix_hint=f"Create {name}.",
                )
            )

    existing_required = [name for name in MOVIE_REQUIRED_FILES if (pack_path / name).is_file()]
    for name in existing_required:
        content = _read_text(pack_path / name)
        for line, snippet in _scan_placeholders(content):
            issues.append(
                ValidationIssue(
                    file=name,
                    line=line,
                    rule_id="validation-placeholder-token",
                    message=f"Unresolved placeholder token found: {snippet}",
                    fix_hint="Replace placeholders with final content.",
                )
            )

    beat_path = pack_path / "BEAT_SHEET.md"
    beat_content = _read_text(beat_path) if beat_path.exists() else ""
    if beat_content:
        for heading in BEAT_HEADINGS:
            if not re.search(rf"^#{{1,6}}\s+{re.escape(heading)}\s*$", beat_content, re.MULTILINE):
                issues.append(
                    ValidationIssue(
                        file="BEAT_SHEET.md",
                        line=1,
                        rule_id="validation-missing-turning-point",
                        message=f"Missing required beat heading: {heading}",
                        fix_hint=f"Add a markdown heading exactly named '{heading}'.",
                    )
                )

        ending_match = re.search(r"^Ending Locked:\s*(.+)$", beat_content, re.MULTILINE)
        if not ending_match:
            issues.append(
                ValidationIssue(
                    file="BEAT_SHEET.md",
                    line=1,
                    rule_id="validation-ending-not-locked",
                    message="Missing 'Ending Locked:' statement.",
                    fix_hint="Add 'Ending Locked: <specific ending outcome>'.",
                )
            )
        else:
            ending_line = beat_content[: ending_match.start()].count("\n") + 1
            ending_text = ending_match.group(1).strip()
            if not ending_text or _has_placeholder(ending_text):
                issues.append(
                    ValidationIssue(
                        file="BEAT_SHEET.md",
                        line=ending_line,
                        rule_id="validation-ending-placeholder",
                        message="Ending Locked statement is unresolved.",
                        fix_hint="Set a concrete, non-placeholder ending outcome.",
                    )
                )

    scene_path = pack_path / "SCENE_LIST.md"
    scene_content = _read_text(scene_path) if scene_path.exists() else ""
    if scene_content:
        scenes = _parse_scenes(scene_content)
        actual_scenes = len(scenes)

        for idx, scene in enumerate(scenes, start=1):
            if scene.number != idx:
                issues.append(
                    ValidationIssue(
                        file="SCENE_LIST.md",
                        line=scene.line,
                        rule_id="validation-scene-numbering-gap",
                        message=f"Expected S{idx} but found S{scene.number}.",
                        fix_hint="Ensure scene headers are continuous S1..SN with no gaps.",
                    )
                )

            for field_name in SCENE_FIELD_LABELS:
                if field_name not in scene.fields:
                    issues.append(
                        ValidationIssue(
                            file="SCENE_LIST.md",
                            line=scene.line,
                            section=f"S{scene.number}",
                            rule_id="validation-scene-missing-field",
                            message=f"S{scene.number} missing required field: {field_name}.",
                            fix_hint=f"Add a '{field_name}:' line under scene S{scene.number}.",
                        )
                    )

        if not (min_scenes <= actual_scenes <= max_scenes):
            issues.append(
                ValidationIssue(
                    file="SCENE_LIST.md",
                    line=1,
                    rule_id="validation-scene-count-budget",
                    message=(
                        f"Scene count {actual_scenes} is outside budget range "
                        f"[{min_scenes}, {max_scenes}]."
                    ),
                    fix_hint="Adjust scene count to fit runtime budget tolerance.",
                )
            )

    asset_path = pack_path / "ASSET_MANIFEST.yml"
    asset_content = _read_text(asset_path) if asset_path.exists() else ""
    if asset_content:
        protagonist_count = _count_yaml_list_items(asset_content, "protagonists")
        antagonist_count = _count_yaml_list_items(asset_content, "antagonistic_forces")
        location_count = _count_yaml_list_items(asset_content, "locations")
        props_count = _count_yaml_list_items(asset_content, "props")
        has_props_justification = bool(
            re.search(r"^props_justification:\s*\S+", asset_content, re.MULTILINE)
        )

        if protagonist_count < 1:
            issues.append(
                ValidationIssue(
                    file="ASSET_MANIFEST.yml",
                    line=1,
                    rule_id="validation-asset-no-protagonist",
                    message="At least one protagonist is required.",
                    fix_hint="Add at least one entry under protagonists.",
                )
            )
        if antagonist_count < 1:
            issues.append(
                ValidationIssue(
                    file="ASSET_MANIFEST.yml",
                    line=1,
                    rule_id="validation-asset-no-antagonist",
                    message="At least one antagonistic force is required.",
                    fix_hint="Add at least one entry under antagonistic_forces.",
                )
            )
        if location_count < 3:
            issues.append(
                ValidationIssue(
                    file="ASSET_MANIFEST.yml",
                    line=1,
                    rule_id="validation-asset-too-few-locations",
                    message=f"Only {location_count} locations found; minimum is 3.",
                    fix_hint="List at least three reusable locations.",
                )
            )
        if props_count < 5 and not has_props_justification:
            issues.append(
                ValidationIssue(
                    file="ASSET_MANIFEST.yml",
                    line=1,
                    rule_id="validation-asset-too-few-props",
                    message=f"Only {props_count} props found without justification.",
                    fix_hint="Add at least five props or include props_justification.",
                )
            )

    tickets_path = pack_path / "PRODUCTION_TICKETS.md"
    ticket_content = _read_text(tickets_path) if tickets_path.exists() else ""
    if ticket_content:
        phase_map = _parse_phases(ticket_content)
        for phase in REQUIRED_PHASES:
            if phase not in phase_map:
                issues.append(
                    ValidationIssue(
                        file="PRODUCTION_TICKETS.md",
                        line=1,
                        rule_id="validation-missing-phase",
                        message=f"Missing required phase: {phase}",
                        fix_hint=f"Add a '## {phase}' section with at least five tickets.",
                    )
                )
                continue
            phase_line, body = phase_map[phase]
            ticket_lines = [
                line
                for line in body.splitlines()
                if re.match(r"^\s*-\s+", line.strip())
            ]
            if len(ticket_lines) < 5:
                issues.append(
                    ValidationIssue(
                        file="PRODUCTION_TICKETS.md",
                        line=phase_line,
                        section=phase,
                        rule_id="validation-too-few-phase-tickets",
                        message=f"Phase '{phase}' has {len(ticket_lines)} tickets; minimum is 5.",
                        fix_hint="Add actionable ticket bullets to reach at least five.",
                    )
                )
            dod_lines = [
                line for line in ticket_lines if "DoD:" in line or "**DoD**" in line
            ]
            if len(dod_lines) < 5:
                issues.append(
                    ValidationIssue(
                        file="PRODUCTION_TICKETS.md",
                        line=phase_line,
                        section=phase,
                        rule_id="validation-missing-dod",
                        message=f"Phase '{phase}' does not include DoD on each ticket.",
                        fix_hint="Add 'DoD:' criteria to each ticket line.",
                    )
                )

    result = ValidationResult(
        passed=len(issues) == 0,
        minutes=minutes,
        scenes_target=scenes_target,
        min_scenes=min_scenes,
        max_scenes=max_scenes,
        actual_scenes=actual_scenes,
        issues=issues,
    )

    if write_report:
        write_validation_report(pack_path, result)

    return result


def write_validation_report(pack_path: Path, result: ValidationResult) -> None:
    report_path = pack_path / "VALIDATION_REPORT.md"
    lines = [
        "# The Foundry Validation Report",
        "",
        "## Budget Summary",
        f"- Minutes: {result.minutes}",
        f"- Scenes Target: {result.scenes_target}",
        f"- Scene Range: {result.min_scenes}-{result.max_scenes}",
        f"- Actual Scenes: {result.actual_scenes}",
        "",
        "## Status",
        "PASS" if result.passed else "FAIL",
        "",
        "## Issues",
    ]

    if not result.issues:
        lines.append("- None")
    else:
        for issue in result.issues:
            lines.append(
                f"- `{issue.location()}` [{issue.rule_id}] {issue.message} | Fix: {issue.fix_hint}"
            )

    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
