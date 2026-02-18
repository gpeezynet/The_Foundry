"""
Pack discovery and safe file handling service.

Provides functions to list packs, resolve file paths safely,
and read/write pack files with path traversal protection.
"""

from pathlib import Path
from typing import Optional
import re
import os

# Required files that can be edited via the studio
REQUIRED_FILES = [
    "PITCH_ONE_PAGER.md",
    "SLICE_SPEC.md",
    "ACT1_LEVEL_GRAPH.md",
    "PLAYTEST_SCRIPT.md",
    "BUILD_TICKETS.md",
]

# Optional files that can also be edited
OPTIONAL_FILES = [
    "PRESENTATION_BRIEF.md",
    "ASSET_MANIFEST.yml",
    "DIALOGUE.yml",
]

# All allowed filenames
ALLOWED_FILES = set(REQUIRED_FILES + OPTIONAL_FILES)


class PathTraversalError(Exception):
    """Raised when a path traversal attempt is detected."""
    pass


class InvalidFilenameError(Exception):
    """Raised when an invalid filename is requested."""
    pass


class PackNotFoundError(Exception):
    """Raised when a pack directory does not exist."""
    pass


def get_pitches_dir() -> Path:
    """Get the absolute path to the pitches directory."""
    override = os.environ.get("SLICEFOUNDRY_PITCHES_DIR")
    if override:
        return Path(override).resolve()

    # Navigate from this file's location to docs/pitches
    studio_dir = Path(__file__).resolve().parent.parent
    repo_root = studio_dir.parent
    return repo_root / "docs" / "pitches"


def is_safe_codename(codename: str) -> bool:
    """
    Check if a codename is safe (no path traversal attempts).

    Args:
        codename: The pack codename to validate

    Returns:
        True if safe, False otherwise
    """
    if not codename:
        return False

    # Block path separators
    if "/" in codename or "\\" in codename:
        return False

    # Block parent directory traversal
    if ".." in codename:
        return False

    # Block URL-encoded variants
    if "%" in codename:
        return False

    # Block null bytes
    if "\x00" in codename:
        return False

    # Must match a safe pattern (alphanumeric, underscore, hyphen)
    if not re.match(r"^[a-zA-Z0-9_-]+$", codename):
        return False

    # Block template directory from editing
    if codename == "_TEMPLATE":
        return False

    return True


def is_safe_filename(filename: str) -> bool:
    """
    Check if a filename is in the allowed list.

    Args:
        filename: The filename to validate

    Returns:
        True if the filename is allowed, False otherwise
    """
    return filename in ALLOWED_FILES


def safe_resolve_pack(codename: str) -> Path:
    """
    Safely resolve a pack directory path.

    Args:
        codename: The pack codename

    Returns:
        Absolute path to the pack directory

    Raises:
        PathTraversalError: If traversal attempt detected
        PackNotFoundError: If the pack does not exist
    """
    if not is_safe_codename(codename):
        raise PathTraversalError(f"Invalid codename: {codename}")

    pitches_dir = get_pitches_dir()
    pack_path = (pitches_dir / codename).resolve()

    # Verify the resolved path is under pitches_dir
    try:
        pack_path.relative_to(pitches_dir)
    except ValueError:
        raise PathTraversalError(f"Path traversal detected for codename: {codename}")

    if not pack_path.is_dir():
        raise PackNotFoundError(f"Pack not found: {codename}")

    return pack_path


def safe_resolve_file(codename: str, filename: str) -> Path:
    """
    Safely resolve a file path within a pack.

    Args:
        codename: The pack codename
        filename: The filename (must be in ALLOWED_FILES)

    Returns:
        Absolute path to the file

    Raises:
        PathTraversalError: If traversal attempt detected
        InvalidFilenameError: If filename not in allowed list
        PackNotFoundError: If the pack does not exist
    """
    if not is_safe_filename(filename):
        raise InvalidFilenameError(f"Invalid filename: {filename}")

    pack_path = safe_resolve_pack(codename)
    file_path = (pack_path / filename).resolve()

    # Double-check the resolved path is under pack_path
    try:
        file_path.relative_to(pack_path)
    except ValueError:
        raise PathTraversalError(f"Path traversal detected for file: {filename}")

    return file_path


def list_packs() -> list[dict]:
    """
    List all pitch packs in the pitches directory.

    Returns:
        List of dicts with 'codename' and 'path' keys
    """
    pitches_dir = get_pitches_dir()
    packs = []

    if not pitches_dir.is_dir():
        return packs

    for item in sorted(pitches_dir.iterdir()):
        if item.is_dir() and not item.name.startswith("_"):
            packs.append({
                "codename": item.name,
                "path": str(item),
            })

    return packs


def list_pack_files(codename: str) -> dict:
    """
    List files in a pack, grouped by required/optional.

    Args:
        codename: The pack codename

    Returns:
        Dict with 'required' and 'optional' lists, each containing
        dicts with 'name' and 'exists' keys
    """
    pack_path = safe_resolve_pack(codename)

    required = []
    for name in REQUIRED_FILES:
        file_path = pack_path / name
        required.append({
            "name": name,
            "exists": file_path.is_file(),
        })

    optional = []
    for name in OPTIONAL_FILES:
        file_path = pack_path / name
        optional.append({
            "name": name,
            "exists": file_path.is_file(),
        })

    return {
        "required": required,
        "optional": optional,
    }


def read_file(codename: str, filename: str) -> Optional[str]:
    """
    Read a file from a pack.

    Args:
        codename: The pack codename
        filename: The filename to read

    Returns:
        File content as string, or None if file doesn't exist
    """
    file_path = safe_resolve_file(codename, filename)

    if not file_path.is_file():
        return None

    return file_path.read_text(encoding="utf-8")


def write_file(codename: str, filename: str, content: str) -> None:
    """
    Write content to a file in a pack.

    Args:
        codename: The pack codename
        filename: The filename to write
        content: The content to write
    """
    file_path = safe_resolve_file(codename, filename)
    file_path.write_text(content, encoding="utf-8")


class PackExistsError(Exception):
    """Raised when trying to create a pack that already exists."""
    pass


class InvalidCodenameError(Exception):
    """Raised when a codename doesn't meet creation requirements."""
    pass


def is_valid_new_codename(codename: str) -> bool:
    """
    Check if a codename is valid for creating a new pack.

    Stricter than is_safe_codename - only allows lowercase letters,
    numbers, and underscores.

    Args:
        codename: The pack codename to validate

    Returns:
        True if valid for creation, False otherwise
    """
    if not codename:
        return False

    # Must be lowercase letters, numbers, and underscores only
    if not re.match(r"^[a-z0-9_]+$", codename):
        return False

    # Must start with a letter
    if not codename[0].isalpha():
        return False

    # Reasonable length limits
    if len(codename) < 2 or len(codename) > 50:
        return False

    return True


def get_template_dir() -> Path:
    """Get the path to the template directory."""
    return get_pitches_dir() / "_TEMPLATE"


def create_pack(codename: str, title: Optional[str] = None) -> Path:
    """
    Create a new pack by copying from the template.

    Args:
        codename: The codename for the new pack (lowercase, numbers, underscores)
        title: Optional title to replace PROJECT_TITLE placeholder

    Returns:
        Path to the created pack directory

    Raises:
        InvalidCodenameError: If codename doesn't meet requirements
        PackExistsError: If a pack with this codename already exists
    """
    if not is_valid_new_codename(codename):
        raise InvalidCodenameError(
            f"Invalid codename: {codename}. "
            "Must be lowercase letters, numbers, and underscores only, "
            "start with a letter, and be 2-50 characters."
        )

    pitches_dir = get_pitches_dir()
    template_dir = get_template_dir()
    new_pack_dir = pitches_dir / codename

    # Check if pack already exists
    if new_pack_dir.exists():
        raise PackExistsError(f"Pack already exists: {codename}")

    # Check template exists
    if not template_dir.is_dir():
        raise FileNotFoundError(f"Template directory not found: {template_dir}")

    # Create the new pack directory
    new_pack_dir.mkdir(parents=True, exist_ok=False)

    # Copy all files from template
    for template_file in template_dir.iterdir():
        if template_file.is_file():
            content = template_file.read_text(encoding="utf-8")

            # Replace PROJECT_TITLE with title if provided
            if title and template_file.name == "PITCH_ONE_PAGER.md":
                content = content.replace("PROJECT_TITLE", title)

            dest_file = new_pack_dir / template_file.name
            dest_file.write_text(content, encoding="utf-8")

    return new_pack_dir
