#!/usr/bin/env python3
"""
SliceFoundry CLI - Unified command-line interface for pitch pack management.

Usage:
    slicefoundry serve              Start the web UI
    slicefoundry validate <pack>    Validate a pitch pack
    slicefoundry score <pack>       Score a pitch pack (0-100)
    slicefoundry render <pack>      Render pack to HTML/PDF
    slicefoundry export <pack>      Export for NotebookLM
    slicefoundry new <codename>     Create a new pack from template
    slicefoundry prompt <idea>      Generate prompts from an idea file
    slicefoundry draft <idea>       Generate a complete pack from an idea (LLM)
    slicefoundry review <pack>      Get LLM feedback on a pack
    slicefoundry history [pack]     View scoring history
    slicefoundry watch <pack>       Watch pack for changes
    slicefoundry test               Run regression tests
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path


def get_package_root() -> Path:
    """Get the root directory of the slicefoundry package."""
    return Path(__file__).parent.parent


def run_tool(tool_name: str, args: list[str]) -> int:
    """Run a tool script from the tools directory."""
    root = get_package_root()
    tool_path = root / "tools" / tool_name

    if not tool_path.exists():
        print(f"Error: Tool not found: {tool_path}", file=sys.stderr)
        return 1

    cmd = [sys.executable, str(tool_path)] + args
    result = subprocess.run(cmd, cwd=str(root))
    return result.returncode


def detect_pack_plugin(pack: str):
    """Resolve plugin for a pack path using config-first detection."""
    from .console import print_error
    from .packs import PackDetectionError, get_registry

    pack_path = Path(pack).resolve()
    registry = get_registry()

    try:
        detection = registry.detect_for_path(pack_path)
        return detection.plugin, pack_path
    except PackDetectionError as exc:
        detected_signatures = list(exc.detected_signatures)
        if not detected_signatures and pack_path.is_dir():
            for plugin in registry._plugins:  # Best-effort diagnostics for unknown types.
                if all((pack_path / name).exists() for name in plugin.signature_files):
                    detected_signatures.append(plugin.plugin_id)
        detected = ", ".join(sorted(set(detected_signatures))) if detected_signatures else "none"
        print_error(f"{exc} Detected signatures: {detected}")
        return None, pack_path


def cmd_serve(args: argparse.Namespace) -> int:
    """Start the SliceFoundry Studio web server."""
    root = get_package_root()

    host = args.host or "127.0.0.1"
    port = args.port or 8000

    print(f"Starting SliceFoundry Studio at http://{host}:{port}")
    print("Press Ctrl+C to stop\n")

    cmd = [
        sys.executable, "-m", "uvicorn",
        "studio.app:app",
        "--host", host,
        "--port", str(port),
    ]

    if args.reload:
        cmd.append("--reload")

    result = subprocess.run(cmd, cwd=str(root))
    return result.returncode


def cmd_validate(args: argparse.Namespace) -> int:
    """Validate a pitch pack."""
    plugin, pack_path = detect_pack_plugin(args.pack)
    if plugin is None:
        return 2
    return plugin.validate(pack_path)


def cmd_score(args: argparse.Namespace) -> int:
    """Score a pitch pack with rich output."""
    plugin, pack_path = detect_pack_plugin(args.pack)
    if plugin is None:
        return 2

    return plugin.score(
        pack_path=pack_path,
        threshold=args.threshold or 70,
        json_output=args.json,
        quiet=args.quiet,
        brief=args.brief,
        no_history=args.no_history,
    )


def cmd_render(args: argparse.Namespace) -> int:
    """Render a pack to HTML/PDF."""
    return run_tool("render_pack.py", [args.pack])


def cmd_export(args: argparse.Namespace) -> int:
    """Export a pack for NotebookLM."""
    plugin, pack_path = detect_pack_plugin(args.pack)
    if plugin is None:
        return 2
    return plugin.export(pack_path)


def cmd_export_deck(args: argparse.Namespace) -> int:
    """Export a pack as a PPTX deck."""
    plugin, pack_path = detect_pack_plugin(args.pack)
    if plugin is None:
        return 2

    return plugin.deck(pack_path, args.output, args.theme)


def cmd_new(args: argparse.Namespace) -> int:
    """Create a new pitch pack from template."""
    from .console import print_error
    from .packs import PackDetectionError, get_registry

    registry = get_registry()
    pack_type = args.type or "pitch"

    if pack_type.lower() not in ("movie", "movie_storyboard_pack") and args.minutes is not None:
        print_error("--minutes is only supported for --type movie")
        return 2

    try:
        plugin = registry.get_by_type(pack_type)
    except PackDetectionError as exc:
        print_error(str(exc))
        return 2

    minutes = args.minutes if args.minutes is not None else 90
    return plugin.create(args.codename, args.title, minutes)


def cmd_prompt(args: argparse.Namespace) -> int:
    """Generate prompts from an idea file."""
    tool_args = [args.idea]

    if args.platform:
        tool_args.extend(["--platform", args.platform])
    if args.camera:
        tool_args.extend(["--camera", args.camera])
    if args.vibe:
        tool_args.extend(["--vibe", args.vibe])
    if args.session_length:
        tool_args.extend(["--session-length", args.session_length])

    return run_tool("fill_prompt_bundle.py", tool_args)


def cmd_draft(args: argparse.Namespace) -> int:
    """Generate a complete pack from an idea using LLM."""
    from .console import print_error, print_success, print_info, print_warning

    try:
        from .llm import create_client, Drafter
    except ImportError as e:
        print_error(f"LLM features require additional packages. Install with: pip install slicefoundry[llm]")
        print_error(f"Details: {e}")
        return 1

    idea_path = Path(args.idea)
    if not idea_path.exists():
        print_error(f"Idea file not found: {idea_path}")
        return 1

    idea_content = idea_path.read_text(encoding="utf-8")

    output_dir = Path(args.output) if args.output else Path(f"./draft_{idea_path.stem}")

    if output_dir.exists() and not args.force:
        print_error(f"Output directory exists: {output_dir}")
        print_info("Use --force to overwrite")
        return 1

    print_info(f"Drafting pack from: {idea_path}")
    print_info(f"Output directory: {output_dir}")
    print_info(f"Model: {args.model}")

    if args.dry_run:
        print_warning("Dry run mode - will show prompts without calling API")

    try:
        client = create_client(model=args.model)
        drafter = Drafter(client)

        if args.dry_run:
            prompts = drafter.preview_prompts(idea_content)
            for name, prompt in prompts.items():
                print(f"\n{'='*60}")
                print(f"PROMPT FOR: {name}")
                print('='*60)
                print(prompt[:2000] + "..." if len(prompt) > 2000 else prompt)
            return 0

        # Estimate cost
        estimated_cost = drafter.estimate_cost(idea_content)
        print_info(f"Estimated cost: ${estimated_cost:.4f}")

        if not args.no_confirm:
            from .console import confirm
            if not confirm("Proceed with generation?", default=True):
                print_info("Cancelled")
                return 0

        # Generate the pack
        result = drafter.draft(idea_content, output_dir)

        print_success(f"Generated pack: {output_dir}")
        print_info(f"Files created: {len(result.files)}")
        print_info(f"Tokens used: {result.total_tokens}")
        print_info(f"Actual cost: ${result.actual_cost:.4f}")

        print("\nNext steps:")
        print(f"  1. Review and edit files in {output_dir}")
        print(f"  2. Run: slicefoundry validate {output_dir}")
        print(f"  3. Run: slicefoundry score {output_dir}")

        return 0

    except Exception as e:
        print_error(str(e))
        return 1


def cmd_review(args: argparse.Namespace) -> int:
    """Get LLM feedback on a pack."""
    from .console import print_error, print_info, console

    try:
        from .llm import create_client, Reviewer
    except ImportError:
        print_error("LLM features require additional packages. Install with: pip install slicefoundry[llm]")
        return 1

    pack_path = Path(args.pack).resolve()
    if not pack_path.is_dir():
        print_error(f"Not a directory: {pack_path}")
        return 1

    print_info(f"Reviewing pack: {pack_path}")
    print_info(f"Model: {args.model}")

    try:
        client = create_client(model=args.model)
        reviewer = Reviewer(client)

        review = reviewer.review(pack_path)

        if args.output:
            Path(args.output).write_text(review, encoding="utf-8")
            print_info(f"Review saved to: {args.output}")
        else:
            console.print("\n" + review)

        return 0

    except Exception as e:
        print_error(str(e))
        return 1


def cmd_history(args: argparse.Namespace) -> int:
    """View scoring history."""
    from .config import ensure_data_dir
    from .console import (
        print_history,
        print_score_trend,
        print_pack_list,
        print_info,
        print_success,
        print_warning,
        confirm,
    )
    from .history import get_history_db

    ensure_data_dir()
    db = get_history_db()

    # Handle --clear flag
    if args.clear:
        if args.pack:
            pack_path = Path(args.pack).resolve()
            if confirm(f"Clear all history for {pack_path.name}?", default=False):
                deleted = db.clear_history(str(pack_path))
                print_success(f"Cleared {deleted} history entries for {pack_path.name}")
            else:
                print_info("Cancelled")
        else:
            print_warning("This will delete ALL scoring history!")
            if confirm("Are you sure you want to clear all history?", default=False):
                deleted = db.clear_history()
                print_success(f"Cleared {deleted} history entries")
            else:
                print_info("Cancelled")
        return 0

    if args.pack:
        pack_path = Path(args.pack).resolve()
        entries = db.get_history(pack_path=str(pack_path), limit=args.limit or 20)

        if not entries:
            print_info(f"No history for: {pack_path}")
            return 0

        print_history(entries, pack_name=pack_path.name)

        if args.trend:
            trend = db.get_score_trend(str(pack_path), limit=10)
            print_score_trend(trend, pack_path.name)
    else:
        # Show all packs
        packs = db.get_all_packs()
        if not packs:
            print_info("No scoring history yet. Run 'slicefoundry score <pack>' to start tracking.")
            return 0

        print_pack_list(packs)

        # Show statistics
        stats = db.get_statistics()
        print_info(f"\nTotal scores: {stats['total_entries']} across {stats['unique_packs']} packs")
        print_info(f"Average score: {stats['avg_score']} | Min: {stats['min_score']} | Max: {stats['max_score']} | Pass rate: {stats['pass_rate']}%")

    return 0


def cmd_watch(args: argparse.Namespace) -> int:
    """Watch a pack for changes and auto-validate."""
    from .console import print_error, print_info

    try:
        from watchdog.observers import Observer
        from watchdog.events import FileSystemEventHandler
    except ImportError:
        print_error("Watch mode requires watchdog. Install with: pip install slicefoundry[watch]")
        return 1

    pack_path = Path(args.pack).resolve()
    if not pack_path.is_dir():
        print_error(f"Not a directory: {pack_path}")
        return 1

    print_info(f"Watching: {pack_path}")
    print_info("Press Ctrl+C to stop\n")

    class PackChangeHandler(FileSystemEventHandler):
        def __init__(self):
            self.last_run = 0

        def on_modified(self, event):
            import time
            if event.is_directory:
                return

            # Debounce
            now = time.time()
            if now - self.last_run < 1:
                return
            self.last_run = now

            ext = Path(event.src_path).suffix
            if ext in [".md", ".yml", ".yaml"]:
                print(f"\n[dim]File changed: {event.src_path}[/dim]")
                if args.score:
                    # Re-score
                    from .scoring import score_pack
                    from .console import print_scoring_report
                    try:
                        report = score_pack(pack_path, record_history=False)
                        print_scoring_report(report, show_feedback=False)
                    except Exception as e:
                        print(f"[error]Error: {e}[/error]")
                else:
                    # Just validate
                    run_tool("validate_pitch_pack.py", [str(pack_path)])

    handler = PackChangeHandler()
    observer = Observer()
    observer.schedule(handler, str(pack_path), recursive=False)
    observer.start()

    try:
        import time
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        observer.stop()
        print_info("\nStopped watching")

    observer.join()
    return 0


def cmd_test(args: argparse.Namespace) -> int:
    """Run regression tests."""
    return run_tool("run_regression.py", [])


def main() -> int:
    """Main entry point for the SliceFoundry CLI."""
    parser = argparse.ArgumentParser(
        prog="slicefoundry",
        description="SliceFoundry - A pitch-pack factory for game vertical slice prototypes",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  slicefoundry serve                    Start the web UI
  slicefoundry serve --port 3000        Start on a different port
  slicefoundry validate docs/pitches/my_game
  slicefoundry score docs/pitches/my_game --threshold 80
  slicefoundry new my_game --title "My Awesome Game"
  slicefoundry draft idea.md -o ./my_pack/
  slicefoundry history my_game --trend
  slicefoundry watch docs/pitches/my_game --score
        """
    )

    parser.add_argument(
        "--version", "-V",
        action="version",
        version="%(prog)s 2.0.0"
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # serve command
    serve_parser = subparsers.add_parser("serve", help="Start the SliceFoundry Studio web server")
    serve_parser.add_argument("--host", default="127.0.0.1", help="Host to bind to (default: 127.0.0.1)")
    serve_parser.add_argument("--port", "-p", type=int, default=8000, help="Port to bind to (default: 8000)")
    serve_parser.add_argument("--reload", "-r", action="store_true", help="Enable auto-reload for development")
    serve_parser.set_defaults(func=cmd_serve)

    # validate command
    validate_parser = subparsers.add_parser("validate", help="Validate a pitch pack")
    validate_parser.add_argument("pack", help="Path to the pitch pack directory")
    validate_parser.set_defaults(func=cmd_validate)

    # score command
    score_parser = subparsers.add_parser("score", help="Score a pitch pack (0-100)")
    score_parser.add_argument("pack", help="Path to the pitch pack directory")
    score_parser.add_argument("--threshold", "-t", type=int, help="Pass threshold (default: 70)")
    score_parser.add_argument("--json", "-j", action="store_true", help="Output as JSON")
    score_parser.add_argument("--quiet", "-q", action="store_true", help="Only output the score")
    score_parser.add_argument("--brief", "-b", action="store_true", help="Hide detailed feedback")
    score_parser.add_argument("--no-history", action="store_true", help="Don't record to history")
    score_parser.set_defaults(func=cmd_score)

    # render command
    render_parser = subparsers.add_parser("render", help="Render a pack to HTML/PDF")
    render_parser.add_argument("pack", help="Path to the pitch pack directory")
    render_parser.set_defaults(func=cmd_render)

    # export command
    export_parser = subparsers.add_parser("export", help="Export a pack for NotebookLM")
    export_parser.add_argument("pack", help="Path to the pitch pack directory")
    export_parser.set_defaults(func=cmd_export)

    # export deck command
    deck_parser = subparsers.add_parser("deck", help="Export a pack as PPTX pitch deck")
    deck_parser.add_argument("pack", help="Path to the pitch pack directory")
    deck_parser.add_argument("--output", "-o", help="Output file path")
    deck_parser.add_argument("--theme", choices=["minimal", "bold", "corporate"], default="minimal")
    deck_parser.set_defaults(func=cmd_export_deck)

    # new command
    new_parser = subparsers.add_parser("new", help="Create a new pitch pack from template")
    new_parser.add_argument("codename", help="Codename for the new pack (e.g., my_game)")
    new_parser.add_argument("--title", "-t", help="Title for the pack (default: derived from codename)")
    new_parser.add_argument("--type", help="Pack type (default: pitch). Example: movie")
    new_parser.add_argument("--minutes", type=int, help="Runtime target in minutes (movie packs only)")
    new_parser.set_defaults(func=cmd_new)

    # prompt command
    prompt_parser = subparsers.add_parser("prompt", help="Generate prompts from an idea file")
    prompt_parser.add_argument("idea", help="Path to the idea file (or - for stdin)")
    prompt_parser.add_argument("--platform", help="Target platform (e.g., PC, Console)")
    prompt_parser.add_argument("--camera", help="Camera style (e.g., First-person, Top-down)")
    prompt_parser.add_argument("--vibe", help="Game vibe (e.g., tense, relaxing)")
    prompt_parser.add_argument("--session-length", help="Target session length (e.g., 10 minutes)")
    prompt_parser.set_defaults(func=cmd_prompt)

    # draft command (LLM)
    draft_parser = subparsers.add_parser("draft", help="Generate a complete pack from an idea (LLM)")
    draft_parser.add_argument("idea", help="Path to the idea file")
    draft_parser.add_argument("--output", "-o", help="Output directory")
    draft_parser.add_argument("--model", default="claude-sonnet-4-20250514",
                              help="LLM model to use (default: claude-sonnet-4-20250514)")
    draft_parser.add_argument("--dry-run", action="store_true", help="Preview prompts without API calls")
    draft_parser.add_argument("--no-confirm", action="store_true", help="Skip confirmation prompt")
    draft_parser.add_argument("--force", "-f", action="store_true", help="Overwrite existing output")
    draft_parser.set_defaults(func=cmd_draft)

    # review command (LLM)
    review_parser = subparsers.add_parser("review", help="Get LLM feedback on a pack")
    review_parser.add_argument("pack", help="Path to the pitch pack directory")
    review_parser.add_argument("--output", "-o", help="Save review to file")
    review_parser.add_argument("--model", default="claude-sonnet-4-20250514",
                               help="LLM model to use")
    review_parser.set_defaults(func=cmd_review)

    # history command
    history_parser = subparsers.add_parser("history", help="View scoring history")
    history_parser.add_argument("pack", nargs="?", help="Path to a specific pack (optional)")
    history_parser.add_argument("--limit", "-n", type=int, help="Number of entries to show")
    history_parser.add_argument("--trend", action="store_true", help="Show score trend chart")
    history_parser.add_argument("--clear", action="store_true", help="Clear history (for specific pack or all)")
    history_parser.set_defaults(func=cmd_history)

    # watch command
    watch_parser = subparsers.add_parser("watch", help="Watch pack for changes and auto-validate")
    watch_parser.add_argument("pack", help="Path to the pitch pack directory")
    watch_parser.add_argument("--score", "-s", action="store_true", help="Re-score on changes (slower)")
    watch_parser.set_defaults(func=cmd_watch)

    # test command
    test_parser = subparsers.add_parser("test", help="Run regression tests")
    test_parser.set_defaults(func=cmd_test)

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return 0

    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
