"""
Pack plugin registry and type detection.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .base import PackDetectionError, PackPlugin


CONFIG_FILES = ("pack.toml", "foundry_pack.toml")


def _load_toml(path: Path) -> dict:
    """Load TOML with py3.8+ compatibility."""
    import sys

    toml_text = path.read_text(encoding="utf-8-sig")

    if sys.version_info >= (3, 11):
        import tomllib

        return tomllib.loads(toml_text)

    import tomli

    return tomli.loads(toml_text)


@dataclass
class DetectionResult:
    """Resolved plugin and detection metadata."""

    plugin: PackPlugin
    via: str
    config_file: Optional[str] = None


class PackRegistry:
    """Registry for all supported pack types."""

    def __init__(self) -> None:
        self._plugins: list[PackPlugin] = []
        self._by_alias: dict[str, PackPlugin] = {}

    def register(self, plugin: PackPlugin) -> None:
        self._plugins.append(plugin)
        for alias in plugin.aliases:
            self._by_alias[alias.lower()] = plugin

    def get_by_type(self, pack_type: str) -> PackPlugin:
        plugin = self._by_alias.get(pack_type.lower())
        if not plugin:
            known = sorted(self._by_alias.keys())
            raise PackDetectionError(
                f"Unknown pack type '{pack_type}'. Known types: {', '.join(known)}"
            )
        return plugin

    def detect_for_path(self, pack_path: Path) -> DetectionResult:
        pack_path = Path(pack_path).resolve()
        if not pack_path.is_dir():
            raise PackDetectionError(f"Not a directory: {pack_path}")

        config_type, config_file = self._detect_from_config(pack_path)
        if config_type:
            return DetectionResult(
                plugin=self.get_by_type(config_type),
                via="config",
                config_file=config_file,
            )

        matches = []
        for plugin in self._plugins:
            if all((pack_path / name).exists() for name in plugin.signature_files):
                matches.append(plugin)

        signatures = [p.plugin_id for p in matches]
        if len(matches) == 1:
            return DetectionResult(plugin=matches[0], via="signature")

        if len(matches) > 1:
            raise PackDetectionError(
                "Ambiguous pack type detection. Multiple signatures matched.",
                detected_signatures=signatures,
            )

        raise PackDetectionError(
            "Unknown pack type. No known signatures matched.",
            detected_signatures=signatures,
        )

    def _detect_from_config(self, pack_path: Path) -> tuple[Optional[str], Optional[str]]:
        for filename in CONFIG_FILES:
            config_path = pack_path / filename
            if not config_path.exists():
                continue

            try:
                data = _load_toml(config_path)
            except Exception as exc:
                raise PackDetectionError(
                    f"Failed to parse {filename}: {exc}"
                ) from exc

            pack_type = data.get("type")
            if pack_type is None and isinstance(data.get("pack"), dict):
                pack_type = data["pack"].get("type")

            if pack_type is None:
                continue

            if not isinstance(pack_type, str):
                raise PackDetectionError(
                    f"Invalid 'type' in {filename}; expected string."
                )

            normalized = pack_type.strip().lower()
            if normalized not in self._by_alias:
                known = sorted(self._by_alias.keys())
                raise PackDetectionError(
                    f"Unknown pack type '{normalized}' in {filename}. "
                    f"Known types: {', '.join(known)}"
                )

            return normalized, filename

        return None, None


_REGISTRY: Optional[PackRegistry] = None


def get_registry() -> PackRegistry:
    """Return the singleton registry with built-in plugins registered."""
    global _REGISTRY
    if _REGISTRY is None:
        from .pitch import PITCH_PLUGIN

        registry = PackRegistry()
        registry.register(PITCH_PLUGIN)
        try:
            from .movie.plugin import MOVIE_PLUGIN
            registry.register(MOVIE_PLUGIN)
        except ImportError:
            # Allows incremental rollouts where only pitch is available.
            pass
        _REGISTRY = registry
    return _REGISTRY
