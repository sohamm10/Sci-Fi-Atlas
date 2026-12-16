"""Validate data/movies.json against the Sci-Fi Atlas data schema."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
EXPECTED_IMAGE_BASE = "https://image.tmdb.org/t/p/"
TOP_N = 50

TOP_LEVEL_KEYS = (
    "schema",
    "fetchedAt",
    "refreshBy",
    "source",
    "imageBase",
    "ranking",
    "added",
    "subgenres",
    "movies",
)
MOVIE_KEYS = (
    "id",
    "title",
    "originalTitle",
    "year",
    "releaseDate",
    "runtime",
    "rating",
    "votes",
    "weighted",
    "overallRank",
    "ratingRank",
    "overview",
    "tagline",
    "directors",
    "cast",
    "poster",
    "backdrop",
    "imdbId",
    "subgenres",
    "ranks",
)
SUBGENRE_KEYS = ("id", "name", "count", "minVotes", "movieIds")

IMAGE_PATH_RE = re.compile(r"^/[A-Za-z0-9_-]+\.(?:jpg|jpeg|png|webp)$")
IMDB_RE = re.compile(r"^tt\d{7,10}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
JWT_RE = re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{4,}")
HEX_KEY_RE = re.compile(r"(?<![0-9a-fA-F])[0-9a-fA-F]{32,}(?![0-9a-fA-F])")
BEARER_RE = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._\-]{20,}")
KEY_ASSIGN_RE = re.compile(
    r"(?i)\b(?:api[_-]?key|apikey|tmdb[_-]?key|access[_-]?token)\b\s*[:=]\s*[\"']?[A-Za-z0-9._\-]{12,}"
)
TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_-])[A-Za-z0-9_-]{24,}(?![A-Za-z0-9_-])")


# Ratings are stored to 1 decimal (+/- 0.05), so the recomputed score can differ by that much.
WEIGHTED_TOLERANCE = 0.052


def configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (AttributeError, OSError, ValueError):
                pass


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_num(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _parse_utc_iso(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    is_z = text.endswith("Z") or text.endswith("z")
    has_zero_offset = bool(re.search(r"[+-]00:00$", text))
    if not (is_z or has_zero_offset):
        return None
    candidate = text[:-1] + "+00:00" if is_z else text
    try:
        parsed = datetime.fromisoformat(candidate)
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() != timedelta(0):
        return None
    return parsed.astimezone(timezone.utc)


def _rank_key(movie: dict[str, Any]) -> tuple[float, int, int] | None:
    weighted = movie.get("weighted")
    votes = movie.get("votes")
    movie_id = movie.get("id")
    if not (_is_num(weighted) and _is_int(votes) and _is_int(movie_id)):
        return None
    return (-float(weighted), -votes, movie_id)


def _find_secret_kinds(text: str) -> list[str]:
    kinds: list[str] = []
    jwt_match = JWT_RE.search(text)
    if jwt_match:
        kinds.append("JWT")
    if HEX_KEY_RE.search(text):
        kinds.append("API key")
    if BEARER_RE.search(text):
        kinds.append("Bearer token")
    if KEY_ASSIGN_RE.search(text):
        kinds.append("API key assignment")
    if "API key" not in kinds:
        # TMDB image names are long random strings, so leave image paths out of this check.
        without_images = re.sub(r'"/[A-Za-z0-9_-]+\.(?:jpg|jpeg|png|webp)"', '""', text)
        jwt_match = JWT_RE.search(without_images)
        for match in TOKEN_RE.finditer(without_images):
            token = match.group(0)
            if jwt_match is not None and match.start() >= jwt_match.start() and match.end() <= jwt_match.end():
                continue
            if any(char.isdigit() for char in token) and any(char.isalpha() for char in token):
                kinds.append("API key")
                break
    return kinds


def validate_data(
    data: Any,
    *,
    allow_sample: bool = False,
    now: datetime | None = None,
    raw_text: str | None = None,
) -> tuple[list[str], list[str]]:
    """Return (errors, warnings) for a parsed movies.json document."""

    errors: list[str] = []
    warnings: list[str] = []
    current = now if now is not None else datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    today = current.astimezone(timezone.utc).date()

    if not isinstance(data, dict):
        errors.append("root JSON value must be an object")
        if raw_text is None:
            raw_text = json.dumps(data, ensure_ascii=False, default=str)
        for kind in _find_secret_kinds(raw_text):
            errors.append(f"file contains something that looks like a {kind}")
        return errors, warnings

    for key in TOP_LEVEL_KEYS:
        if key not in data:
            errors.append(f"missing top-level key: {key}")

    if data.get("schema") != 1 or not _is_int(data.get("schema")):
        errors.append("schema must be the integer 1")

    if "sample" in data:
        if not isinstance(data.get("sample"), bool):
            errors.append("sample must be a boolean when present")
        elif data.get("sample") is True and not allow_sample:
            errors.append(
                "file has sample: true (invented sample data is not allowed without --allow-sample)"
            )

    fetched_at = _parse_utc_iso(data.get("fetchedAt"))
    if fetched_at is None:
        errors.append("fetchedAt must be an ISO 8601 UTC timestamp (e.g. 2026-01-01T00:00:00Z)")

    refresh_date: date | None = None
    refresh_raw = data.get("refreshBy")
    if not isinstance(refresh_raw, str) or not DATE_RE.match(refresh_raw):
        errors.append("refreshBy must be a YYYY-MM-DD date string")
    else:
        try:
            refresh_date = date.fromisoformat(refresh_raw)
        except ValueError:
            errors.append("refreshBy is not a valid calendar date")
    if refresh_date is not None:
        if refresh_date < today:
            errors.append(f"refreshBy {refresh_raw} is in the past")
        if fetched_at is not None:
            delta_days = (refresh_date - fetched_at.date()).days
            if delta_days < 0 or delta_days > 183:
                errors.append(
                    f"refreshBy must be within 183 days of fetchedAt (got {delta_days} days)"
                )

    if data.get("source") != "TMDB":
        errors.append("source must be \"TMDB\"")

    image_base = data.get("imageBase")
    if not isinstance(image_base, str) or not image_base:
        errors.append("imageBase must be a non-empty string")
    elif not allow_sample and image_base != EXPECTED_IMAGE_BASE:
        errors.append(f"imageBase must be {EXPECTED_IMAGE_BASE!r}")

    ranking = data.get("ranking")
    m_value: float | None = None
    c_value: float | None = None
    if not isinstance(ranking, dict):
        errors.append("ranking must be an object")
    else:
        for key in ("m", "c", "formula"):
            if key not in ranking:
                errors.append(f"ranking is missing key: {key}")
        m_raw = ranking.get("m")
        if not _is_num(m_raw) or abs(float(m_raw) - 1000.0) > 1e-9:
            errors.append("ranking.m must be the number 1000")
        else:
            m_value = float(m_raw)
        c_raw = ranking.get("c")
        if not _is_num(c_raw) or not (0.0 <= float(c_raw) <= 10.0):
            errors.append("ranking.c must be a number between 0 and 10")
        else:
            c_value = float(c_raw)
        formula = ranking.get("formula")
        if not isinstance(formula, str) or not formula.strip():
            errors.append("ranking.formula must be a non-empty string")

    added = data.get("added")
    added_count: int | None = None
    if not isinstance(added, dict):
        errors.append("added must be an object")
    else:
        for key in ("count", "minVotes"):
            if key not in added:
                errors.append(f"added is missing key: {key}")
        count_raw = added.get("count")
        if not _is_int(count_raw) or count_raw < 0:
            errors.append("added.count must be a non-negative integer")
        else:
            added_count = count_raw
        added_min_votes = added.get("minVotes")
        if not _is_int(added_min_votes) or added_min_votes != 500:
            errors.append("added.minVotes must be the integer 500")

    # ---- movies ---------------------------------------------------------
    movies_raw = data.get("movies")
    if not isinstance(movies_raw, list):
        errors.append("movies must be a list")
        movies_raw = []
    movie_map: dict[int, dict[str, Any]] = {}
    title_year_seen: dict[tuple[str, int], int] = {}

    for index, movie in enumerate(movies_raw):
        if not isinstance(movie, dict):
            errors.append(f"movies[{index}] must be an object")
            continue
        movie_id = movie.get("id")
        if not _is_int(movie_id):
            label = f"movies[{index}]"
            errors.append(f"{label}: id must be an integer")
        else:
            label = f"movie {movie_id}"
            if movie_id in movie_map:
                errors.append(f"duplicate movie id {movie_id}")
            else:
                movie_map[movie_id] = movie
        for key in MOVIE_KEYS:
            if key not in movie:
                errors.append(f"{label}: missing required field '{key}'")

        title = movie.get("title")
        if "title" in movie and not isinstance(title, str):
            errors.append(f"{label}: title must be a string")
        original_title = movie.get("originalTitle")
        if "originalTitle" in movie and not isinstance(original_title, str):
            errors.append(f"{label}: originalTitle must be a string")

        year = movie.get("year")
        if "year" in movie:
            if not _is_int(year):
                errors.append(f"{label}: year must be an integer")
            elif year <= 0:
                errors.append(f"{label}: year must be positive")

        release_date = movie.get("releaseDate")
        if "releaseDate" in movie:
            parsed_date = None
            if not isinstance(release_date, str) or not DATE_RE.match(release_date):
                errors.append(f"{label}: releaseDate must be a YYYY-MM-DD date string")
            else:
                try:
                    parsed_date = date.fromisoformat(release_date)
                except ValueError:
                    errors.append(f"{label}: releaseDate is not a valid calendar date")
            if (
                parsed_date is not None
                and _is_int(year)
                and parsed_date.year != year
            ):
                errors.append(
                    f"{label}: releaseDate year {parsed_date.year} does not match year {year}"
                )

        runtime = movie.get("runtime")
        if "runtime" in movie:
            if not _is_int(runtime):
                errors.append(f"{label}: runtime must be an integer number of minutes")
            elif runtime < 40:
                errors.append(f"{label}: runtime must be at least 40 minutes (got {runtime})")

        rating = movie.get("rating")
        if "rating" in movie:
            if not _is_num(rating):
                errors.append(f"{label}: rating is missing or not a number")
            elif not (0.0 <= float(rating) <= 10.0):
                errors.append(f"{label}: rating {rating} is out of range 0-10")
            elif abs(float(rating) - round(float(rating), 1)) > 1e-6:
                errors.append(f"{label}: rating must be rounded to 1 decimal")

        votes = movie.get("votes")
        if "votes" in movie:
            if not _is_int(votes):
                errors.append(f"{label}: votes must be an integer")
            elif votes < 0:
                errors.append(f"{label}: votes must not be negative")

        weighted = movie.get("weighted")
        if "weighted" in movie:
            if not _is_num(weighted):
                errors.append(f"{label}: weighted must be a number")
            else:
                if not (0.0 <= float(weighted) <= 10.0):
                    errors.append(f"{label}: weighted {weighted} is out of range 0-10")
                if abs(float(weighted) - round(float(weighted), 3)) > 1e-6:
                    errors.append(f"{label}: weighted must be rounded to 3 decimals")

        if (
            _is_num(rating)
            and _is_int(votes)
            and _is_num(weighted)
            and m_value is not None
            and c_value is not None
        ):
            expected_weighted = (
                votes * float(rating) + m_value * c_value
            ) / (votes + m_value)
            if abs(float(weighted) - expected_weighted) > WEIGHTED_TOLERANCE:
                errors.append(
                    f"{label}: weighted {weighted} does not recompute from rating/votes/m/c "
                    f"(expected {expected_weighted:.4f} +/- {WEIGHTED_TOLERANCE})"
                )

        overall_rank = movie.get("overallRank")
        if "overallRank" in movie:
            if not _is_int(overall_rank) or overall_rank < 1:
                errors.append(f"{label}: overallRank must be a positive integer")

        rating_rank = movie.get("ratingRank")
        if "ratingRank" in movie:
            if not _is_int(rating_rank) or rating_rank < 1:
                errors.append(f"{label}: ratingRank must be a positive integer")

        for text_key in ("overview", "tagline"):
            if text_key in movie and not isinstance(movie.get(text_key), str):
                errors.append(f"{label}: {text_key} must be a string")

        directors = movie.get("directors")
        if "directors" in movie:
            if not isinstance(directors, list) or not all(
                isinstance(item, str) for item in directors
            ):
                errors.append(f"{label}: directors must be a list of strings")

        cast = movie.get("cast")
        if "cast" in movie:
            if not isinstance(cast, list):
                errors.append(f"{label}: cast must be a list")
            else:
                if len(cast) > 8:
                    errors.append(f"{label}: cast must contain at most 8 entries")
                for cast_index, person in enumerate(cast):
                    if not isinstance(person, dict):
                        errors.append(f"{label}: cast[{cast_index}] must be an object")
                        continue
                    if "name" not in person or not isinstance(person.get("name"), str):
                        errors.append(f"{label}: cast[{cast_index}].name must be a string")
                    if "character" not in person or not isinstance(
                        person.get("character"), str
                    ):
                        errors.append(
                            f"{label}: cast[{cast_index}].character must be a string"
                        )

        for image_key in ("poster", "backdrop"):
            if image_key in movie:
                image_value = movie.get(image_key)
                if image_value is not None and (
                    not isinstance(image_value, str)
                    or not IMAGE_PATH_RE.match(image_value)
                ):
                    errors.append(
                        f"{label}: {image_key} must be null or a TMDB image path like /x.jpg"
                    )

        if "imdbId" in movie:
            imdb_value = movie.get("imdbId")
            if imdb_value is not None and (
                not isinstance(imdb_value, str) or not IMDB_RE.match(imdb_value)
            ):
                errors.append(f"{label}: imdbId must be null or an id like tt0000000")

        movie_subgenres = movie.get("subgenres")
        valid_subgenre_list = False
        if "subgenres" in movie:
            if not isinstance(movie_subgenres, list) or not all(
                isinstance(item, str) for item in movie_subgenres
            ):
                errors.append(f"{label}: subgenres must be a list of strings")
            else:
                valid_subgenre_list = True
                if len(set(movie_subgenres)) != len(movie_subgenres):
                    errors.append(f"{label}: subgenres contains duplicate ids")

        movie_ranks = movie.get("ranks")
        if "ranks" in movie:
            if not isinstance(movie_ranks, dict):
                errors.append(f"{label}: ranks must be an object")
            else:
                for rank_key_name, rank_value in movie_ranks.items():
                    if not isinstance(rank_key_name, str):
                        errors.append(f"{label}: ranks keys must be strings")
                    if not _is_int(rank_value) or rank_value < 1:
                        errors.append(
                            f"{label}: ranks[{rank_key_name!r}] must be a positive integer"
                        )
                if valid_subgenre_list:
                    sub_set = set(movie_subgenres)
                    rank_set = set(movie_ranks.keys())
                    if sub_set - rank_set:
                        errors.append(
                            f"{label}: subgenres missing from ranks: "
                            f"{sorted(sub_set - rank_set)}"
                        )
                    if rank_set - sub_set:
                        errors.append(
                            f"{label}: ranks has entries not in subgenres: "
                            f"{sorted(rank_set - sub_set)}"
                        )
                if valid_subgenre_list and bool(movie_subgenres) != bool(movie_ranks):
                    errors.append(
                        f"{label}: subgenres and ranks must both be empty or both be non-empty"
                    )

        if (
            _is_int(movie_id)
            and isinstance(title, str)
            and _is_int(year)
        ):
            duplicate_key = (title.strip().casefold(), year)
            if duplicate_key in title_year_seen:
                warnings.append(
                    f"duplicate title+year: {title!r} ({year}) (movies "
                    f"{title_year_seen[duplicate_key]} and {movie_id})"
                )
            else:
                title_year_seen[duplicate_key] = movie_id

    # ---- subgenres ------------------------------------------------------
    subgenres_raw = data.get("subgenres")
    if not isinstance(subgenres_raw, list):
        errors.append("subgenres must be a list")
        subgenres_raw = []
    subgenre_map: dict[str, dict[str, Any]] = {}
    top50_ids: set[int] = set()

    for index, subgenre in enumerate(subgenres_raw):
        if not isinstance(subgenre, dict):
            errors.append(f"subgenres[{index}] must be an object")
            continue
        sub_id = subgenre.get("id")
        if not isinstance(sub_id, str) or not sub_id.strip():
            label = f"subgenres[{index}]"
            errors.append(f"{label}: id must be a non-empty string")
        else:
            label = f"subgenre {sub_id!r}"
            if sub_id in subgenre_map:
                errors.append(f"duplicate subgenre id {sub_id!r}")
            else:
                subgenre_map[sub_id] = subgenre
        for key in SUBGENRE_KEYS:
            if key not in subgenre:
                errors.append(f"{label}: missing required field '{key}'")

        name = subgenre.get("name")
        if "name" in subgenre and (not isinstance(name, str) or not name.strip()):
            errors.append(f"{label}: name must be a non-empty string")

        count = subgenre.get("count")
        count_valid = _is_int(count)
        if "count" in subgenre and not count_valid:
            errors.append(f"{label}: count must be an integer")
        elif count_valid and count < 0:
            errors.append(f"{label}: count must not be negative")

        min_votes = subgenre.get("minVotes")
        min_votes_valid = _is_int(min_votes) and min_votes in (500, 100)
        if "minVotes" in subgenre and not min_votes_valid:
            errors.append(f"{label}: minVotes must be 500 or 100")

        movie_ids = subgenre.get("movieIds")
        if "movieIds" in subgenre and not isinstance(movie_ids, list):
            errors.append(f"{label}: movieIds must be a list")
            movie_ids = None
        elif not isinstance(movie_ids, list):
            movie_ids = []
        if isinstance(movie_ids, list):
            for item in movie_ids:
                if not _is_int(item):
                    errors.append(f"{label}: movieIds must contain only integers")
            if len(set(movie_ids)) != len(movie_ids):
                errors.append(f"{label}: movieIds contains duplicate ids")
            if count_valid and count != len(movie_ids):
                errors.append(
                    f"{label}: count {count} does not match movieIds length {len(movie_ids)}"
                )
            real_count = len(movie_ids)
            if real_count < 50:
                warnings.append(f"{label} has only {real_count} movie(s) (<50)")
            for position, movie_id in enumerate(movie_ids, start=1):
                if not _is_int(movie_id):
                    continue
                if position <= TOP_N:
                    top50_ids.add(movie_id)
                movie = movie_map.get(movie_id)
                if movie is None:
                    errors.append(f"{label}: references missing movie id {movie_id}")
                    continue
                if min_votes_valid and position <= TOP_N:
                    movie_votes = movie.get("votes")
                    if _is_int(movie_votes) and movie_votes < min_votes:
                        errors.append(
                            f"{label}: movie {movie_id} has votes {movie_votes} below minVotes {min_votes}"
                        )
                movie_subgenres = movie.get("subgenres")
                if isinstance(movie_subgenres, list):
                    if sub_id not in movie_subgenres:
                        errors.append(
                            f"{label}: movie {movie_id} is in movieIds but not in its subgenres"
                        )
                movie_ranks = movie.get("ranks")
                if isinstance(movie_ranks, dict):
                    stored_rank = movie_ranks.get(sub_id)
                    if stored_rank is None:
                        errors.append(
                            f"{label}: movie {movie_id} is in movieIds but ranks has no {sub_id!r}"
                        )
                    elif _is_int(stored_rank) and stored_rank != position:
                        errors.append(
                            f"{label}: movie {movie_id} rank {stored_rank} does not match list position {position}"
                        )
            # Sorted check: weighted desc, votes desc, id asc, separately
            # within places 1-50 and within places 51+.
            segments = [(movie_ids[:TOP_N], "places 1-50")]
            if len(movie_ids) > TOP_N:
                segments.append((movie_ids[TOP_N:], "places 51+"))
            for segment_ids, segment_label in segments:
                sort_keys = []
                all_keys_ok = True
                for movie_id in segment_ids:
                    if not _is_int(movie_id):
                        all_keys_ok = False
                        break
                    movie = movie_map.get(movie_id)
                    if movie is None:
                        continue
                    key = _rank_key(movie)
                    if key is None:
                        all_keys_ok = False
                        break
                    sort_keys.append(key)
                if all_keys_ok and any(
                    sort_keys[i] > sort_keys[i + 1] for i in range(len(sort_keys) - 1)
                ):
                    errors.append(
                        f"{label}: movieIds is not sorted by weighted desc, votes desc, "
                        f"id asc ({segment_label})"
                    )

    # ---- subgenres <-> movie ranks/membership both ways -----------------
    for movie_id, movie in movie_map.items():
        movie_subgenres = movie.get("subgenres")
        if not isinstance(movie_subgenres, list):
            continue
        for sub_id in movie_subgenres:
            if not isinstance(sub_id, str):
                continue
            subgenre = subgenre_map.get(sub_id)
            if subgenre is None:
                errors.append(f"movie {movie_id}: unknown subgenre {sub_id!r}")
                continue
            movie_ids = subgenre.get("movieIds")
            if isinstance(movie_ids, list) and movie_id not in movie_ids:
                errors.append(
                    f"movie {movie_id}: lists subgenre {sub_id!r} but is not in its movieIds"
                )

    # ---- added.count ----------------------------------------------------
    if added_count is not None:
        expected_added = sum(1 for movie_id in movie_map if movie_id not in top50_ids)
        if added_count != expected_added:
            errors.append(
                f"added.count {added_count} does not match {expected_added} film(s) "
                "outside the top-50 lists"
            )

    # ---- overallRank 1..n, no gaps, order matches ranking rule ----------
    ranked_movies: list[tuple[int, dict[str, Any]]] = []
    for movie in movies_raw:
        if not isinstance(movie, dict):
            continue
        rank = movie.get("overallRank")
        if _is_int(rank):
            ranked_movies.append((rank, movie))
    if ranked_movies:
        rank_values = [rank for rank, _ in ranked_movies]
        expected_count = len(movies_raw)
        if len(set(rank_values)) != len(rank_values):
            errors.append("overallRank contains duplicate values")
        if set(rank_values) != set(range(1, expected_count + 1)):
            errors.append(
                f"overallRank must be 1..{expected_count} with no gaps (got "
                f"{min(rank_values)}..{max(rank_values)})"
            )
        ordered = sorted(ranked_movies, key=lambda item: item[0])
        order_keys = [_rank_key(movie) for _, movie in ordered]
        if all(key is not None for key in order_keys):
            if any(
                order_keys[i] > order_keys[i + 1]
                for i in range(len(order_keys) - 1)
            ):
                errors.append(
                    "overallRank order does not match weighted desc, votes desc, id asc"
                )

    # ---- ratingRank 1..n, no gaps, displayed rating non-increasing ------
    rating_ranked_movies: list[tuple[int, dict[str, Any]]] = []
    for movie in movies_raw:
        if not isinstance(movie, dict):
            continue
        rank = movie.get("ratingRank")
        if _is_int(rank):
            rating_ranked_movies.append((rank, movie))
    if rating_ranked_movies:
        rating_rank_values = [rank for rank, _ in rating_ranked_movies]
        expected_count = len(movies_raw)
        if len(set(rating_rank_values)) != len(rating_rank_values):
            errors.append("ratingRank contains duplicate values")
        if set(rating_rank_values) != set(range(1, expected_count + 1)):
            errors.append(
                f"ratingRank must be 1..{expected_count} with no gaps (got "
                f"{min(rating_rank_values)}..{max(rating_rank_values)})"
            )
        ordered_by_rating = sorted(rating_ranked_movies, key=lambda item: item[0])
        for (_, previous), (_, current) in zip(
            ordered_by_rating, ordered_by_rating[1:]
        ):
            previous_rating = previous.get("rating")
            current_rating = current.get("rating")
            if (
                _is_num(previous_rating)
                and _is_num(current_rating)
                and float(current_rating) > float(previous_rating) + 1e-9
            ):
                errors.append(
                    "ratingRank order does not match non-increasing displayed rating"
                )
                break

    # ---- secret-looking strings ----------------------------------------
    scan_text = raw_text
    if scan_text is None:
        try:
            scan_text = json.dumps(data, ensure_ascii=False, default=str)
        except Exception:
            scan_text = str(data)
    for kind in _find_secret_kinds(scan_text):
        errors.append(f"file contains something that looks like a {kind}")

    return errors, warnings


def validate_file(
    path: Path,
    *,
    allow_sample: bool = False,
    now: datetime | None = None,
) -> tuple[Any, list[str], list[str]]:
    raw_text = Path(path).read_text(encoding="utf-8")
    data = json.loads(raw_text)
    errors, warnings = validate_data(
        data, allow_sample=allow_sample, now=now, raw_text=raw_text
    )
    return data, errors, warnings


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Validate a Sci-Fi Atlas movies.json file.")
    parser.add_argument(
        "path",
        nargs="?",
        default=str(PROJECT_ROOT / "data" / "movies.json"),
        help="path to movies.json (default: data/movies.json)",
    )
    parser.add_argument(
        "--allow-sample",
        action="store_true",
        help="allow files marked with sample: true",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    configure_stdio()
    args = build_parser().parse_args(argv)
    path = Path(args.path)
    try:
        raw_text = path.read_text(encoding="utf-8")
    except OSError as exc:
        print(f"Error: could not read {path}: {exc.strerror or type(exc).__name__}", file=sys.stderr)
        return 1
    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        print(
            f"Error: invalid JSON in {path} at line {exc.lineno} column {exc.colno}: {exc.msg}",
            file=sys.stderr,
        )
        return 1
    errors, warnings = validate_data(
        data, allow_sample=args.allow_sample, raw_text=raw_text
    )

    no_subgenre_count = 0
    if isinstance(data, dict) and isinstance(data.get("movies"), list):
        print(f"Total: {len(data['movies'])} film(s)")
        for movie in data["movies"]:
            if (
                isinstance(movie, dict)
                and isinstance(movie.get("subgenres"), list)
                and not movie["subgenres"]
            ):
                no_subgenre_count += 1
    else:
        print("Total: unavailable")

    if isinstance(data, dict) and isinstance(data.get("subgenres"), list):
        for subgenre in data["subgenres"]:
            if not isinstance(subgenre, dict):
                continue
            sub_id = subgenre.get("id")
            movie_ids = subgenre.get("movieIds")
            if isinstance(movie_ids, list):
                real_count = len(movie_ids)
            else:
                real_count = subgenre.get("count")
            min_votes = subgenre.get("minVotes")
            line = f"{sub_id}: {real_count} movie(s) (minVotes={min_votes})"
            if isinstance(real_count, int) and real_count < 50:
                line += " [UNDER 50]"
            print(line)
    else:
        print("subgenres: unavailable")
    print(f"Films with no subgenre: {no_subgenre_count}")

    for warning in warnings:
        print(f"WARNING: {warning}")
    for error in errors:
        print(f"ERROR: {error}", file=sys.stderr)

    if errors:
        print(f"Validation failed: {len(errors)} error(s), {len(warnings)} warning(s)")
        return 1
    print(f"Validation passed: 0 errors, {len(warnings)} warning(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
