"""
Pack plugin contracts and shared exceptions.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional


class PackError(Exception):
    """Base error for pack plugin operations."""


class PackDetectionError(PackError):
    """Raised when a pack type cannot be determined safely."""

    def __init__(self, message: str, detected_signatures: Optional[list[str]] = None):
        super().__init__(message)
        self.detected_signatures = detected_signatures or []


CreateFn = Callable[[str, Optional[str], int], int]
ValidateFn = Callable[[Path], int]
ScoreFn = Callable[[Path, int, bool, bool, bool, bool], int]
ExportFn = Callable[[Path], int]
DeckFn = Callable[[Path, Optional[str], Optional[str]], int]


@dataclass(frozen=True)
class PackPlugin:
    """A first-class pack type plugin."""

    plugin_id: str
    aliases: tuple[str, ...]
    signature_files: tuple[str, ...]
    create: CreateFn
    validate: ValidateFn
    score: ScoreFn
    export: ExportFn
    deck: DeckFn
