# SliceFoundry

A pitch-pack factory for game vertical slice prototypes. Generate, validate, score, and export game pitch documentation with quality gates.

**Version 2.0** adds LLM-powered drafting, granular line-level feedback, PPTX exports, and CI/CD integration.

## Installation

```bash
# Install from source (core features)
pip install -e .

# Install with LLM support (draft/review commands)
pip install -e ".[llm]"

# Install with PPTX deck export
pip install -e ".[deck]"

# Install with watch mode
pip install -e ".[watch]"

# Install everything
pip install -e ".[all]"

# Or install directly from GitHub
pip install "git+https://github.com/gpeezynet/SliceFoundry_Studio.git[all]"
```

After installation, the `slicefoundry` command is available:

```bash
slicefoundry --help
```

## Quickstart

```bash
# 1. Create a new pitch pack from template
slicefoundry new my_game --title "My Game"

# 2. Fill in the generated files in docs/pitches/my_game/

# 3. Validate your pack
slicefoundry validate docs/pitches/my_game

# 4. Score your pack with detailed feedback
slicefoundry score docs/pitches/my_game

# 5. Export for NotebookLM presentations
slicefoundry export docs/pitches/my_game

# 6. Start the web UI for visual management
slicefoundry serve
```

## Movie Pack (v0.1)

Movie packs are first-class pack plugins (`movie_storyboard_pack`, alias `movie`).

```bash
# Create a movie pack in the current directory
slicefoundry new my_movie --type movie --title "My Movie" --minutes 90

# Validate (writes VALIDATION_REPORT.md)
slicefoundry validate ./my_movie

# Score (0-100, default pass threshold 70)
slicefoundry score ./my_movie --threshold 70

# Export as ZIP
slicefoundry export ./my_movie
```

Movie deck export is intentionally unsupported in v0.1:

```bash
slicefoundry deck ./my_movie
```

Runtime budget model:
- `scenes_target = clamp(round(minutes / 2.0), 25, 60)`
- `min_scenes = floor(scenes_target * 0.8)`
- `max_scenes = ceil(scenes_target * 1.2)`

## New in v2.0

### LLM-Powered Pack Drafting

Generate a complete first-draft pitch pack from a simple idea file:

```bash
# Create an idea file
echo "A lighthouse keeper races against a storm to repair signal beacons before a ship crashes" > idea.md

# Generate a complete pack (requires ANTHROPIC_API_KEY or OPENAI_API_KEY)
slicefoundry draft idea.md --output ./my_pack/

# Preview prompts without API calls
slicefoundry draft idea.md --dry-run

# Use a specific model
slicefoundry draft idea.md --model claude-sonnet-4-20250514
```

### AI-Powered Review

Get intelligent feedback beyond rule-based scoring:

```bash
# Get comprehensive review
slicefoundry review docs/pitches/my_game

# Save review to file
slicefoundry review docs/pitches/my_game --output feedback.md
```

### Granular Scoring with Line-Level Feedback

The new scorer provides specific, actionable feedback:

```bash
slicefoundry score docs/pitches/my_game
```

Output:
```
╭─────────────────── SliceFoundry Score: my_game ────────────────────╮
│ Total Score: 78/100  PASS                                          │
╰────────────────────────────────────────────────────────────────────╯
 Category              Score                  Issues
 Clarity               22/25  ████████░░           2
 Completeness          18/20  ████████░░           1
 Consistency           14/20  ██████░░░░           2
 Buildability          16/20  ████████░░           1
 Playtestability        8/15  ████░░░░░            3

Feedback (9 items)

 ⚠ PITCH_ONE_PAGER.md:42 [clarity-hook-too-long]
   Hook is 35 words (max 30)
   → Condense to a single punchy sentence under 30 words

 ✗ SLICE_SPEC.md:18 [consistency-forbidden-mechanic]
   Forbidden mechanic 'crafting' found
   → Remove or move to 'Out of Scope' section
```

### Score History Tracking

Track improvement over time:

```bash
# View all packs and their latest scores
slicefoundry history

# View history for a specific pack
slicefoundry history docs/pitches/my_game

# Show trend chart
slicefoundry history docs/pitches/my_game --trend
```

### PPTX Pitch Deck Export

Generate investor-ready slide decks:

```bash
# Generate with default theme
slicefoundry deck docs/pitches/my_game

# Choose a theme
slicefoundry deck docs/pitches/my_game --theme bold

# Custom output path
slicefoundry deck docs/pitches/my_game --output pitch.pptx
```

Available themes: `minimal`, `bold`, `corporate`

### Watch Mode

Auto-validate on file changes:

```bash
# Watch and validate
slicefoundry watch docs/pitches/my_game

# Watch and re-score (slower, more detailed)
slicefoundry watch docs/pitches/my_game --score
```

### GitHub Actions CI/CD

Add to your repository for automatic validation on PRs:

```yaml
# .github/workflows/validate-pitch-pack.yml
name: Validate Pitch Pack
on:
  pull_request:
    paths:
      - 'docs/pitches/**'

jobs:
  validate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: '3.11'
      - run: pip install -e .
      - run: slicefoundry score docs/pitches/my_game --threshold 70
```

## What is a Pitch Pack?

A pitch pack is a complete set of documentation for a 10-15 minute vertical slice prototype:

| File | Purpose |
|------|---------|
| `PITCH_ONE_PAGER.md` | High-level concept (hook, fantasy, core loop) |
| `SLICE_SPEC.md` | Vertical slice contract (goals, systems, scope) |
| `ACT1_LEVEL_GRAPH.md` | Level design with locations and topology |
| `BUILD_TICKETS.md` | 5-phase implementation plan with DoD |
| `PLAYTEST_SCRIPT.md` | Step-by-step 10-15 min playtest procedure |
| `PRESENTATION_BRIEF.md` | Talk tracks for stakeholder presentations (optional) |
| `ASSET_MANIFEST.yml` | Visual asset specifications (optional) |
| `DIALOGUE.yml` | Character voice and dialogue specs (optional) |

## CLI Commands

| Command | Description |
|---------|-------------|
| `slicefoundry serve` | Start the web UI at http://127.0.0.1:8000 |
| `slicefoundry validate <pack>` | Validate a pitch pack structure |
| `slicefoundry score <pack>` | Score a pack with line-level feedback |
| `slicefoundry render <pack>` | Render to HTML/PDF |
| `slicefoundry export <pack>` | Export for NotebookLM |
| `slicefoundry deck <pack>` | Export as PPTX pitch deck |
| `slicefoundry new <codename>` | Create a new pack from template |
| `slicefoundry prompt <idea>` | Generate prompts from an idea file |
| `slicefoundry draft <idea>` | Generate pack from idea using LLM |
| `slicefoundry review <pack>` | Get LLM feedback on a pack |
| `slicefoundry history [pack]` | View scoring history |
| `slicefoundry watch <pack>` | Watch mode with auto-validation |
| `slicefoundry test` | Run regression tests |

### Score Command Options

```bash
slicefoundry score <pack> [options]

Options:
  --threshold, -t INT   Pass threshold (default: 70)
  --json, -j            Output as JSON
  --quiet, -q           Only output the score number
  --brief, -b           Hide detailed feedback
  --no-history          Don't record to history database
```

### Draft Command Options

```bash
slicefoundry draft <idea> [options]

Options:
  --output, -o PATH     Output directory
  --model MODEL         LLM model (default: claude-sonnet-4-20250514)
  --dry-run             Preview prompts without API calls
  --no-confirm          Skip cost confirmation prompt
  --force, -f           Overwrite existing output
```

## Scoring System

### Categories (Configurable Weights)

| Category | Default Weight | What It Measures |
|----------|----------------|------------------|
| Clarity | 25% | Hook clarity, goal definition, boundaries |
| Completeness | 20% | All required sections present with substance |
| Consistency | 20% | No contradictions across files |
| Buildability | 20% | Tickets actionable, estimates present |
| Playtestability | 15% | Script runnable, success metrics defined |

### Feedback Severity Levels

- **Error** (✗): Must fix before implementation
- **Warning** (⚠): Should fix for quality
- **Suggestion** (○): Nice to have improvements

### Forbidden Mechanics

These are **strictly forbidden** in any pitch pack:
- Open world
- Economy / currency
- Crafting / crafting tree
- Skill tree / skill points
- Multiplayer / co-op

## Configuration

Create `slicefoundry.toml` in your project root:

```toml
[llm]
provider = "anthropic"           # or "openai"
model = "claude-sonnet-4-20250514"
max_tokens = 4096

[scoring]
weights = { clarity = 25, completeness = 20, consistency = 20, buildability = 20, playtestability = 15 }

[export.deck]
theme = "minimal"
include_appendix = true
```

## Python API

```python
from slicefoundry import score_pack, PitchPack

# Load and score a pack
report = score_pack("./my-game-pack")
print(f"Score: {report.total_score}/100")
print(f"Passed: {report.passed}")

# View feedback
for feedback in report.feedback:
    print(f"{feedback.file}:{feedback.line} [{feedback.severity}]")
    print(f"  {feedback.message}")
    if feedback.fix_hint:
        print(f"  → {feedback.fix_hint}")

# Access breakdown
for category, cat_score in report.breakdown.items():
    print(f"{category.value}: {cat_score.score}/{cat_score.max_score}")
```

## Environment Variables

| Variable | Purpose |
|----------|---------|
| `ANTHROPIC_API_KEY` | API key for Claude (draft/review commands) |
| `OPENAI_API_KEY` | API key for GPT models (alternative) |

## Examples

### Idea Files

8 diverse game ideas in `examples/ideas/`:
- `lighthouse_keeper.txt` - Coastal storm survival
- `arctic_rescue.txt` - Frozen trek to beacon
- `subway_conductor.txt` - Night train horror
- `museum_heist.txt` - Stealth heist
- `volcano_researcher.txt` - Heat management survival
- `food_truck_dash.txt` - Urban delivery rush
- `night_librarian.txt` - Library void horror
- `coral_diver.txt` - Underwater photography

### Gold Packs

Complete example packs scoring 90+ in `examples/packs/`:
- `lighthouse_keeper/`
- `arctic_rescue/`

## Directory Structure

```
SliceFoundry/
├── slicefoundry/
│   ├── cli.py              # Main CLI
│   ├── types.py            # Pydantic models
│   ├── config.py           # Configuration
│   ├── console.py          # Rich output
│   ├── history.py          # Score tracking
│   ├── scoring/            # Scoring engine
│   ├── llm/                # LLM integration
│   └── export/             # Export formats
├── studio/                 # Web UI (FastAPI)
├── tools/                  # Standalone tools
├── docs/pitches/           # Pitch pack storage
├── examples/               # Example packs and ideas
└── .github/workflows/      # CI/CD
```

## Requirements

- Python 3.8+
- Optional: pandoc (for PDF export)
- Optional: ANTHROPIC_API_KEY or OPENAI_API_KEY (for LLM features)

## License

MIT
