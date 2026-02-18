"""
Movie pack plugin tests.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import hashlib
from pathlib import Path
from typing import Optional

import pytest

from slicefoundry.packs import PackDetectionError, get_registry


REPO_ROOT = Path(__file__).resolve().parent.parent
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


def run_cli(args: list[str], cwd: Optional[Path] = None) -> subprocess.CompletedProcess:
    env = dict(**os.environ)
    existing = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = str(REPO_ROOT) if not existing else f"{REPO_ROOT}{os.pathsep}{existing}"
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run(
        [sys.executable, "-m", "slicefoundry.cli", *args],
        cwd=str(cwd or REPO_ROOT),
        capture_output=True,
        text=True,
        env=env,
    )


def dir_hash(path: Path) -> str:
    digest = hashlib.sha256()
    for file_path in sorted(p for p in path.rglob("*") if p.is_file()):
        digest.update(str(file_path.relative_to(path)).encode("utf-8"))
        digest.update(file_path.read_bytes())
    return digest.hexdigest()


def test_movie_new_creates_all_files(tmp_path: Path):
    result = run_cli(
        ["new", "my_movie", "--type", "movie", "--title", "My Movie", "--minutes", "90"],
        cwd=tmp_path,
    )
    assert result.returncode == 0, result.stdout + result.stderr

    pack_path = tmp_path / "my_movie"
    assert pack_path.is_dir()

    for name in MOVIE_REQUIRED_FILES:
        assert (pack_path / name).is_file(), f"Missing file: {name}"

    pack_toml = (pack_path / "pack.toml").read_text(encoding="utf-8")
    assert 'type = "movie"' in pack_toml
    assert "minutes = 90" in pack_toml


def test_movie_validate_fails_on_todo(tmp_path: Path):
    result = run_cli(["new", "todo_movie", "--type", "movie", "--minutes", "50"], cwd=tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr

    pack_path = tmp_path / "todo_movie"
    target = pack_path / "MOVIE_ONE_PAGER.md"
    target.write_text(target.read_text(encoding="utf-8") + "\n[[TODO]]\n", encoding="utf-8")

    validate = run_cli(["validate", str(pack_path)])
    assert validate.returncode == 1, validate.stdout + validate.stderr
    assert "validation-placeholder-token" in validate.stdout

    report = (pack_path / "VALIDATION_REPORT.md").read_text(encoding="utf-8")
    assert "FAIL" in report
    assert "validation-placeholder-token" in report


def test_movie_validate_scene_count_budget(tmp_path: Path):
    src = REPO_ROOT / "examples" / "packs" / "movie_lighthouse_keeper"
    pack_path = tmp_path / "movie_lighthouse_keeper"
    shutil.copytree(src, pack_path)

    (pack_path / "pack.toml").write_text(
        'type = "movie"\nminutes = 90\ntitle = "Lighthouse Keeper"\n',
        encoding="utf-8",
    )

    validate = run_cli(["validate", str(pack_path)])
    assert validate.returncode == 1, validate.stdout + validate.stderr

    report = (pack_path / "VALIDATION_REPORT.md").read_text(encoding="utf-8")
    assert "validation-scene-count-budget" in report


def test_movie_score_outputs_feedback(tmp_path: Path):
    src = REPO_ROOT / "examples" / "packs" / "movie_lighthouse_keeper"
    pack_path = tmp_path / "movie_lighthouse_keeper"
    shutil.copytree(src, pack_path)

    one_pager = pack_path / "MOVIE_ONE_PAGER.md"
    content = one_pager.read_text(encoding="utf-8")
    content = content.replace(
        "When the coast goes dark, one keeper races the storm to relight the sea.",
        (
            "When the coast goes dark, one exhausted keeper races through collapsing towers, "
            "flooded stairs, and failing radios to relight the sea before a passenger ferry "
            "hits a hidden reef at night."
        ),
    )
    one_pager.write_text(content, encoding="utf-8")

    beat_sheet = pack_path / "BEAT_SHEET.md"
    beat_sheet.write_text(
        beat_sheet.read_text(encoding="utf-8").replace("Set Piece:", "Moment:"),
        encoding="utf-8",
    )

    score = run_cli(["score", str(pack_path), "--json"])
    assert score.returncode in (0, 1), score.stdout + score.stderr
    payload = json.loads(score.stdout)
    rules = {item["rule_id"] for item in payload["feedback"]}
    assert "clarity-hook-too-long" in rules
    assert "watchability-no-setpieces" in rules


def test_pitch_validate_and_score_smoke():
    pitch_pack = REPO_ROOT / "examples" / "packs" / "lighthouse_keeper"

    validate = run_cli(["validate", str(pitch_pack)])
    assert validate.returncode != 2, validate.stdout + validate.stderr

    score = run_cli(["score", str(pitch_pack), "--quiet"])
    assert score.returncode in (0, 1), score.stdout + score.stderr
    assert score.stdout.strip().isdigit()


def test_pack_detection_prefers_pack_toml(tmp_path: Path):
    pack = tmp_path / "pack_a"
    pack.mkdir()
    (pack / "pack.toml").write_text('type = "movie"\nminutes = 50\n', encoding="utf-8")
    registry = get_registry()
    detected = registry.detect_for_path(pack)
    assert detected.plugin.plugin_id == "movie_storyboard_pack"
    assert detected.via == "config"


def test_pack_detection_unknown_type_in_toml(tmp_path: Path):
    pack = tmp_path / "pack_b"
    pack.mkdir()
    (pack / "pack.toml").write_text('type = "mystery"\n', encoding="utf-8")
    registry = get_registry()
    with pytest.raises(PackDetectionError):
        registry.detect_for_path(pack)


def test_pack_detection_ambiguous_signature(tmp_path: Path):
    pack = tmp_path / "pack_c"
    pack.mkdir()
    for name in [
        "MOVIE_ONE_PAGER.md",
        "BEAT_SHEET.md",
        "SCENE_LIST.md",
        "PITCH_ONE_PAGER.md",
        "SLICE_SPEC.md",
        "ACT1_LEVEL_GRAPH.md",
        "BUILD_TICKETS.md",
        "PLAYTEST_SCRIPT.md",
    ]:
        (pack / name).write_text("# sample\n", encoding="utf-8")

    registry = get_registry()
    with pytest.raises(PackDetectionError) as exc:
        registry.detect_for_path(pack)

    assert "movie_storyboard_pack" in exc.value.detected_signatures
    assert "pitch_pack" in exc.value.detected_signatures


def test_commands_on_temp_copy_do_not_touch_examples(tmp_path: Path):
    source = REPO_ROOT / "examples" / "packs" / "movie_lighthouse_keeper"
    before = dir_hash(source)

    temp_pack = tmp_path / "movie_lighthouse_keeper"
    shutil.copytree(source, temp_pack)

    assert run_cli(["validate", str(temp_pack)]).returncode == 0
    assert run_cli(["score", str(temp_pack), "--quiet"]).returncode in (0, 1)
    assert run_cli(["export", str(temp_pack)]).returncode == 0
    assert run_cli(["deck", str(temp_pack)]).returncode != 0

    after = dir_hash(source)
    assert before == after
