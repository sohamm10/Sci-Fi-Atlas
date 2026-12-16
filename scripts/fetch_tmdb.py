"""Fetch the Sci-Fi movie cache from TMDB.

Writes one trimmed raw JSON file per movie under ``<cache>/movies/<id>.json``
and an ``index.json`` with ids and fetch times.  Never writes credentials to
the cache.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from tmdb_client import (  # noqa: E402
    TMDBClient,
    TMDBConfigError,
    TMDBError,
    configure_stdio,
)

PROJECT_ROOT = SCRIPT_DIR.parent
DEFAULT_CACHE_DIR = PROJECT_ROOT / ".cache" / "tmdb"
DISCOVER_PARAMS = {
    "with_genres": "878",
    "vote_count.gte": "100",
    "include_adult": "false",
    "include_video": "false",
    "language": "en-US",
    "sort_by": "vote_count.desc",
}
DETAIL_PARAMS = {
    "append_to_response": "credits,keywords,external_ids",
    "language": "en-US",
}
MAX_PAGES = 500
MAX_CACHE_AGE_DAYS = 150
DEFAULT_MAX_AGE_DAYS = 7
DEFAULT_WORKERS = 8


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso_utc(dt: datetime | None = None) -> str:
    value = dt or utc_now()
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    value = value.astimezone(timezone.utc).replace(microsecond=0)
    return value.isoformat().replace("+00:00", "Z")


def parse_utc(value: Any) -> datetime | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(float(value), tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    if text.endswith("Z") or text.endswith("z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def atomic_write_text(path: Path, text: str) -> None:
    """Write UTF-8 text atomically via a temporary file in the same folder."""

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp_name = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=str(target.parent),
            prefix=target.name + ".",
            suffix=".tmp",
            delete=False,
        ) as handle:
            temp_name = handle.name
            handle.write(text)
            handle.flush()
            try:
                os.fsync(handle.fileno())
            except OSError:
                pass
        os.replace(temp_name, target)
        temp_name = None
    finally:
        if temp_name:
            try:
                os.unlink(temp_name)
            except OSError:
                pass


def save_json_atomic(path: Path, data: Any) -> None:
    text = json.dumps(data, ensure_ascii=False, indent=1) + "\n"
    atomic_write_text(path, text)


def movie_path(cache_dir: Path, movie_id: int) -> Path:
    return Path(cache_dir) / "movies" / f"{int(movie_id)}.json"


def index_path(cache_dir: Path) -> Path:
    return Path(cache_dir) / "index.json"


def load_index(cache_dir: Path) -> dict[str, Any]:
    path = index_path(cache_dir)
    try:
        text = path.read_text(encoding="utf-8")
        data = json.loads(text)
    except (OSError, UnicodeError, json.JSONDecodeError):
        data = None
    if not isinstance(data, dict):
        data = {}
    return {
        "schema": 1,
        "updatedAt": data.get("updatedAt"),
        "ids": data.get("ids") if isinstance(data.get("ids"), list) else [],
        "fetchedAt": data.get("fetchedAt")
        if isinstance(data.get("fetchedAt"), dict)
        else {},
    }


def index_fetch_time(index: dict[str, Any], movie_id: int) -> datetime | None:
    mapping = index.get("fetchedAt")
    if isinstance(mapping, dict):
        raw = mapping.get(str(movie_id))
        if raw is None:
            raw = mapping.get(int(movie_id))
        parsed = parse_utc(raw)
        if parsed is not None:
            return parsed
    return None


def stored_fetch_time(cache_dir: Path, index: dict[str, Any], movie_id: int) -> datetime | None:
    parsed = index_fetch_time(index, movie_id)
    if parsed is not None:
        return parsed
    path = movie_path(cache_dir, movie_id)
    try:
        return datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
    except OSError:
        return None


def trim_movie(raw: dict[str, Any]) -> dict[str, Any]:
    """Keep only the fields the site build needs, preserving TMDB structure."""

    if not isinstance(raw, dict):
        raise ValueError("movie payload is not an object")

    credits = raw.get("credits") if isinstance(raw.get("credits"), dict) else {}
    crew_raw = credits.get("crew") if isinstance(credits.get("crew"), list) else []
    directors = []
    for person in crew_raw:
        if isinstance(person, dict) and person.get("job") == "Director":
            name = person.get("name")
            if isinstance(name, str) and name:
                directors.append({"name": name, "job": "Director"})

    cast_raw = credits.get("cast") if isinstance(credits.get("cast"), list) else []
    cast_entries = []
    for idx, person in enumerate(cast_raw):
        if not isinstance(person, dict):
            continue
        order = person.get("order")
        if isinstance(order, bool) or not isinstance(order, (int, float)):
            order_value = idx
        else:
            order_value = order
        cast_entries.append(
            (
                order_value,
                idx,
                {
                    "name": person.get("name") if isinstance(person.get("name"), str) else "",
                    "character": person.get("character")
                    if isinstance(person.get("character"), str)
                    else "",
                    "order": order_value,
                },
            )
        )
    cast_entries.sort(key=lambda item: (item[0], item[1]))
    cast = [item[2] for item in cast_entries[:8]]

    keywords_raw = raw.get("keywords")
    keywords_list = []
    if isinstance(keywords_raw, dict):
        source_keywords = keywords_raw.get("keywords")
        if isinstance(source_keywords, list):
            keywords_list = source_keywords
    elif isinstance(keywords_raw, list):
        keywords_list = keywords_raw
    keywords = []
    for keyword in keywords_list:
        if isinstance(keyword, dict) and isinstance(keyword.get("name"), str):
            keywords.append(
                {
                    "id": keyword.get("id"),
                    "name": keyword.get("name"),
                }
            )
        elif isinstance(keyword, str):
            keywords.append({"id": None, "name": keyword})

    genres_raw = raw.get("genres") if isinstance(raw.get("genres"), list) else []
    genres = []
    for genre in genres_raw:
        if isinstance(genre, dict):
            genres.append({"id": genre.get("id"), "name": genre.get("name")})

    external = raw.get("external_ids")
    if not isinstance(external, dict):
        external = {}
    imdb_id = external.get("imdb_id")
    if imdb_id is None:
        imdb_id = raw.get("imdb_id")

    return {
        "id": raw.get("id"),
        "title": raw.get("title") if isinstance(raw.get("title"), str) else "",
        "original_title": raw.get("original_title")
        if isinstance(raw.get("original_title"), str)
        else "",
        "release_date": raw.get("release_date")
        if isinstance(raw.get("release_date"), str)
        else "",
        "runtime": raw.get("runtime"),
        "status": raw.get("status") if isinstance(raw.get("status"), str) else "",
        "adult": raw.get("adult") if isinstance(raw.get("adult"), bool) else False,
        "vote_average": raw.get("vote_average"),
        "vote_count": raw.get("vote_count"),
        "overview": raw.get("overview") if isinstance(raw.get("overview"), str) else "",
        "tagline": raw.get("tagline") if isinstance(raw.get("tagline"), str) else "",
        "poster_path": raw.get("poster_path")
        if isinstance(raw.get("poster_path"), str)
        else None,
        "backdrop_path": raw.get("backdrop_path")
        if isinstance(raw.get("backdrop_path"), str)
        else None,
        "genres": genres,
        "keywords": {"keywords": keywords},
        "credits": {"cast": cast, "crew": directors},
        "external_ids": {"imdb_id": imdb_id if isinstance(imdb_id, str) else None},
    }


def discover_movie_ids(client: TMDBClient, max_pages: int = MAX_PAGES) -> list[int]:
    limit = min(max(1, int(max_pages)), MAX_PAGES)
    ids: list[int] = []
    seen: set[int] = set()
    page = 1
    total_pages = 1
    while page <= limit and page <= total_pages:
        params = dict(DISCOVER_PARAMS)
        params["page"] = page
        payload = client.get("/discover/movie", params)
        if not isinstance(payload, dict):
            raise TMDBError(f"TMDB returned an unexpected payload for /discover/movie")
        results = payload.get("results")
        if isinstance(results, list):
            for item in results:
                if not isinstance(item, dict):
                    continue
                movie_id = item.get("id")
                if (
                    isinstance(movie_id, int)
                    and not isinstance(movie_id, bool)
                    and movie_id not in seen
                ):
                    seen.add(movie_id)
                    ids.append(movie_id)
        if page == 1:
            raw_total = payload.get("total_pages")
            if isinstance(raw_total, int) and not isinstance(raw_total, bool) and raw_total > 0:
                total_pages = raw_total
            else:
                total_pages = 1
        page += 1
    return ids


def fetch_movie(client: TMDBClient, movie_id: int) -> dict[str, Any]:
    payload = client.get(f"/movie/{int(movie_id)}", dict(DETAIL_PARAMS))
    if not isinstance(payload, dict):
        raise TMDBError(f"TMDB returned an unexpected payload for /movie/{int(movie_id)}")
    return trim_movie(payload)


def prune_old_cache(
    cache_dir: Path, index: dict[str, Any], now: datetime, max_age_days: float = MAX_CACHE_AGE_DAYS
) -> int:
    """Delete cached movie files older than max_age_days (TMDB terms)."""

    movies_dir = Path(cache_dir) / "movies"
    if not movies_dir.is_dir():
        return 0
    cutoff = max_age_days * 86400.0
    removed = 0
    for path in sorted(movies_dir.glob("*.json")):
        stem = path.stem
        if not stem.isdigit():
            continue
        movie_id = int(stem)
        fetched = stored_fetch_time(cache_dir, index, movie_id)
        if fetched is None:
            continue
        age = (now - fetched).total_seconds()
        if age > cutoff:
            try:
                path.unlink()
                removed += 1
            except OSError:
                pass
    return removed


def is_cache_fresh(
    cache_dir: Path,
    index: dict[str, Any],
    movie_id: int,
    now: datetime,
    max_age_days: float,
) -> bool:
    path = movie_path(cache_dir, movie_id)
    if not path.is_file():
        return False
    fetched = stored_fetch_time(cache_dir, index, movie_id)
    if fetched is None:
        return False
    age = (now - fetched).total_seconds()
    return age <= max_age_days * 86400.0


def _fetch_one(client: TMDBClient, movie_id: int) -> tuple[int, dict[str, Any], str]:
    trimmed = fetch_movie(client, movie_id)
    finished = iso_utc()
    return movie_id, trimmed, finished


def fetch_movies(
    cache_dir: Path,
    client: TMDBClient,
    *,
    max_age_days: float = DEFAULT_MAX_AGE_DAYS,
    refresh: bool = False,
    workers: int = DEFAULT_WORKERS,
    out=None,
) -> dict[str, Any]:
    out = out if out is not None else sys.stdout
    cache = Path(cache_dir)
    movies_dir = cache / "movies"
    movies_dir.mkdir(parents=True, exist_ok=True)
    now = utc_now()
    index = load_index(cache)
    removed_old = prune_old_cache(cache, index, now, MAX_CACHE_AGE_DAYS)

    def emit(message: str) -> None:
        print(message, file=out, flush=True)

    emit(f"Discovering science-fiction movies from TMDB (max {MAX_PAGES} pages)...")
    ids = discover_movie_ids(client)
    emit(f"Discovered {len(ids)} unique movie id(s).")
    if removed_old:
        emit(f"Removed {removed_old} cached movie file(s) older than {MAX_CACHE_AGE_DAYS} days.")

    reused: list[int] = []
    to_fetch: list[int] = []
    for movie_id in ids:
        if not refresh and is_cache_fresh(cache, index, movie_id, now, max_age_days):
            reused.append(movie_id)
        else:
            to_fetch.append(movie_id)
    emit(
        f"Cache: {len(reused)} fresh, {len(to_fetch)} to fetch "
        f"(max age {max_age_days:g} days, workers {workers})."
    )

    new_times: dict[int, str] = {}
    failures: list[tuple[int, str]] = []
    total_to_fetch = len(to_fetch)
    if total_to_fetch:
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, int(workers))) as pool:
            futures = {
                pool.submit(_fetch_one, client, movie_id): movie_id
                for movie_id in to_fetch
            }
            done = 0
            for future in concurrent.futures.as_completed(futures):
                movie_id = futures[future]
                done += 1
                try:
                    fetched_id, trimmed, fetched_time = future.result()
                except TMDBError as exc:
                    message = exc.args[0] if exc.args else "TMDB error"
                    failures.append((movie_id, str(message)))
                    emit(f"[failed {done}/{total_to_fetch}] {movie_id}: {message}")
                    continue
                except Exception as exc:  # Defensive: never leak a credential.
                    message = client.sanitize(f"{type(exc).__name__}: {exc}")
                    failures.append((movie_id, message))
                    emit(f"[failed {done}/{total_to_fetch}] {movie_id}: {message}")
                    continue
                try:
                    save_json_atomic(movie_path(cache, fetched_id), trimmed)
                except Exception as exc:
                    message = client.sanitize(f"{type(exc).__name__}: {exc}")
                    failures.append((movie_id, message))
                    emit(f"[failed {done}/{total_to_fetch}] {fetched_id}: {message}")
                    continue
                new_times[fetched_id] = fetched_time
                title = trimmed.get("title") or ""
                emit(f"[fetched {done}/{total_to_fetch}] {fetched_id} {title}")

    # Rebuild the index from what is actually on disk.  Discovered ids come
    # first (in discover order); any older cached files stay indexed too.
    on_disk_ids: list[int] = []
    if movies_dir.is_dir():
        for path in movies_dir.glob("*.json"):
            if path.stem.isdigit():
                on_disk_ids.append(int(path.stem))
    on_disk_set = set(on_disk_ids)
    discovered_set = set(ids)
    indexed_ids = [movie_id for movie_id in ids if movie_id in on_disk_set]
    indexed_ids += sorted(movie_id for movie_id in on_disk_ids if movie_id not in discovered_set)
    fetch_times: dict[str, str] = {}
    for movie_id in indexed_ids:
        path = movie_path(cache, movie_id)
        if not path.is_file():
            continue
        if movie_id in new_times:
            stamp = new_times[movie_id]
        else:
            old_dt = stored_fetch_time(cache, index, movie_id)
            if old_dt is None:
                try:
                    old_dt = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
                except OSError:
                    old_dt = None
            stamp = iso_utc(old_dt) if old_dt is not None else iso_utc()
        fetch_times[str(movie_id)] = stamp

    new_index = {
        "schema": 1,
        "updatedAt": iso_utc(),
        "ids": indexed_ids,
        "fetchedAt": fetch_times,
    }
    save_json_atomic(index_path(cache), new_index)

    summary = {
        "discovered": len(ids),
        "reused": len(reused),
        "fetched": len(new_times),
        "failed": len(failures),
        "removedOld": removed_old,
        "cached": len(indexed_ids),
        "failures": failures,
    }
    emit(
        f"Summary: discovered={summary['discovered']} reused={summary['reused']} "
        f"fetched={summary['fetched']} failed={summary['failed']} "
        f"removedOld={summary['removedOld']} cached={summary['cached']}"
    )
    return summary


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Fetch Sci-Fi movies from TMDB into a cache.")
    parser.add_argument(
        "--cache",
        default=str(DEFAULT_CACHE_DIR),
        help="cache folder (default: .cache/tmdb in the project root)",
    )
    parser.add_argument(
        "--max-age-days",
        type=float,
        default=float(DEFAULT_MAX_AGE_DAYS),
        help="reuse cached movie files younger than this many days (default: 7)",
    )
    parser.add_argument("--refresh", action="store_true", help="ignore fresh cache entries")
    parser.add_argument(
        "--workers", type=int, default=DEFAULT_WORKERS, help="detail fetch threads (default: 8)"
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    configure_stdio()
    args = build_parser().parse_args(argv)
    try:
        client = TMDBClient()
    except TMDBConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # Keep unexpected init errors secret-free.
        print(f"Error: {type(exc).__name__}", file=sys.stderr)
        return 1
    try:
        summary = fetch_movies(
            Path(args.cache),
            client,
            max_age_days=args.max_age_days,
            refresh=args.refresh,
            workers=args.workers,
        )
    except TMDBError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr)
        return 130
    except Exception as exc:
        print(f"Error: {client.sanitize(type(exc).__name__)}", file=sys.stderr)
        return 1
    return 1 if summary.get("failed") else 0


if __name__ == "__main__":
    raise SystemExit(main())
