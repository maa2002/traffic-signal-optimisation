"""Export the FastAPI OpenAPI schema to ``docs/openapi.json``.

Sprint 3 (TT-62) — imports the live ``src.serving.app`` FastAPI instance
and serialises ``app.openapi()`` to disk so the spec can be version-
controlled, diffed in PRs, and consumed by tooling without spinning up
the API.

Usage:
    python scripts/export_openapi.py
    python scripts/export_openapi.py --output docs/openapi.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from loguru import logger

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = PROJECT_ROOT / "docs" / "openapi.json"


def export(output: Path) -> Path:
    """Serialise the FastAPI OpenAPI schema to ``output`` and return the path."""
    # Importing inside the function keeps ``--help`` cheap on cold venvs.
    from src.serving.app import app

    schema = app.openapi()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(schema, indent=2, sort_keys=True), encoding="utf-8")
    logger.info("OpenAPI spec written: {}", output)
    return output


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help=f"Output path for the OpenAPI JSON (default: {DEFAULT_OUTPUT})",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    export(args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
