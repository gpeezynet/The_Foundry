"""
Pydantic models for SliceFoundry pack schema, scoring, and configuration.
"""

from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field


# =============================================================================
# Enums
# =============================================================================


class Severity(str, Enum):
    """Severity levels for feedback items."""

    ERROR = "error"
    WARNING = "warning"
    SUGGESTION = "suggestion"


class ScoreCategory(str, Enum):
    """Scoring categories for pitch packs."""

    CLARITY = "clarity"
    COMPLETENESS = "completeness"
    CONSISTENCY = "consistency"
    BUILDABILITY = "buildability"
    PLAYTESTABILITY = "playtestability"


class LLMProvider(str, Enum):
    """Supported LLM providers."""

    ANTHROPIC = "anthropic"
    OPENAI = "openai"


# =============================================================================
# Pack File Constants
# =============================================================================

REQUIRED_FILES = [
    "PITCH_ONE_PAGER.md",
    "SLICE_SPEC.md",
    "ACT1_LEVEL_GRAPH.md",
    "BUILD_TICKETS.md",
    "PLAYTEST_SCRIPT.md",
]

OPTIONAL_FILES = [
    "PRESENTATION_BRIEF.md",
    "ASSET_MANIFEST.yml",
    "DIALOGUE.yml",
]

FORBIDDEN_KEYWORDS = [
    "open world",
    "economy",
    "currency",
    "crafting",
    "skill tree",
    "multiplayer",
]


# =============================================================================
# Scoring Models
# =============================================================================


class LineFeedback(BaseModel):
    """Line-level feedback for a specific issue in a pack file."""

    file: str = Field(description="Filename where the issue was found")
    line: int = Field(description="Line number (1-indexed)")
    severity: Severity = Field(description="Severity of the issue")
    rule_id: str = Field(description="Unique identifier for the rule that triggered this")
    message: str = Field(description="Human-readable description of the issue")
    fix_hint: Optional[str] = Field(default=None, description="Suggested fix")
    related_file: Optional[str] = Field(
        default=None, description="Related file for cross-file issues"
    )
    related_line: Optional[int] = Field(
        default=None, description="Related line for cross-file issues"
    )

    def format_location(self) -> str:
        """Format the location as file:line."""
        loc = f"{self.file}:{self.line}"
        if self.related_file:
            loc += f" <-> {self.related_file}"
            if self.related_line:
                loc += f":{self.related_line}"
        return loc


class CategoryScore(BaseModel):
    """Score for a single category."""

    category: ScoreCategory = Field(description="The scoring category")
    score: int = Field(ge=0, description="Points earned")
    max_score: int = Field(ge=0, description="Maximum possible points")
    weight: float = Field(ge=0, le=1, description="Weight as a fraction of total")
    feedback: list[LineFeedback] = Field(
        default_factory=list, description="Feedback items for this category"
    )

    @property
    def percentage(self) -> float:
        """Get score as a percentage."""
        if self.max_score == 0:
            return 0.0
        return (self.score / self.max_score) * 100


class ScoringReport(BaseModel):
    """Complete scoring report for a pitch pack."""

    pack_path: str = Field(description="Path to the scored pack")
    pack_name: str = Field(description="Name of the pack (directory name)")
    timestamp: datetime = Field(default_factory=datetime.now)
    total_score: int = Field(ge=0, le=100, description="Total score out of 100")
    max_score: int = Field(default=100, description="Maximum possible score")
    threshold: int = Field(default=70, description="Passing threshold")
    passed: bool = Field(description="Whether the pack passed the threshold")
    breakdown: dict[ScoreCategory, CategoryScore] = Field(
        description="Score breakdown by category"
    )
    feedback: list[LineFeedback] = Field(
        default_factory=list, description="All feedback items"
    )
    summary: Optional[str] = Field(
        default=None, description="LLM-generated narrative summary"
    )
    git_commit: Optional[str] = Field(
        default=None, description="Git commit hash if available"
    )
    pack_type: Optional[str] = Field(
        default=None, description="Resolved pack plugin identifier"
    )

    @property
    def error_count(self) -> int:
        """Count of error-level feedback items."""
        return sum(1 for f in self.feedback if f.severity == Severity.ERROR)

    @property
    def warning_count(self) -> int:
        """Count of warning-level feedback items."""
        return sum(1 for f in self.feedback if f.severity == Severity.WARNING)

    @property
    def suggestion_count(self) -> int:
        """Count of suggestion-level feedback items."""
        return sum(1 for f in self.feedback if f.severity == Severity.SUGGESTION)


# =============================================================================
# Configuration Models
# =============================================================================


class LLMConfig(BaseModel):
    """LLM provider configuration."""

    provider: LLMProvider = Field(default=LLMProvider.ANTHROPIC)
    model: str = Field(default="claude-sonnet-4-20250514")
    max_tokens: int = Field(default=4096)
    temperature: float = Field(default=0.7, ge=0, le=2)


class ScoringWeights(BaseModel):
    """Custom weights for scoring categories."""

    clarity: int = Field(default=25, ge=0, le=100)
    completeness: int = Field(default=20, ge=0, le=100)
    consistency: int = Field(default=20, ge=0, le=100)
    buildability: int = Field(default=20, ge=0, le=100)
    playtestability: int = Field(default=15, ge=0, le=100)

    def validate_total(self) -> bool:
        """Check if weights sum to 100."""
        return (
            self.clarity
            + self.completeness
            + self.consistency
            + self.buildability
            + self.playtestability
        ) == 100

    def as_dict(self) -> dict[ScoreCategory, int]:
        """Convert to dictionary keyed by ScoreCategory."""
        return {
            ScoreCategory.CLARITY: self.clarity,
            ScoreCategory.COMPLETENESS: self.completeness,
            ScoreCategory.CONSISTENCY: self.consistency,
            ScoreCategory.BUILDABILITY: self.buildability,
            ScoreCategory.PLAYTESTABILITY: self.playtestability,
        }


class DeckExportConfig(BaseModel):
    """Configuration for deck export."""

    theme: str = Field(default="minimal")
    include_appendix: bool = Field(default=True)


class SliceFoundryConfig(BaseModel):
    """Main configuration for SliceFoundry."""

    llm: LLMConfig = Field(default_factory=LLMConfig)
    scoring: ScoringWeights = Field(default_factory=ScoringWeights)
    export: DeckExportConfig = Field(default_factory=DeckExportConfig)


# =============================================================================
# History Models
# =============================================================================


class HistoryEntry(BaseModel):
    """A single entry in the scoring history."""

    id: Optional[int] = Field(default=None, description="Database ID")
    pack_path: str = Field(description="Absolute path to the pack")
    pack_name: str = Field(description="Pack name (directory name)")
    timestamp: datetime = Field(default_factory=datetime.now)
    score: int = Field(ge=0, le=100)
    breakdown: dict[str, int] = Field(description="Category scores")
    git_commit: Optional[str] = Field(default=None)
    passed: bool = Field(description="Whether it passed the threshold")


# =============================================================================
# Pack Models
# =============================================================================


class PackFile(BaseModel):
    """Represents a file within a pitch pack."""

    name: str = Field(description="Filename")
    path: Path = Field(description="Full path to the file")
    content: str = Field(default="", description="File content")
    exists: bool = Field(default=True, description="Whether the file exists")
    is_required: bool = Field(description="Whether this is a required file")

    class Config:
        arbitrary_types_allowed = True


class PitchPack(BaseModel):
    """Represents a complete pitch pack."""

    name: str = Field(description="Pack codename")
    path: Path = Field(description="Path to the pack directory")
    files: dict[str, PackFile] = Field(
        default_factory=dict, description="Pack files keyed by filename"
    )

    class Config:
        arbitrary_types_allowed = True

    @classmethod
    def load(cls, pack_path: Path) -> "PitchPack":
        """Load a pitch pack from a directory."""
        pack_path = Path(pack_path).resolve()
        if not pack_path.is_dir():
            raise ValueError(f"Not a directory: {pack_path}")

        files = {}

        # Load required files
        for filename in REQUIRED_FILES:
            file_path = pack_path / filename
            files[filename] = PackFile(
                name=filename,
                path=file_path,
                content=file_path.read_text(encoding="utf-8") if file_path.exists() else "",
                exists=file_path.exists(),
                is_required=True,
            )

        # Load optional files
        for filename in OPTIONAL_FILES:
            file_path = pack_path / filename
            if file_path.exists():
                files[filename] = PackFile(
                    name=filename,
                    path=file_path,
                    content=file_path.read_text(encoding="utf-8"),
                    exists=True,
                    is_required=False,
                )

        return cls(
            name=pack_path.name,
            path=pack_path,
            files=files,
        )

    def get_file_content(self, filename: str) -> str:
        """Get content of a specific file."""
        if filename in self.files:
            return self.files[filename].content
        return ""

    def missing_required_files(self) -> list[str]:
        """Get list of missing required files."""
        return [
            name
            for name, f in self.files.items()
            if f.is_required and not f.exists
        ]

    def all_content(self) -> str:
        """Get concatenated content of all files."""
        return "\n\n".join(
            f"# {name}\n{f.content}"
            for name, f in self.files.items()
            if f.exists
        )
