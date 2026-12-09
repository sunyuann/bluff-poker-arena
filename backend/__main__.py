"""Run the Bluff API: ``uv run python -m backend``."""

from __future__ import annotations

import argparse

import uvicorn


def main() -> None:
    parser = argparse.ArgumentParser(description="Bluff poker bot arena API")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--reload", action="store_true")
    parser.add_argument(
        "--db",
        default="sqlite:///bluff.db",
        help="SQLAlchemy URL (default sqlite:///bluff.db)",
    )
    args = parser.parse_args()
    # Recreate the module-level app against the requested DB.
    from backend.api.app import create_app

    uvicorn.run(create_app(db_url=args.db), host=args.host, port=args.port, reload=args.reload)


if __name__ == "__main__":
    main()
