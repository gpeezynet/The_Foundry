"""
Scoring for movie storyboard packs.
"""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from ...config import get_git_commit
from ...history import record_score as save_to_history
from ...types import (
    CategoryScore,
    LineFeedback,
    ScoreCategory,
    ScoringReport,
    Severity,
)
from .validator import BEAT_HEADINGS, validate_movie_pack


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig", errors="replace")


def _find_section(content: str, header: str) -> tuple[int, str]:
    pattern = re.compile(rf"^#{{1,6}}\s+{re.escape(header)}\s*$", re.MULTILINE)
    match = pattern.search(content)
    if not match:
        return (0, "")
    start = match.end()
    level = content[match.start() : match.end()].count("#")
    next_header = re.compile(rf"^#{{1,{level}}}\s+", re.MULTILINE)
    next_match = next_header.search(content, start)
    end = next_match.start() if next_match else len(content)
    section = content[start:end].strip()
    line = content[: match.start()].count("\n") + 1
    return line, section


def _line_for_pattern(content: str, pattern: str) -> int:
    match = re.search(pattern, content, re.IGNORECASE | re.MULTILINE)
    if not match:
        return 1
    return content[: match.start()].count("\n") + 1


def _count_setpieces(beat_sheet: str) -> int:
    lines = beat_sheet.splitlines()
    count = 0
    for line in lines:
        lower = line.lower()
        if "set piece" in lower:
            count += 1
    return count


def _extract_protagonist_name(story_bible: str) -> str:
    line, section = _find_section(story_bible, "Protagonist")
    if not section:
        return ""
    match = re.search(r"Name:\s*([A-Za-z][A-Za-z0-9' -]+)", section, re.IGNORECASE)
    if match:
        return match.group(1).strip()
    first_line = next((item.strip("- ").strip() for item in section.splitlines() if item.strip()), "")
    if ":" in first_line:
        first_line = first_line.split(":", 1)[-1].strip()
    return first_line


def _score_clarity(movie_one_pager: str) -> CategoryScore:
    feedback: list[LineFeedback] = []
    score = 25

    hook_line, hook_text = _find_section(movie_one_pager, "Hook")
    if not hook_text:
        feedback.append(
            LineFeedback(
                file="MOVIE_ONE_PAGER.md",
                line=1,
                severity=Severity.ERROR,
                rule_id="clarity-hook-missing",
                message="Hook section is missing.",
                fix_hint="Add a concise Hook section with one line.",
            )
        )
        score -= 10
    else:
        word_count = len(hook_text.split())
        if word_count > 30:
            feedback.append(
                LineFeedback(
                    file="MOVIE_ONE_PAGER.md",
                    line=hook_line,
                    severity=Severity.WARNING,
                    rule_id="clarity-hook-too-long",
                    message=f"Hook is {word_count} words (max 30).",
                    fix_hint="Reduce the hook to 30 words or fewer.",
                )
            )
            score -= 6

    return CategoryScore(
        category=ScoreCategory.CLARITY,
        score=max(score, 0),
        max_score=25,
        weight=0.25,
        feedback=feedback,
    )


def _score_completeness(beat_sheet: str) -> CategoryScore:
    feedback: list[LineFeedback] = []
    score = 20

    for heading in BEAT_HEADINGS:
        pattern = rf"^#{{1,6}}\s+{re.escape(heading)}\s*$"
        if not re.search(pattern, beat_sheet, re.MULTILINE):
            feedback.append(
                LineFeedback(
                    file="BEAT_SHEET.md",
                    line=1,
                    severity=Severity.ERROR,
                    rule_id="completeness-missing-turning-point",
                    message=f"Missing required turning point: {heading}.",
                    fix_hint=f"Add a markdown heading exactly named '{heading}'.",
                )
            )
            score -= 4

    return CategoryScore(
        category=ScoreCategory.COMPLETENESS,
        score=max(score, 0),
        max_score=20,
        weight=0.20,
        feedback=feedback,
    )


def _score_consistency(story_bible: str, one_pager: str, scene_list: str) -> CategoryScore:
    feedback: list[LineFeedback] = []
    score = 20

    protagonist = _extract_protagonist_name(story_bible)
    if protagonist:
        one_pager_has = protagonist.lower() in one_pager.lower()
        scene_has = protagonist.lower() in scene_list.lower()
        if not one_pager_has or not scene_has:
            target_file = "MOVIE_ONE_PAGER.md" if not one_pager_has else "SCENE_LIST.md"
            target_content = one_pager if not one_pager_has else scene_list
            feedback.append(
                LineFeedback(
                    file=target_file,
                    line=_line_for_pattern(target_content, r"."),
                    severity=Severity.WARNING,
                    rule_id="consistency-character-name-mismatch",
                    message=f"Protagonist '{protagonist}' is not used consistently across files.",
                    fix_hint="Use the exact protagonist name across STORY_BIBLE, MOVIE_ONE_PAGER, and SCENE_LIST.",
                )
            )
            score -= 8

    return CategoryScore(
        category=ScoreCategory.CONSISTENCY,
        score=max(score, 0),
        max_score=20,
        weight=0.20,
        feedback=feedback,
    )


def _score_buildability(tickets: str) -> CategoryScore:
    feedback: list[LineFeedback] = []
    score = 20

    phase_headings = [match.group(1).strip() for match in re.finditer(r"^##\s+(.+?)\s*$", tickets, re.MULTILINE)]
    if phase_headings:
        for phase in phase_headings:
            section_start = _line_for_pattern(tickets, rf"^##\s+{re.escape(phase)}\s*$")
            phase_block_line = section_start
            lines = tickets.splitlines()
            start_idx = max(section_start - 1, 0)
            end_idx = len(lines)
            for row in range(start_idx + 1, len(lines)):
                if re.match(r"^##\s+", lines[row].strip()):
                    end_idx = row
                    break
            phase_lines = lines[start_idx + 1 : end_idx]
            tickets_in_phase = [
                line.strip() for line in phase_lines if re.match(r"^-\s+", line.strip())
            ]
            dod_count = sum(1 for line in tickets_in_phase if "DoD:" in line or "**DoD**" in line)
            if dod_count < len(tickets_in_phase):
                feedback.append(
                    LineFeedback(
                        file="PRODUCTION_TICKETS.md",
                        line=phase_block_line,
                        severity=Severity.WARNING,
                        rule_id="buildability-tickets-no-dod",
                        message=f"Phase '{phase}' has tickets without DoD criteria.",
                        fix_hint="Ensure every ticket includes explicit DoD criteria.",
                    )
                )
                score -= 4

    return CategoryScore(
        category=ScoreCategory.BUILDABILITY,
        score=max(score, 0),
        max_score=20,
        weight=0.20,
        feedback=feedback,
    )


def _score_watchability(beat_sheet: str) -> CategoryScore:
    feedback: list[LineFeedback] = []
    score = 15
    set_piece_count = _count_setpieces(beat_sheet)

    if set_piece_count < 3:
        feedback.append(
            LineFeedback(
                file="BEAT_SHEET.md",
                line=1,
                severity=Severity.WARNING,
                rule_id="watchability-no-setpieces",
                message=f"Only {set_piece_count} set pieces found; minimum is 3.",
                fix_hint="Add at least three distinct set pieces in the beat sheet.",
            )
        )
        score -= 8

    return CategoryScore(
        category=ScoreCategory.PLAYTESTABILITY,
        score=max(score, 0),
        max_score=15,
        weight=0.15,
        feedback=feedback,
    )


def score_movie_pack(
    pack_path: Path,
    threshold: int = 70,
    record_history: bool = True,
) -> ScoringReport:
    pack_path = Path(pack_path).resolve()
    if not pack_path.is_dir():
        raise ValueError(f"Not a directory: {pack_path}")

    validation = validate_movie_pack(pack_path, write_report=True)

    movie_one_pager = _read_text(pack_path / "MOVIE_ONE_PAGER.md")
    story_bible = _read_text(pack_path / "STORY_BIBLE.md")
    beat_sheet = _read_text(pack_path / "BEAT_SHEET.md")
    scene_list = _read_text(pack_path / "SCENE_LIST.md")
    tickets = _read_text(pack_path / "PRODUCTION_TICKETS.md")

    clarity = _score_clarity(movie_one_pager)
    completeness = _score_completeness(beat_sheet)
    consistency = _score_consistency(story_bible, movie_one_pager, scene_list)
    buildability = _score_buildability(tickets)
    watchability = _score_watchability(beat_sheet)

    breakdown = {
        ScoreCategory.CLARITY: clarity,
        ScoreCategory.COMPLETENESS: completeness,
        ScoreCategory.CONSISTENCY: consistency,
        ScoreCategory.BUILDABILITY: buildability,
        ScoreCategory.PLAYTESTABILITY: watchability,
    }

    all_feedback: list[LineFeedback] = []
    for category in breakdown.values():
        all_feedback.extend(category.feedback)

    if not validation.passed:
        all_feedback.append(
            LineFeedback(
                file="VALIDATION_REPORT.md",
                line=1,
                severity=Severity.ERROR,
                rule_id="validation-failed",
                message="Movie pack validation failed; see VALIDATION_REPORT.md for details.",
                fix_hint="Resolve all validation issues before finalizing score improvements.",
            )
        )

    total_score = sum(category.score for category in breakdown.values())
    report = ScoringReport(
        pack_path=str(pack_path),
        pack_name=pack_path.name,
        timestamp=datetime.now(),
        total_score=total_score,
        max_score=100,
        threshold=threshold,
        passed=total_score >= threshold,
        breakdown=breakdown,
        feedback=all_feedback,
        git_commit=get_git_commit(pack_path),
        pack_type="movie_storyboard_pack",
    )

    if record_history:
        try:
            save_to_history(report)
        except Exception:
            pass

    return report
