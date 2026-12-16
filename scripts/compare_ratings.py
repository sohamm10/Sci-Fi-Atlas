"""Compare saved movie ratings/votes with fresh values from TMDB."""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from pathlib import Path
from typing import Any, TextIO

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from tmdb_client import (  # noqa: E402
    TMDBClient,
    TMDBConfigError,
    TMDBError,
    configure_stdio,
)

TOLERANCE = 0.1 + 1e-9


def _is_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def pick_movies(movies: list[dict[str, Any]], n: int, seed: int | None) -> list[dict[str, Any]]:
    count = max(0, int(n))
    if count == 0 or not movies:
        return []
    rng = random.Random(seed) if seed is not None else random.Random()
    return rng.sample(movies, min(count, len(movies)))


def _display_width(text: str) -> int:
    # Conservative width estimate: East Asian wide characters count as 2.
    import unicodedata

    width = 0
    for char in text:
        width += 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1
    return width


def _format_row(cells: list[str], widths: list[int]) -> str:
    parts = []
    for cell, width in zip(cells, widths):
        padding = max(0, width - _display_width(cell))
        parts.append(cell + " " * padding)
    return "  ".join(parts).rstrip()


def run_comparison(
    data_path: Path,
    *,
    n: int = 10,
    seed: int | None = None,
    client: TMDBClient | None = None,
    out: TextIO | None = None,
) -> int:
    out = out if out is not None else sys.stdout

    def emit(message: str = "") -> None:
        print(message, file=out, flush=True)

    try:
        data = json.loads(Path(data_path).read_text(encoding="utf-8"))
    except OSError as exc:
        emit(f"Error: could not read {data_path}: {exc.strerror or type(exc).__name__}")
        return 1
    except json.JSONDecodeError as exc:
        emit(f"Error: invalid JSON in {data_path} at line {exc.lineno} column {exc.colno}")
        return 1
    movies = data.get("movies") if isinstance(data, dict) else None
    if not isinstance(movies, list):
        emit("Error: movies.json has no movies list")
        return 1
    movies = [movie for movie in movies if isinstance(movie, dict) and "id" in movie]
    if not movies:
        emit("Error: no movies to compare")
        return 1

    selected = pick_movies(movies, n, seed)
    if not selected:
        emit("No movies selected (--n must be positive).")
        return 0

    if client is None:
        try:
            client = TMDBClient()
        except TMDBConfigError as exc:
            emit(f"Error: {exc}")
            return 1
        except Exception as exc:
            emit(f"Error: {type(exc).__name__}")
            return 1

    rows: list[tuple[int, str, str, str, str, str, str]] = []
    failures = 0
    drift_failures = 0
    for movie in selected:
        movie_id = movie.get("id")
        title = movie.get("title") if isinstance(movie.get("title"), str) else ""
        saved_rating = movie.get("rating")
        saved_votes = movie.get("votes")
        try:
            live = client.get(f"/movie/{int(movie_id)}", {"language": "en-US"})
        except TMDBError as exc:
            message = exc.args[0] if exc.args else "TMDB error"
            emit(f"Error fetching movie {movie_id}: {message}")
            failures += 1
            continue
        except Exception as exc:  # Never expose a credential in output.
            sanitizer = getattr(client, "sanitize", None)
            if callable(sanitizer):
                detail = sanitizer(f"{type(exc).__name__}: {exc}")
            else:
                detail = type(exc).__name__
            emit(f"Error fetching movie {movie_id}: {detail}")
            failures += 1
            continue
        if not isinstance(live, dict):
            emit(f"Error fetching movie {movie_id}: unexpected TMDB payload")
            failures += 1
            continue
        live_rating = live.get("vote_average")
        live_votes = live.get("vote_count")
        if not _is_number(live_rating) or not _is_number(live_votes):
            emit(f"Error fetching movie {movie_id}: live rating or votes missing")
            failures += 1
            continue
        if not _is_number(saved_rating) or not _is_number(saved_votes):
            emit(f"Error: saved rating or votes missing for movie {movie_id}")
            failures += 1
            continue
        saved_rating_f = float(saved_rating)
        live_rating_f = float(live_rating)
        drift = abs(saved_rating_f - live_rating_f)
        if drift > TOLERANCE:
            drift_failures += 1
        rows.append(
            (
                int(movie_id),
                title,
                f"{saved_rating_f:.1f}",
                f"{live_rating_f:.2f}",
                f"{drift:.2f}",
                f"{int(round(float(saved_votes)))}",
                f"{int(round(live_votes))}",
            )
        )

    headers = ["id", "saved", "live", "drift", "saved votes", "live votes", "title"]
    table = [headers] + [list(row) for row in rows]
    widths = [
        max(_display_width(str(row[column])) for row in table)
        for column in range(len(headers))
    ]
    emit(_format_row(headers, widths))
    emit(_format_row(["-" * width for width in widths], widths))
    for row in rows:
        emit(_format_row([str(cell) for cell in row], widths))

    emit(
        f"Compared {len(rows)} movie(s): failures={failures}, "
        f"beyond {TOLERANCE - 1e-9:g} rating drift={drift_failures}"
    )
    return 1 if failures or drift_failures else 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Compare saved ratings/votes with fresh TMDB values."
    )
    parser.add_argument("--n", type=int, default=10, help="number of random movies (default: 10)")
    parser.add_argument("--seed", type=int, default=None, help="random seed")
    parser.add_argument(
        "--data",
        default=str(PROJECT_ROOT / "data" / "movies.json"),
        help="movies.json path (default: data/movies.json)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    configure_stdio()
    args = build_parser().parse_args(argv)
    try:
        return run_comparison(Path(args.data), n=args.n, seed=args.seed)
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr)
        return 130
    except Exception as exc:
        print(f"Error: {type(exc).__name__}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
