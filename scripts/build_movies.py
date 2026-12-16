"""Build data/movies.json (and a build report) from the TMDB cache."""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import tempfile
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent

SUBGENRE_ORDER = [
    "space-opera",
    "cyberpunk",
    "time-travel",
    "dystopian",
    "post-apocalyptic",
    "alien-contact",
    "ai-robots",
    "sci-fi-horror",
    "kaiju-monsters",
    "sci-fi-comedy",
]
SUBGENRE_NAMES = {
    "space-opera": "Space Opera",
    "cyberpunk": "Cyberpunk",
    "time-travel": "Time Travel",
    "dystopian": "Dystopian",
    "post-apocalyptic": "Post-Apocalyptic",
    "alien-contact": "Alien Contact & Invasion",
    "ai-robots": "AI & Robots",
    "sci-fi-horror": "Sci-Fi Horror",
    "kaiju-monsters": "Kaiju & Monsters",
    "sci-fi-comedy": "Sci-Fi Comedy",
}
IMAGE_BASE = "https://image.tmdb.org/t/p/"
RANKING_FORMULA = "(v*R + m*C) / (v + m)"
M = 1000.0
PRIMARY_MIN_VOTES = 500
FALLBACK_MIN_VOTES = 100
TOP_N = 50
DEFAULT_EXTRA = 725
MIN_RUNTIME = 40
CACHE_MAX_DAYS = 180


class BuildError(Exception):
    """Raised for configuration, cache or output problems."""


def configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (AttributeError, OSError, ValueError):
                pass


def atomic_write_text(path: Path, text: str) -> None:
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


def json_load_file(path: Path, label: str) -> Any:
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        raise BuildError(f"Could not read {label} {path}: {exc.strerror or type(exc).__name__}") from None
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise BuildError(
            f"Invalid JSON in {label} {path} at line {exc.lineno} column {exc.colno}"
        ) from None


def normalize_keyword(value: Any) -> str:
    return value.strip().lower() if isinstance(value, str) else ""


def _keyword_set_from_rule(values: Any, label: str) -> set[str]:
    if values is None:
        return set()
    if not isinstance(values, list):
        raise BuildError(f"{label} must be a list of keywords")
    result: set[str] = set()
    for item in values:
        if not isinstance(item, str):
            raise BuildError(f"{label} must contain only strings")
        normalized = item.strip().lower()
        if normalized:
            result.add(normalized)
    return result


def _genre_id_set(values: Any, label: str) -> set[int]:
    if values is None:
        return set()
    if not isinstance(values, list):
        raise BuildError(f"{label} must be a list of TMDB genre ids")
    result: set[int] = set()
    for item in values:
        if isinstance(item, bool):
            continue
        if isinstance(item, int):
            result.add(item)
        elif isinstance(item, str) and item.strip().lstrip("-").isdigit():
            result.add(int(item.strip()))
        else:
            raise BuildError(f"{label} must contain integers")
    return result


def prepare_rules(raw_rules: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(raw_rules, dict):
        raise BuildError("Rules file must contain a JSON object keyed by subgenre id")
    ordered_ids = [sid for sid in SUBGENRE_ORDER if sid in raw_rules]
    ordered_ids += [sid for sid in raw_rules if sid not in SUBGENRE_ORDER]
    prepared: dict[str, dict[str, Any]] = {}
    for sub_id in ordered_ids:
        rule = raw_rules[sub_id]
        if not isinstance(sub_id, str) or not sub_id.strip():
            raise BuildError("Subgenre ids must be non-empty strings")
        if not isinstance(rule, dict):
            raise BuildError(f"Rule for subgenre {sub_id!r} must be an object")
        label = f"Subgenre {sub_id!r}"
        definition = rule.get("definition")
        definition = definition if isinstance(definition, str) else ""
        provided_name = rule.get("name")
        if isinstance(provided_name, str) and provided_name.strip():
            name = provided_name.strip()
        else:
            name = SUBGENRE_NAMES.get(sub_id, sub_id.replace("-", " ").title())
        prepared[sub_id] = {
            "id": sub_id,
            "name": name,
            "definition": definition,
            "strong": _keyword_set_from_rule(rule.get("strong"), f"{label} strong"),
            "support": _keyword_set_from_rule(rule.get("support"), f"{label} support"),
            "exclude": _keyword_set_from_rule(rule.get("exclude"), f"{label} exclude"),
            "genres": _genre_id_set(rule.get("genres"), f"{label} genres"),
        }
    return prepared


def _normalize_movie_key(key: Any) -> str:
    if isinstance(key, bool):
        return str(key)
    if isinstance(key, int):
        return str(key)
    text = str(key).strip()
    if text.isdigit():
        return str(int(text))
    return text


def prepare_overrides(raw_overrides: Any, rules: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    if raw_overrides is None:
        return {}
    if not isinstance(raw_overrides, dict):
        raise BuildError("Overrides file must contain a JSON object keyed by movie id")
    prepared: dict[str, dict[str, Any]] = {}

    def read_sub_list(value: Any, movie_key: str, field: str) -> list[str]:
        if value is None:
            return []
        if not isinstance(value, list):
            raise BuildError(f"Override for movie {movie_key}: {field} must be a list")
        result = []
        for item in value:
            if not isinstance(item, str):
                raise BuildError(f"Override for movie {movie_key}: {field} must contain strings")
            sub_id = item.strip()
            if sub_id not in rules:
                raise BuildError(
                    f"Override for movie {movie_key} references unknown subgenre {sub_id!r}"
                )
            if sub_id not in result:
                result.append(sub_id)
        return result

    for key, value in raw_overrides.items():
        movie_key = _normalize_movie_key(key)
        if not isinstance(value, dict):
            raise BuildError(f"Override for movie {movie_key} must be an object")
        reason = value.get("reason")
        reason = reason if isinstance(reason, str) else ""
        prepared[movie_key] = {
            "add": read_sub_list(value.get("add"), movie_key, "add"),
            "remove": read_sub_list(value.get("remove"), movie_key, "remove"),
            "reason": reason,
        }
    return prepared


def extract_keywords(raw: dict[str, Any]) -> set[str]:
    container = raw.get("keywords")
    if isinstance(container, dict):
        entries = container.get("keywords")
    elif isinstance(container, list):
        entries = container
    else:
        entries = []
    result: set[str] = set()
    if not isinstance(entries, list):
        return result
    for entry in entries:
        if isinstance(entry, dict):
            name = entry.get("name")
        elif isinstance(entry, str):
            name = entry
        else:
            continue
        normalized = normalize_keyword(name)
        if normalized:
            result.add(normalized)
    return result


def extract_genre_ids(raw: dict[str, Any]) -> set[int]:
    entries = raw.get("genres")
    result: set[int] = set()
    if not isinstance(entries, list):
        return result
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        value = entry.get("id")
        if isinstance(value, bool):
            continue
        if isinstance(value, int):
            result.add(value)
        elif isinstance(value, str) and value.strip().isdigit():
            result.add(int(value.strip()))
    return result


def _as_int(value: Any, default: int = 0) -> int:
    if isinstance(value, bool):
        return default
    if isinstance(value, int):
        return value
    if isinstance(value, float) and math.isfinite(value):
        return int(round(value))
    return default


def _as_float(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    if not math.isfinite(number):
        return None
    return number


def _is_adult(raw: dict[str, Any]) -> bool:
    value = raw.get("adult")
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in ("true", "1", "yes")
    return bool(value)


def eligibility(raw: Any) -> tuple[bool, str | None]:
    """Return (eligible, skip_reason) per the SPEC filters."""

    if not isinstance(raw, dict):
        return False, "not-an-object"
    release_date = raw.get("release_date")
    if not isinstance(release_date, str) or not re.match(r"^\d{4}", release_date.strip()):
        return False, "no-release-year"
    year = int(release_date.strip()[:4])
    if year <= 0:
        return False, "no-release-year"
    runtime = _as_float(raw.get("runtime"))
    if runtime is None or runtime < MIN_RUNTIME:
        return False, "runtime-under-40"
    if raw.get("status") != "Released":
        return False, "not-released"
    if _is_adult(raw):
        return False, "adult"
    rating = _as_float(raw.get("vote_average"))
    if rating is None or rating <= 0 or rating > 10:
        return False, "no-rating"
    return True, None


def make_candidate(raw: dict[str, Any]) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    raw_id = raw.get("id")
    if isinstance(raw_id, bool):
        return None
    if isinstance(raw_id, int):
        movie_id = raw_id
    elif isinstance(raw_id, str) and raw_id.strip().lstrip("-").isdigit():
        movie_id = int(raw_id.strip())
    else:
        return None
    release_date = str(raw.get("release_date") or "").strip()
    year = int(release_date[:4])
    rating = float(raw.get("vote_average"))
    runtime = _as_float(raw.get("runtime"))
    votes = max(0, _as_int(raw.get("vote_count"), 0))
    title = raw.get("title") if isinstance(raw.get("title"), str) else ""
    original_title = raw.get("original_title")
    if not isinstance(original_title, str) or not original_title:
        original_title = title
    return {
        "id": movie_id,
        "raw": raw,
        "title": title,
        "originalTitle": original_title,
        "year": year,
        "releaseDate": release_date,
        "runtime": int(round(runtime)) if runtime is not None else 0,
        "rawRating": rating,
        "rating": round(rating, 1),
        "votes": votes,
        "keywords": extract_keywords(raw),
        "genres": extract_genre_ids(raw),
    }


def evaluate_subgenre(candidate: dict[str, Any], rule: dict[str, Any]) -> dict[str, Any]:
    keywords = candidate["keywords"]
    strong_hits = sorted(keywords & rule["strong"])
    support_hits = sorted(keywords & rule["support"])
    genre_hits = sorted(g for g in candidate["genres"] if g in rule["genres"])
    excluded_hits = sorted(keywords & rule["exclude"])
    condition = bool(strong_hits) or len(support_hits) >= 2 or bool(genre_hits)
    matched = bool(condition and not excluded_hits)
    reasons: list[str] = []
    if strong_hits:
        reasons.append("strong")
    if len(support_hits) >= 2:
        reasons.append("support")
    if genre_hits:
        reasons.append("genre")
    return {
        "matched": matched,
        "strong": strong_hits,
        "support": support_hits,
        "genres": genre_hits,
        "excluded": excluded_hits,
        "reasons": reasons,
    }


def _rank_key_from_values(weighted: float, votes: int, movie_id: int) -> tuple[float, int, int]:
    return (-weighted, -votes, movie_id)


def rank_key(movie: dict[str, Any]) -> tuple[float, int, int]:
    return _rank_key_from_values(float(movie["weighted"]), int(movie["votes"]), int(movie["id"]))


def _parse_timestamp(value: Any) -> datetime | None:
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


def _id_key(value: Any) -> str:
    text = str(value).strip()
    if text.lstrip("-").isdigit():
        return str(int(text))
    return text


def load_fetch_times(cache_dir: Path) -> dict[str, datetime]:
    """Read fetch times from index.json, tolerating a few reasonable shapes."""

    path = Path(cache_dir) / "index.json"
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return {}
    times: dict[str, datetime] = {}

    def put(key: Any, value: Any) -> None:
        parsed = _parse_timestamp(value)
        if parsed is not None and key is not None:
            times[_id_key(key)] = parsed

    def handle_mapping(mapping: dict[str, Any]) -> None:
        for key, value in mapping.items():
            if isinstance(value, dict):
                for field in ("fetchedAt", "fetched_at", "fetched", "time", "fetchTime"):
                    if field in value:
                        put(key, value[field])
                        break
            elif isinstance(value, (str, int, float)) and not isinstance(value, bool):
                put(key, value)

    def handle_entry(entry: dict[str, Any]) -> None:
        movie_id = entry.get("id")
        if movie_id is None:
            movie_id = entry.get("movie_id", entry.get("movieId"))
        if movie_id is None:
            return
        for field in ("fetchedAt", "fetched_at", "fetched", "time", "fetchTime"):
            if field in entry:
                put(movie_id, entry[field])
                break

    def walk(obj: Any, depth: int = 0) -> None:
        if depth > 4:
            return
        if isinstance(obj, list):
            for item in obj:
                if isinstance(item, dict):
                    handle_entry(item)
        elif isinstance(obj, dict):
            handle_entry(obj)
            for field in (
                "fetchedAt",
                "fetched_at",
                "fetchTimes",
                "fetchedTimes",
                "times",
                "movies",
                "items",
                "entries",
                "index",
            ):
                value = obj.get(field)
                if isinstance(value, dict):
                    if field in ("fetchedAt", "fetched_at", "fetchTimes", "fetchedTimes", "times"):
                        handle_mapping(value)
                    else:
                        # Could be id -> timestamp or id -> {"fetchedAt": ...}
                        handle_mapping(value)
                        walk(value, depth + 1)
                elif isinstance(value, list):
                    walk(value, depth + 1)

    walk(raw)
    return times


def _iso_utc(dt: datetime) -> str:
    value = dt.astimezone(timezone.utc).replace(microsecond=0)
    return value.isoformat().replace("+00:00", "Z")


def _clean_image(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    if not text.startswith("/"):
        text = "/" + text
    return text


def _extract_credits(raw: dict[str, Any]) -> tuple[list[str], list[dict[str, str]]]:
    credits = raw.get("credits") if isinstance(raw.get("credits"), dict) else {}
    crew = credits.get("crew") if isinstance(credits.get("crew"), list) else []
    directors: list[str] = []
    seen_directors: set[str] = set()
    for person in crew:
        if not isinstance(person, dict):
            continue
        if person.get("job") != "Director":
            continue
        name = person.get("name")
        if not isinstance(name, str) or not name.strip():
            continue
        cleaned = name.strip()
        if cleaned not in seen_directors:
            seen_directors.add(cleaned)
            directors.append(cleaned)

    cast_raw = credits.get("cast") if isinstance(credits.get("cast"), list) else []
    entries: list[tuple[float, int, dict[str, str]]] = []
    for index, person in enumerate(cast_raw):
        if not isinstance(person, dict):
            continue
        order_value = person.get("order")
        if isinstance(order_value, bool) or not isinstance(order_value, (int, float)):
            order_value = index
        name = person.get("name")
        character = person.get("character")
        entries.append(
            (
                float(order_value),
                index,
                {
                    "name": name if isinstance(name, str) else "",
                    "character": character if isinstance(character, str) else "",
                },
            )
        )
    entries.sort(key=lambda item: (item[0], item[1]))
    cast = [item[2] for item in entries[:8]]
    return directors, cast


def _format_movies_json(data: dict[str, Any]) -> str:
    """Pretty top-level JSON with every movie compact on a single line."""

    lines = ["{"]
    keys = list(data.keys())
    for key_index, key in enumerate(keys):
        value = data[key]
        comma = "," if key_index < len(keys) - 1 else ""
        if key == "movies" and isinstance(value, list):
            lines.append(' "movies": [')
            for index, movie in enumerate(value):
                line = "  " + json.dumps(
                    movie, ensure_ascii=False, separators=(",", ":")
                )
                if index < len(value) - 1:
                    line += ","
                lines.append(line)
            lines.append(" ]" + comma)
            continue
        rendered = json.dumps(value, ensure_ascii=False, indent=1).splitlines()
        lines.append(f' "{key}": {rendered[0]}')
        for middle in rendered[1:-1]:
            lines.append(" " + middle)
        if len(rendered) > 1:
            lines.append(" " + rendered[-1] + comma)
        else:
            lines[-1] += comma
    lines.append("}")
    return "\n".join(lines) + "\n"


def format_dataset_json(data: dict[str, Any]) -> str:
    return _format_movies_json(data)


def format_report_json(report: dict[str, Any]) -> str:
    return json.dumps(report, ensure_ascii=False, indent=2) + "\n"


def load_cache_entries(cache_dir: Path) -> list[dict[str, Any]]:
    movies_dir = Path(cache_dir) / "movies"
    if not movies_dir.is_dir():
        raise BuildError(f"Cache movies folder not found: {movies_dir}")
    paths = sorted(
        movies_dir.glob("*.json"),
        key=lambda p: (0, int(p.stem)) if p.stem.isdigit() else (1, p.name),
    )
    entries: list[dict[str, Any]] = []
    for path in paths:
        raw = json_load_file(path, f"cached movie file {path.name}")
        if not isinstance(raw, dict):
            raise BuildError(f"Cached movie file {path.name} is not a JSON object")
        entries.append({"raw": raw, "path": path})
    return entries


def build_dataset(
    cache_dir: Path,
    raw_rules: Any,
    raw_overrides: Any = None,
    *,
    now: datetime | None = None,
    extra: int = DEFAULT_EXTRA,
) -> tuple[dict[str, Any], dict[str, Any]]:
    if isinstance(extra, bool) or not isinstance(extra, int) or extra < 0:
        raise BuildError("extra must be a non-negative integer")
    rules = prepare_rules(raw_rules)
    overrides = prepare_overrides(raw_overrides, rules)
    entries = load_cache_entries(cache_dir)
    fetch_times = load_fetch_times(cache_dir)
    generated_at = now if now is not None else datetime.now(timezone.utc)
    if generated_at.tzinfo is None:
        generated_at = generated_at.replace(tzinfo=timezone.utc)
    generated_at = generated_at.astimezone(timezone.utc)

    skipped: Counter[str] = Counter()
    candidates: list[dict[str, Any]] = []
    seen_ids: dict[int, str] = {}
    for entry in entries:
        raw = entry["raw"]
        ok, reason = eligibility(raw)
        if not ok:
            skipped[reason or "ineligible"] += 1
            continue
        candidate = make_candidate(raw)
        if candidate is None:
            skipped["invalid-id"] += 1
            continue
        movie_id = candidate["id"]
        if movie_id in seen_ids:
            raise BuildError(f"Duplicate movie id {movie_id} in cache")
        seen_ids[movie_id] = entry["path"].name

        # Fetch time for this movie (index first, then file mtime).
        fetched = fetch_times.get(_id_key(movie_id))
        if fetched is None:
            try:
                fetched = datetime.fromtimestamp(entry["path"].stat().st_mtime, tz=timezone.utc)
            except OSError:
                fetched = generated_at
        candidate["fetchedAt"] = fetched
        candidate["path"] = entry["path"]
        candidates.append(candidate)

    eligible_500 = [c for c in candidates if c["votes"] >= PRIMARY_MIN_VOTES]
    if eligible_500:
        c_raw = sum(c["rawRating"] for c in eligible_500) / len(eligible_500)
    else:
        c_raw = 0.0

    for candidate in candidates:
        weighted_raw = (
            candidate["votes"] * candidate["rawRating"] + M * c_raw
        ) / (candidate["votes"] + M)
        candidate["weighted"] = round(weighted_raw, 3)

    # Rule evaluation for every eligible candidate in every subgenre.
    evaluations: dict[tuple[int, str], dict[str, Any]] = {}
    for candidate in candidates:
        for sub_id, rule in rules.items():
            evaluations[(candidate["id"], sub_id)] = evaluate_subgenre(candidate, rule)

    subgenre_outputs: list[dict[str, Any]] = []
    report_subgenres: dict[str, dict[str, Any]] = {}
    selected_ranks: dict[int, dict[str, int]] = {}
    selected_match_info: dict[tuple[int, str], dict[str, Any]] = {}
    overrides_applied: list[dict[str, Any]] = []
    subgenre_override_info: dict[str, dict[int, str]] = {}

    for sub_id, rule in rules.items():
        matched_ids: set[int] = set()
        forced_by_override: set[int] = set()
        override_reasons: dict[int, str] = {}
        for candidate in candidates:
            movie_key = _id_key(candidate["id"])
            evaluation = dict(evaluations[(candidate["id"], sub_id)])
            is_matched = evaluation["matched"]
            reasons = list(evaluation["reasons"])
            forced = False
            override = overrides.get(movie_key)
            if override is not None:
                if sub_id in override["remove"]:
                    is_matched = False
                    reasons = []
                if sub_id in override["add"]:
                    if not is_matched:
                        forced = True
                        if "override" not in reasons:
                            reasons.append("override")
                    is_matched = True
            if is_matched:
                evaluation["matched"] = True
                evaluation["reasons"] = reasons
                matched_ids.add(candidate["id"])
                if forced:
                    forced_by_override.add(candidate["id"])
                    override_reasons[candidate["id"]] = override["reason"] if override else ""
                evaluations[(candidate["id"], sub_id)] = evaluation
            else:
                evaluation["matched"] = False
                evaluation["reasons"] = []
                evaluations[(candidate["id"], sub_id)] = evaluation

        matched_candidates = [c for c in candidates if c["id"] in matched_ids]
        at_500 = [c for c in matched_candidates if c["votes"] >= PRIMARY_MIN_VOTES]
        at_100 = [c for c in matched_candidates if c["votes"] >= FALLBACK_MIN_VOTES]
        if len(at_500) >= TOP_N:
            min_votes = PRIMARY_MIN_VOTES
            pool = at_500
        else:
            min_votes = FALLBACK_MIN_VOTES
            pool = at_100
        pool_sorted = sorted(
            pool,
            key=lambda c: _rank_key_from_values(c["weighted"], c["votes"], c["id"]),
        )
        top = pool_sorted[:TOP_N]
        movie_ids = [c["id"] for c in top]
        subgenre_entry = {
            "id": sub_id,
            "name": rule["name"],
            "count": len(movie_ids),
            "minVotes": min_votes,
            "movieIds": movie_ids,
        }
        subgenre_outputs.append(subgenre_entry)

        selected_report = []
        for rank, candidate in enumerate(top, start=1):
            selected_ranks.setdefault(candidate["id"], {})[sub_id] = rank
            evaluation = evaluations[(candidate["id"], sub_id)]
            match_info = {
                "id": candidate["id"],
                "title": candidate["title"],
                "rank": rank,
                "weighted": candidate["weighted"],
                "matchedKeywords": sorted(set(evaluation["strong"]) | set(evaluation["support"])),
                "matchedGenres": list(evaluation["genres"]),
                "matchedBy": list(evaluation["reasons"]),
            }
            if candidate["id"] in forced_by_override:
                match_info["override"] = True
                match_info["reason"] = override_reasons.get(candidate["id"], "")
            else:
                match_info["override"] = False
                match_info["reason"] = None
            selected_report.append(match_info)
            selected_match_info[(candidate["id"], sub_id)] = match_info

        report_subgenres[sub_id] = {
            "name": rule["name"],
            "definition": rule["definition"],
            "counts": {
                "votes500": len(at_500),
                "votes100": len(at_100),
            },
            "count": len(movie_ids),
            "minVotes": min_votes,
            "selected": selected_report,
        }
        subgenre_override_info[sub_id] = {
            cid: override_reasons.get(cid, "") for cid in forced_by_override
        }

    # The top 50 of every subgenre are settled above; now add the extras.
    top50_ids = set(selected_ranks.keys())
    extra_candidates = [
        c
        for c in candidates
        if c["votes"] >= PRIMARY_MIN_VOTES and c["id"] not in top50_ids
    ]
    extra_candidates.sort(key=lambda c: (-c["rawRating"], -c["votes"], c["id"]))
    extras = extra_candidates[:extra]
    atlas_ids = top50_ids | {c["id"] for c in extras}
    candidates_by_id = {c["id"]: c for c in candidates}

    # Films in the Atlas that match a subgenre outside its top 50 join it
    # after place 50, ordered by weighted score.
    for entry in subgenre_outputs:
        sub_id = entry["id"]
        top_ids = list(entry["movieIds"])
        top_id_set = set(top_ids)
        after_pool = []
        for candidate in candidates:
            cid = candidate["id"]
            if cid not in atlas_ids or cid in top_id_set:
                continue
            if evaluations[(cid, sub_id)]["matched"]:
                after_pool.append(candidate)
        after_pool.sort(
            key=lambda c: _rank_key_from_values(c["weighted"], c["votes"], c["id"])
        )
        for offset, candidate in enumerate(after_pool, start=len(top_ids) + 1):
            selected_ranks.setdefault(candidate["id"], {})[sub_id] = offset
        after_report = []
        override_info = subgenre_override_info.get(sub_id, {})
        for offset, candidate in enumerate(after_pool, start=len(top_ids) + 1):
            evaluation = evaluations[(candidate["id"], sub_id)]
            match_info = {
                "id": candidate["id"],
                "title": candidate["title"],
                "rank": offset,
                "weighted": candidate["weighted"],
                "matchedKeywords": sorted(
                    set(evaluation["strong"]) | set(evaluation["support"])
                ),
                "matchedGenres": list(evaluation["genres"]),
                "matchedBy": list(evaluation["reasons"]),
            }
            if candidate["id"] in override_info:
                match_info["override"] = True
                match_info["reason"] = override_info[candidate["id"]]
            else:
                match_info["override"] = False
                match_info["reason"] = None
            after_report.append(match_info)
        full_ids = top_ids + [c["id"] for c in after_pool]
        entry["movieIds"] = full_ids
        entry["count"] = len(full_ids)
        report_subgenres[sub_id]["count"] = len(full_ids)
        report_subgenres[sub_id]["after50"] = after_report

    # Record overrides that applied to eligible movies.
    for candidate in sorted(candidates, key=lambda c: c["id"]):
        override = overrides.get(_id_key(candidate["id"]))
        if override is not None:
            overrides_applied.append(
                {
                    "id": candidate["id"],
                    "add": list(override["add"]),
                    "remove": list(override["remove"]),
                    "reason": override["reason"],
                }
            )

    union_ids = atlas_ids
    ordered_union = sorted(
        (candidates_by_id[mid] for mid in union_ids),
        key=lambda c: _rank_key_from_values(c["weighted"], c["votes"], c["id"]),
    )
    overall_ranks = {candidate["id"]: index for index, candidate in enumerate(ordered_union, start=1)}
    rating_ordered = sorted(
        (candidates_by_id[mid] for mid in union_ids),
        key=lambda c: (-c["rawRating"], -c["votes"], c["id"]),
    )
    rating_ranks = {
        candidate["id"]: index for index, candidate in enumerate(rating_ordered, start=1)
    }

    used_fetch_times: list[datetime] = []
    movies_output: list[dict[str, Any]] = []
    for candidate in ordered_union:
        raw = candidate["raw"]
        movie_id = candidate["id"]
        directors, cast = _extract_credits(raw)
        external = raw.get("external_ids") if isinstance(raw.get("external_ids"), dict) else {}
        imdb = external.get("imdb_id")
        if imdb is None:
            imdb = raw.get("imdb_id")
        imdb_id = imdb.strip() if isinstance(imdb, str) and imdb.strip() else None
        movie_all_ranks = selected_ranks.get(movie_id, {})
        subs_in_order = [
            entry["id"] for entry in subgenre_outputs if entry["id"] in movie_all_ranks
        ]
        movie_ranks = {sub_id: movie_all_ranks[sub_id] for sub_id in subs_in_order}
        overview = raw.get("overview")
        tagline = raw.get("tagline")
        movie = {
            "id": movie_id,
            "title": candidate["title"],
            "originalTitle": candidate["originalTitle"],
            "year": candidate["year"],
            "releaseDate": candidate["releaseDate"],
            "runtime": candidate["runtime"],
            "rating": candidate["rating"],
            "votes": candidate["votes"],
            "weighted": candidate["weighted"],
            "overallRank": overall_ranks[movie_id],
            "ratingRank": rating_ranks[movie_id],
            "overview": overview if isinstance(overview, str) else "",
            "tagline": tagline if isinstance(tagline, str) else "",
            "directors": directors,
            "cast": cast,
            "poster": _clean_image(raw.get("poster_path")),
            "backdrop": _clean_image(raw.get("backdrop_path")),
            "imdbId": imdb_id,
            "subgenres": subs_in_order,
            "ranks": movie_ranks,
        }
        used_fetch_times.append(candidate["fetchedAt"])
        movies_output.append(movie)

    if used_fetch_times:
        oldest = min(used_fetch_times).astimezone(timezone.utc).replace(microsecond=0)
    else:
        oldest = generated_at.replace(microsecond=0)
    fetched_at = _iso_utc(oldest)
    refresh_by = (oldest.date() + timedelta(days=CACHE_MAX_DAYS)).isoformat()

    dataset = {
        "schema": 1,
        "fetchedAt": fetched_at,
        "refreshBy": refresh_by,
        "source": "TMDB",
        "imageBase": IMAGE_BASE,
        "ranking": {
            "m": 1000,
            "c": round(c_raw, 3),
            "formula": RANKING_FORMULA,
        },
        "added": {
            "count": len(extras),
            "minVotes": PRIMARY_MIN_VOTES,
        },
        "subgenres": subgenre_outputs,
        "movies": movies_output,
    }

    rule_keywords_union: set[str] = set()
    for rule in rules.values():
        rule_keywords_union |= rule["strong"] | rule["support"] | rule["exclude"]
    keyword_counts: Counter[str] = Counter()
    for candidate in candidates:
        for keyword in candidate["keywords"]:
            if keyword not in rule_keywords_union:
                keyword_counts[keyword] += 1
    unmatched_keywords = [
        {"keyword": keyword, "count": count}
        for keyword, count in sorted(
            keyword_counts.items(), key=lambda item: (-item[1], item[0])
        )[:300]
    ]
    no_subgenre = [
        {
            "id": candidate["id"],
            "title": candidate["title"],
            "ratingRank": rating_ranks[candidate["id"]],
            "weighted": candidate["weighted"],
        }
        for candidate in ordered_union
        if not selected_ranks.get(candidate["id"])
    ]

    report = {
        "schema": 1,
        "generatedAt": _iso_utc(generated_at),
        "considered": len(entries),
        "eligible": len(candidates),
        "skipped": {key: skipped[key] for key in sorted(skipped)},
        "ranking": {
            "m": 1000,
            "c": round(c_raw, 3),
            "eligibleWith500Votes": len(eligible_500),
        },
        "subgenres": report_subgenres,
        "added": {
            "count": len(extras),
            "requested": extra,
            "minVotes": PRIMARY_MIN_VOTES,
            "movieIds": [c["id"] for c in extras],
        },
        "noSubgenre": no_subgenre,
        "overridesApplied": overrides_applied,
        "unmatchedKeywords": unmatched_keywords,
    }
    return dataset, report


def build_movies(
    cache_dir: Path,
    rules_path: Path,
    overrides_path: Path | None = None,
    out_path: Path | None = None,
    report_path: Path | None = None,
    *,
    now: datetime | None = None,
    extra: int = DEFAULT_EXTRA,
) -> tuple[dict[str, Any], dict[str, Any]]:
    raw_rules = json_load_file(rules_path, "rules file")
    raw_overrides = None
    if overrides_path is not None and Path(overrides_path).exists():
        raw_overrides = json_load_file(overrides_path, "overrides file")
    dataset, report = build_dataset(
        cache_dir, raw_rules, raw_overrides, now=now, extra=extra
    )
    if out_path is not None:
        atomic_write_text(Path(out_path), format_dataset_json(dataset))
    if report_path is not None:
        atomic_write_text(Path(report_path), format_report_json(report))
    return dataset, report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Build data/movies.json from the TMDB cache.")
    parser.add_argument(
        "--cache",
        default=str(PROJECT_ROOT / ".cache" / "tmdb"),
        help="TMDB cache folder (default: .cache/tmdb)",
    )
    parser.add_argument(
        "--rules",
        default=str(PROJECT_ROOT / "scripts" / "subgenre_rules.json"),
        help="subgenre rules JSON (default: scripts/subgenre_rules.json)",
    )
    parser.add_argument(
        "--overrides",
        default=str(PROJECT_ROOT / "scripts" / "subgenre_overrides.json"),
        help="optional overrides JSON (default: scripts/subgenre_overrides.json)",
    )
    parser.add_argument(
        "--out",
        default=str(PROJECT_ROOT / "data" / "movies.json"),
        help="output movies JSON (default: data/movies.json)",
    )
    parser.add_argument(
        "--report",
        default=str(PROJECT_ROOT / ".cache" / "build-report.json"),
        help="build report JSON (default: .cache/build-report.json)",
    )
    parser.add_argument(
        "--extra",
        type=int,
        default=DEFAULT_EXTRA,
        help=f"number of extra films to add beyond the top-50 lists (default: {DEFAULT_EXTRA})",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    configure_stdio()
    args = build_parser().parse_args(argv)
    overrides_path: Path | None = Path(args.overrides)
    if overrides_path is not None and not overrides_path.exists():
        overrides_path = None
    try:
        dataset, report = build_movies(
            Path(args.cache),
            Path(args.rules),
            overrides_path,
            Path(args.out),
            Path(args.report),
            extra=args.extra,
        )
    except BuildError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error writing output: {exc.strerror or type(exc).__name__}", file=sys.stderr)
        return 1
    print(
        f"Built {len(dataset['movies'])} movie(s) in {len(dataset['subgenres'])} subgenre(s); "
        f"eligible candidates: {report['eligible']}; added: {dataset['added']['count']}"
    )
    for subgenre in dataset["subgenres"]:
        print(
            f"  {subgenre['id']}: {subgenre['count']} movie(s), "
            f"minVotes {subgenre['minVotes']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
