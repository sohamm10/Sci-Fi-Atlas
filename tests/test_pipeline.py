"""Offline tests for the Sci-Fi Atlas data pipeline.

Every test uses invented fixtures in temporary folders.  The network is always
mocked; no real .env, .cache or data files are touched.
"""

from __future__ import annotations

import contextlib
import copy
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import urllib.error
import urllib.parse
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = PROJECT_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import build_movies  # noqa: E402
import compare_ratings  # noqa: E402
import fetch_tmdb  # noqa: E402
import tmdb_client  # noqa: E402
import validate_data  # noqa: E402


DEFAULT_RULES = {
    "space-opera": {
        "definition": "Space opera adventures.",
        "strong": ["space opera"],
        "support": ["alien", "empire"],
        "exclude": ["parody"],
        "genres": [],
    },
    "cyberpunk": {
        "definition": "High tech, low life.",
        "strong": ["cyberpunk"],
        "support": ["hacker", "megacorp"],
        "exclude": ["fantasy"],
        "genres": [],
    },
    "time-travel": {
        "definition": "Travel through time.",
        "strong": ["time travel"],
        "support": ["time loop", "paradox"],
        "exclude": ["documentary"],
        "genres": [],
    },
}


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload
        self.closed = False

    def read(self):
        return json.dumps(self.payload, ensure_ascii=False).encode("utf-8")

    def close(self):
        self.closed = True


def raw_movie(
    movie_id,
    title="Test Movie",
    *,
    rating=7.0,
    votes=1000,
    keywords=None,
    genres=None,
    release_date="2020-01-01",
    runtime=100,
    status="Released",
    adult=False,
    poster="/p.jpg",
    backdrop="/b.jpg",
    overview="A plot.",
    tagline="A tagline.",
    imdb_id="tt1234567",
    directors=("Director One",),
    cast=None,
):
    if keywords is None:
        keywords = []
    if genres is None:
        genres = []
    if cast is None:
        cast = [
            {"name": "Actor One", "character": "Hero", "order": 0},
            {"name": "Actor Two", "character": "Sidekick", "order": 1},
        ]
    return {
        "id": movie_id,
        "title": title,
        "original_title": title,
        "release_date": release_date,
        "runtime": runtime,
        "status": status,
        "adult": adult,
        "vote_average": rating,
        "vote_count": votes,
        "overview": overview,
        "tagline": tagline,
        "poster_path": poster,
        "backdrop_path": backdrop,
        "genres": [{"id": g, "name": f"Genre {g}"} for g in genres],
        "keywords": {
            "keywords": [{"id": i + 1, "name": keyword} for i, keyword in enumerate(keywords)]
        },
        "credits": {
            "crew": [{"name": name, "job": "Director"} for name in directors]
            + [{"name": "Producer Person", "job": "Producer"}],
            "cast": cast,
        },
        "external_ids": {"imdb_id": imdb_id},
    }


def iso_utc(dt):
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class TempCase(unittest.TestCase):
    def setUp(self):
        # Create the folder directly instead of using tempfile.mkdtemp so it
        # inherits normal permissions on Windows.
        self.tmp = Path(tempfile.gettempdir()) / f"sfa-test-{uuid.uuid4().hex}"
        self.tmp.mkdir(parents=True, exist_ok=False)
        self.addCleanup(lambda: shutil.rmtree(self.tmp, ignore_errors=True))
        self.now = datetime.now(timezone.utc).replace(microsecond=0)

    def write_json(self, path, data):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        return path

    def write_cache(self, movies, fetch_times=None, name="cache"):
        cache = self.tmp / name
        movies_dir = cache / "movies"
        movies_dir.mkdir(parents=True, exist_ok=True)
        default_time = iso_utc(self.now - timedelta(days=2))
        times = {}
        for movie in movies:
            self.write_json(movies_dir / f"{movie['id']}.json", movie)
            if fetch_times is None:
                times[str(movie["id"])] = default_time
            elif isinstance(fetch_times, str):
                times[str(movie["id"])] = fetch_times
            else:
                times[str(movie["id"])] = fetch_times.get(
                    movie["id"], fetch_times.get(str(movie["id"]), default_time)
                )
        index = {
            "schema": 1,
            "updatedAt": iso_utc(self.now),
            "ids": [movie["id"] for movie in movies],
            "fetchedAt": times,
        }
        self.write_json(cache / "index.json", index)
        return cache

    def run_build(
        self,
        movies,
        rules=None,
        overrides=None,
        *,
        fetch_times=None,
        write_outputs=True,
        name="build",
    ):
        rules = DEFAULT_RULES if rules is None else rules
        cache = self.write_cache(movies, fetch_times, name=f"{name}-cache")
        rules_path = self.write_json(self.tmp / f"{name}-rules.json", rules)
        overrides_path = None
        if overrides is not None:
            overrides_path = self.write_json(
                self.tmp / f"{name}-overrides.json", overrides
            )
        out_path = self.tmp / f"{name}-movies.json"
        report_path = self.tmp / f"{name}-report.json"
        dataset, report = build_movies.build_movies(
            cache,
            rules_path,
            overrides_path,
            out_path if write_outputs else None,
            report_path if write_outputs else None,
        )
        return dataset, report, out_path, report_path


# ---------------------------------------------------------------------------
# tmdb_client tests
# ---------------------------------------------------------------------------


class TmdbClientTests(TempCase):
    def test_v3_key_uses_query_parameter(self):
        sleeps = []
        client = tmdb_client.TMDBClient(
            api_key="0123456789abcdef0123456789abcdef",
            sleep_fn=sleeps.append,
            rate_limit=1000,
        )
        captured = {}

        def fake_urlopen(request, timeout=None):
            captured["request"] = request
            captured["timeout"] = timeout
            return FakeResponse({"ok": True})

        with mock.patch("tmdb_client.urllib.request.urlopen", side_effect=fake_urlopen):
            result = client.get("/movie/42", {"language": "en-US"})
        self.assertEqual(result, {"ok": True})
        request = captured["request"]
        parsed = urllib.parse.urlsplit(request.full_url)
        query = urllib.parse.parse_qs(parsed.query)
        self.assertEqual(parsed.path, "/3/movie/42")
        self.assertEqual(query["api_key"], ["0123456789abcdef0123456789abcdef"])
        self.assertEqual(query["language"], ["en-US"])
        self.assertIsNone(request.get_header("Authorization"))
        self.assertEqual(captured["timeout"], tmdb_client.DEFAULT_TIMEOUT)
        self.assertNotIn("0123456789abcdef0123456789abcdef", repr(client))

    def test_v4_token_uses_bearer_header(self):
        token = "v4-fake-token-" + "x" * 80
        client = tmdb_client.TMDBClient(api_key=token, sleep_fn=lambda _: None, rate_limit=1000)
        captured = {}

        def fake_urlopen(request, timeout=None):
            captured["request"] = request
            return FakeResponse({"ok": True})

        with mock.patch("tmdb_client.urllib.request.urlopen", side_effect=fake_urlopen):
            client.get("/movie/7")
        request = captured["request"]
        self.assertNotIn(token, request.full_url)
        self.assertEqual(request.get_header("Authorization"), f"Bearer {token}")
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(request.full_url).query)
        self.assertNotIn("api_key", query)
        self.assertNotIn(token, repr(client))

    def test_key_from_environment_or_temp_env_file(self):
        env_key = "env-key-0123456789abcdef01234567"
        file_key = "file-key-fedcba9876543210fedcba98"
        env_path = self.tmp / "fixture.env"
        env_path.write_text(f'TMDB_API_KEY="{file_key}"\n', encoding="utf-8")
        clean_env = dict(os.environ)
        clean_env.pop("TMDB_API_KEY", None)
        with mock.patch.dict(os.environ, clean_env, clear=True):
            self.assertEqual(tmdb_client.load_api_key(env_path), file_key)
            with mock.patch.dict(os.environ, {"TMDB_API_KEY": env_key}):
                self.assertEqual(tmdb_client.load_api_key(env_path), env_key)
        with mock.patch.dict(os.environ, clean_env, clear=True):
            with self.assertRaises(tmdb_client.TMDBConfigError):
                tmdb_client.load_api_key(self.tmp / "missing.env")

    def test_fake_key_never_leaks_in_errors(self):
        fake_key = "0123456789abcdef0123456789abcdef"
        client = tmdb_client.TMDBClient(
            api_key=fake_key, max_retries=0, sleep_fn=lambda _: None, rate_limit=1000
        )
        leaky_url = f"https://api.themoviedb.org/3/movie/1?api_key={fake_key}&language=en-US"
        http_error = urllib.error.HTTPError(
            leaky_url, 404, "Not Found", {"Retry-After": "0"}, None
        )
        with mock.patch("tmdb_client.urllib.request.urlopen", side_effect=http_error):
            with self.assertRaises(tmdb_client.TMDBError) as caught:
                client.get("/movie/1", {"language": "en-US"})
        message = str(caught.exception)
        self.assertNotIn(fake_key, message)
        self.assertIn("/movie/1", message)
        self.assertIsNone(caught.exception.__cause__)
        self.assertTrue(caught.exception.__suppress_context__)

        url_error = urllib.error.URLError(f"failed connecting to {leaky_url}")
        with mock.patch("tmdb_client.urllib.request.urlopen", side_effect=url_error):
            with self.assertRaises(tmdb_client.TMDBError) as caught_network:
                client.get("/movie/1", {"language": "en-US"})
        self.assertNotIn(fake_key, str(caught_network.exception))
        self.assertIsNone(caught_network.exception.__cause__)

        token = "v4-token-" + "z" * 80
        bearer_client = tmdb_client.TMDBClient(api_key=token, max_retries=0, rate_limit=1000)
        with mock.patch(
            "tmdb_client.urllib.request.urlopen",
            side_effect=urllib.error.URLError(f"failed with Bearer {token}"),
        ):
            with self.assertRaises(tmdb_client.TMDBError) as caught_bearer:
                bearer_client.get("/movie/1")
        self.assertNotIn(token, str(caught_bearer.exception))

    def test_429_honours_retry_after_and_5xx_backs_off(self):
        sleeps = []
        client = tmdb_client.TMDBClient(
            api_key="a" * 32,
            max_retries=3,
            sleep_fn=sleeps.append,
            rate_limit=1_000_000_000,
        )
        too_many = urllib.error.HTTPError(
            "https://api.themoviedb.org/3/movie/1?api_key=" + "a" * 32,
            429,
            "Too Many Requests",
            {"Retry-After": "1.5"},
            None,
        )
        with mock.patch(
            "tmdb_client.urllib.request.urlopen",
            side_effect=[too_many, FakeResponse({"id": 1})],
        ) as mocked:
            result = client.get("/movie/1")
        self.assertEqual(result, {"id": 1})
        self.assertEqual(mocked.call_count, 2)
        self.assertEqual([delay for delay in sleeps if delay > 0.01], [1.5])

        sleeps.clear()
        unavailable = urllib.error.HTTPError(
            "https://api.themoviedb.org/3/movie/1?api_key=" + "a" * 32,
            503,
            "Unavailable",
            {},
            None,
        )
        with mock.patch(
            "tmdb_client.urllib.request.urlopen",
            side_effect=[unavailable, FakeResponse({"id": 1})],
        ) as mocked:
            self.assertEqual(client.get("/movie/1"), {"id": 1})
        self.assertEqual(mocked.call_count, 2)
        self.assertEqual(
            [delay for delay in sleeps if delay > 0.01], [tmdb_client.BACKOFF_BASE]
        )

        sleeps.clear()
        network = urllib.error.URLError("temporary network failure")
        with mock.patch(
            "tmdb_client.urllib.request.urlopen",
            side_effect=[network, FakeResponse({"id": 1})],
        ):
            self.assertEqual(client.get("/movie/1"), {"id": 1})
        self.assertEqual(
            [delay for delay in sleeps if delay > 0.01], [tmdb_client.BACKOFF_BASE]
        )


# ---------------------------------------------------------------------------
# fetch_tmdb tests
# ---------------------------------------------------------------------------


class Router:
    def __init__(self, pages, details, detail_errors=None):
        self.pages = pages
        self.details = details
        self.detail_errors = detail_errors or {}
        self.urls = []
        self.detail_ids = []

    def __call__(self, request, timeout=None):
        url = request.full_url if hasattr(request, "full_url") else str(request)
        self.urls.append(url)
        parsed = urllib.parse.urlsplit(url)
        query = urllib.parse.parse_qs(parsed.query)
        if parsed.path.endswith("/discover/movie"):
            page = int(query.get("page", ["1"])[0])
            return FakeResponse(self.pages.get(page, {"page": page, "total_pages": 1, "results": []}))
        if "/movie/" in parsed.path:
            movie_id = int(parsed.path.rsplit("/", 1)[-1])
            self.detail_ids.append(movie_id)
            if movie_id in self.detail_errors:
                raise self.detail_errors[movie_id]
            return FakeResponse(self.details[movie_id])
        raise AssertionError(f"Unexpected URL: {url}")


class FetchTests(TempCase):
    def test_discover_all_pages_dedupe_and_trim_cache(self):
        pages = {
            1: {"page": 1, "total_pages": 3, "results": [{"id": 1}, {"id": 2}, {"id": 1}]},
            2: {"page": 2, "total_pages": 3, "results": [{"id": 3}, {"id": 2}]},
            3: {"page": 3, "total_pages": 3, "results": [{"id": 4}]},
        }
        details = {
            movie_id: raw_movie(movie_id, f"Film {movie_id}")
            for movie_id in (1, 2, 3, 4)
        }
        details[1]["title"] = "原始标题"
        details[1]["popularity"] = 999.0
        router = Router(pages, details)
        fake_key = "0123456789abcdef0123456789abcdef"
        client = tmdb_client.TMDBClient(api_key=fake_key, rate_limit=1000, sleep_fn=lambda _: None)
        out = io.StringIO()
        with mock.patch("tmdb_client.urllib.request.urlopen", side_effect=router):
            summary = fetch_tmdb.fetch_movies(
                self.tmp / "cache", client, max_age_days=7, workers=2, out=out
            )
        self.assertEqual(summary["discovered"], 4)
        self.assertEqual(summary["fetched"], 4)
        self.assertEqual(summary["failed"], 0)
        self.assertEqual(sorted(router.detail_ids), [1, 2, 3, 4])
        cache = self.tmp / "cache"
        for movie_id in (1, 2, 3, 4):
            self.assertTrue((cache / "movies" / f"{movie_id}.json").is_file())
        stored = json.loads((cache / "movies" / "1.json").read_text(encoding="utf-8"))
        self.assertEqual(stored["title"], "原始标题")
        self.assertNotIn("popularity", stored)
        self.assertEqual(stored["credits"]["cast"][0]["name"], "Actor One")
        index = json.loads((cache / "index.json").read_text(encoding="utf-8"))
        self.assertEqual(index["ids"], [1, 2, 3, 4])
        self.assertEqual(set(index["fetchedAt"].keys()), {"1", "2", "3", "4"})
        self.assertIn("Discovering", out.getvalue())
        self.assertIn("Summary:", out.getvalue())
        # Query parameters and no credential in cached files/names.
        discover_url = next(u for u in router.urls if "/discover/movie" in u)
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(discover_url).query)
        self.assertEqual(query["with_genres"], ["878"])
        self.assertEqual(query["vote_count.gte"], ["100"])
        self.assertEqual(query["include_adult"], ["false"])
        self.assertEqual(query["include_video"], ["false"])
        self.assertEqual(query["language"], ["en-US"])
        self.assertEqual(query["sort_by"], ["vote_count.desc"])
        detail_url = next(u for u in router.urls if "/movie/1" in u)
        detail_query = urllib.parse.parse_qs(urllib.parse.urlsplit(detail_url).query)
        self.assertEqual(detail_query["language"], ["en-US"])
        self.assertEqual(detail_query["append_to_response"], ["credits,keywords,external_ids"])
        for path in cache.rglob("*"):
            self.assertNotIn(fake_key, path.name)
            if path.is_file():
                self.assertNotIn(fake_key, path.read_text(encoding="utf-8"))

        # Second run reuses fresh cache and never fetches details again.
        reused_router = Router(pages, details)
        with mock.patch("tmdb_client.urllib.request.urlopen", side_effect=reused_router):
            second = fetch_tmdb.fetch_movies(
                cache, client, max_age_days=7, workers=2, out=io.StringIO()
            )
        self.assertEqual(second["reused"], 4)
        self.assertEqual(second["fetched"], 0)
        self.assertEqual(reused_router.detail_ids, [])

        # --refresh forces detail fetches again.
        refresh_router = Router(pages, details)
        with mock.patch("tmdb_client.urllib.request.urlopen", side_effect=refresh_router):
            third = fetch_tmdb.fetch_movies(
                cache, client, max_age_days=7, refresh=True, workers=2, out=io.StringIO()
            )
        self.assertEqual(third["fetched"], 4)
        self.assertEqual(sorted(refresh_router.detail_ids), [1, 2, 3, 4])

    def test_discover_page_limit_is_500(self):
        class FakeClient:
            def __init__(self):
                self.calls = 0

            def get(self, path, params=None):
                self.calls += 1
                return {
                    "page": params.get("page", 1),
                    "total_pages": 900,
                    "results": [{"id": self.calls}],
                }

        fake = FakeClient()
        ids = fetch_tmdb.discover_movie_ids(fake, max_pages=9999)
        self.assertEqual(fake.calls, 500)
        self.assertEqual(len(ids), 500)

    def test_old_cache_is_deleted_and_failures_exit_nonzero(self):
        cache = self.tmp / "cache"
        movies_dir = cache / "movies"
        movies_dir.mkdir(parents=True)
        old_time = iso_utc(self.now - timedelta(days=160))
        fresh_time = iso_utc(self.now - timedelta(days=2))
        self.write_json(movies_dir / "5.json", raw_movie(5, "Old"))
        self.write_json(movies_dir / "6.json", raw_movie(6, "Fresh"))
        index = {
            "schema": 1,
            "ids": [5, 6],
            "fetchedAt": {"5": old_time, "6": fresh_time},
        }
        self.write_json(cache / "index.json", index)
        router = Router({1: {"page": 1, "total_pages": 1, "results": []}}, {})
        client = tmdb_client.TMDBClient(api_key="a" * 32, rate_limit=1000, sleep_fn=lambda _: None)
        with mock.patch("tmdb_client.urllib.request.urlopen", side_effect=router):
            summary = fetch_tmdb.fetch_movies(
                cache, client, max_age_days=7, out=io.StringIO()
            )
        self.assertEqual(summary["removedOld"], 1)
        self.assertFalse((movies_dir / "5.json").exists())
        self.assertTrue((movies_dir / "6.json").exists())
        rebuilt_index = json.loads((cache / "index.json").read_text(encoding="utf-8"))
        self.assertEqual(rebuilt_index["ids"], [6])
        self.assertIn("6", rebuilt_index["fetchedAt"])

        fake_key = "0123456789abcdef0123456789abcdef"
        fail_cache = self.tmp / "fail-cache"
        error = urllib.error.HTTPError(
            f"https://api.themoviedb.org/3/movie/1?api_key={fake_key}",
            404,
            "Not Found",
            {},
            None,
        )
        fail_router = Router(
            {1: {"page": 1, "total_pages": 1, "results": [{"id": 1}]}},
            {},
            detail_errors={1: error},
        )
        env = dict(os.environ)
        env["TMDB_API_KEY"] = fake_key
        out = io.StringIO()
        err = io.StringIO()
        with mock.patch.dict(os.environ, env, clear=True):
            with mock.patch("tmdb_client.urllib.request.urlopen", side_effect=fail_router):
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    exit_code = fetch_tmdb.main(["--cache", str(fail_cache)])
        self.assertEqual(exit_code, 1)
        self.assertFalse((fail_cache / "movies" / "1.json").exists())
        combined = out.getvalue() + err.getvalue()
        self.assertNotIn(fake_key, combined)
        self.assertIn("failed", combined.lower())

    def test_trim_movie_keeps_unicode_and_limits_cast(self):
        raw = raw_movie(
            9,
            "九号电影",
            cast=[
                {"name": f"Actor {i}", "character": f"Role {i}", "order": 9 - i}
                for i in range(10)
            ],
            directors=("Dir A", "Dir B"),
        )
        trimmed = fetch_tmdb.trim_movie(raw)
        self.assertEqual(trimmed["id"], 9)
        self.assertEqual(trimmed["title"], "九号电影")
        self.assertEqual(len(trimmed["credits"]["cast"]), 8)
        self.assertEqual([c["name"] for c in trimmed["credits"]["cast"]], [f"Actor {i}" for i in range(9, 1, -1)])
        self.assertEqual(
            [person["name"] for person in trimmed["credits"]["crew"]], ["Dir A", "Dir B"]
        )
        serialized = json.dumps(trimmed, ensure_ascii=False)
        self.assertIn("九号电影", serialized)


# ---------------------------------------------------------------------------
# build_movies tests
# ---------------------------------------------------------------------------


class BuildTests(TempCase):
    def test_keyword_rule_paths_exclude_and_normalization(self):
        movies = [
            raw_movie(1, "Strong", keywords=["  SPACE OPERA  "]),
            raw_movie(2, "Support Two", keywords=["Alien", "EMPIRE"]),
            raw_movie(3, "Support One", keywords=["alien"]),
            raw_movie(4, "Excluded Strong", keywords=["space opera", "parody"]),
            raw_movie(5, "Excluded Support", keywords=["alien", "empire", "Parody"]),
            raw_movie(6, "Whole String", keywords=["space", "space opera parody"]),
            raw_movie(7, "Cyberpunk Excluded", keywords=["cyberpunk", "fantasy"]),
            raw_movie(8, "Cyberpunk Match", keywords=["cyberpunk"]),
        ]
        dataset, report, _, _ = self.run_build(movies)
        by_id = {movie["id"]: movie for movie in dataset["movies"]}
        self.assertIn("space-opera", by_id[1]["subgenres"])
        self.assertIn("space-opera", by_id[2]["subgenres"])
        self.assertNotIn(3, by_id)
        self.assertNotIn(4, by_id)
        self.assertNotIn(5, by_id)
        self.assertNotIn(6, by_id)
        self.assertNotIn(7, by_id)
        self.assertIn("cyberpunk", by_id[8]["subgenres"])

        space = {entry["id"]: entry for entry in dataset["subgenres"]}["space-opera"]
        self.assertEqual(space["movieIds"], [1, 2])
        report_space = report["subgenres"]["space-opera"]["selected"]
        by_title = {entry["title"]: entry for entry in report_space}
        self.assertEqual(by_title["Strong"]["matchedKeywords"], ["space opera"])
        self.assertIn("strong", by_title["Strong"]["matchedBy"])
        self.assertEqual(by_title["Support Two"]["matchedKeywords"], ["alien", "empire"])
        self.assertIn("support", by_title["Support Two"]["matchedBy"])

    def test_genre_rule_path(self):
        rules = {
            "space-opera": {
                "definition": "Genre test.",
                "strong": [],
                "support": [],
                "exclude": ["parody"],
                "genres": [878],
            }
        }
        movies = [
            raw_movie(1, "Genre Match", genres=[878]),
            raw_movie(2, "Other Genre", genres=[28]),
            raw_movie(3, "Genre Excluded", genres=[878], keywords=["parody"]),
        ]
        dataset, report, _, _ = self.run_build(movies, rules=rules)
        space = dataset["subgenres"][0]
        self.assertEqual(space["movieIds"], [1])
        selected = report["subgenres"]["space-opera"]["selected"]
        self.assertEqual(selected[0]["matchedGenres"], [878])
        self.assertIn("genre", selected[0]["matchedBy"])

    def test_overrides_add_and_remove_applied_last(self):
        movies = [
            raw_movie(1, "Natural Only", keywords=["space opera"]),
            raw_movie(2, "Natural Both", keywords=["space opera", "cyberpunk"]),
            raw_movie(3, "No Natural", keywords=["western"]),
        ]
        overrides = {
            "1": {"remove": ["space-opera"], "reason": "not really a space opera"},
            "2": {"remove": ["cyberpunk"], "reason": "keep only space opera"},
            "3": {"add": ["cyberpunk"], "reason": "manual cyberpunk pick"},
        }
        dataset, report, _, _ = self.run_build(movies, overrides=overrides)
        by_id = {movie["id"]: movie for movie in dataset["movies"]}
        self.assertNotIn(1, by_id)
        self.assertEqual(by_id[2]["subgenres"], ["space-opera"])
        self.assertEqual(set(by_id[2]["ranks"].keys()), {"space-opera"})
        self.assertEqual(by_id[3]["subgenres"], ["cyberpunk"])
        self.assertNotIn("space-opera", by_id[3]["ranks"])

        subs = {entry["id"]: entry for entry in dataset["subgenres"]}
        self.assertNotIn(2, subs["cyberpunk"]["movieIds"])
        self.assertIn(3, subs["cyberpunk"]["movieIds"])
        cyber_selected = {
            item["id"]: item for item in report["subgenres"]["cyberpunk"]["selected"]
        }
        self.assertTrue(cyber_selected[3]["override"])
        self.assertEqual(cyber_selected[3]["reason"], "manual cyberpunk pick")
        self.assertIn("override", cyber_selected[3]["matchedBy"])
        applied_ids = {item["id"] for item in report["overridesApplied"]}
        self.assertEqual(applied_ids, {1, 2, 3})

    def test_500_to_100_fallback_and_weighted_unrounded_rating(self):
        movies = [
            raw_movie(1, "High A", rating=8.0, votes=600, keywords=["space opera"]),
            raw_movie(2, "High B", rating=7.0, votes=700, keywords=["space opera"]),
            raw_movie(3, "High C", rating=6.0, votes=800, keywords=["space opera"]),
            raw_movie(4, "Low A", rating=9.0, votes=150, keywords=["space opera"]),
            raw_movie(5, "Low B", rating=5.0, votes=250, keywords=["space opera"]),
        ]
        dataset, report, _, _ = self.run_build(movies)
        sub = dataset["subgenres"][0]
        self.assertEqual(sub["minVotes"], 100)
        self.assertEqual(sub["count"], 5)
        # C is the mean of eligible 500+ movies only: (8+7+6)/3 = 7.
        self.assertAlmostEqual(dataset["ranking"]["c"], 7.0, places=6)
        self.assertEqual(sub["movieIds"], [1, 4, 2, 5, 3])
        counts = report["subgenres"]["space-opera"]["counts"]
        self.assertEqual(counts, {"votes500": 3, "votes100": 5})
        selected = {item["id"]: item for item in report["subgenres"]["space-opera"]["selected"]}
        self.assertEqual(selected[1]["weighted"], 7.375)
        self.assertEqual(selected[4]["weighted"], 7.261)

        unrounded = [
            raw_movie(10, "Raw High", rating=7.04, votes=1000, keywords=["space opera"]),
            raw_movie(11, "Raw Low", rating=7.0, votes=1000, keywords=["space opera"]),
        ]
        dataset2, _, _, _ = self.run_build(unrounded, name="unrounded")
        by_id = {movie["id"]: movie for movie in dataset2["movies"]}
        self.assertEqual(by_id[10]["rating"], 7.0)
        self.assertEqual(by_id[11]["rating"], 7.0)
        self.assertEqual(by_id[10]["weighted"], 7.03)
        self.assertEqual(by_id[11]["weighted"], 7.01)
        self.assertAlmostEqual(dataset2["ranking"]["c"], 7.02, places=6)

    def test_no_padding_and_fifty_vote_threshold_kept(self):
        movies = [
            raw_movie(1, "One", keywords=["space opera"]),
            raw_movie(2, "Two", keywords=["space opera"]),
            raw_movie(3, "Three", keywords=["space opera"]),
        ]
        dataset, _, _, _ = self.run_build(movies, name="nopad")
        sub = dataset["subgenres"][0]
        self.assertEqual(sub["minVotes"], 100)
        self.assertEqual(sub["count"], 3)
        self.assertEqual(len(sub["movieIds"]), 3)

        many = [
            raw_movie(100 + i, f"Many {i}", votes=600, keywords=["space opera"])
            for i in range(52)
        ] + [
            raw_movie(200, "Low 1", votes=200, keywords=["space opera"]),
            raw_movie(201, "Low 2", votes=150, keywords=["space opera"]),
        ]
        dataset2, report2, _, _ = self.run_build(many, name="many")
        sub2 = dataset2["subgenres"][0]
        self.assertEqual(sub2["minVotes"], 500)
        self.assertEqual(sub2["count"], 50)
        self.assertNotIn(200, sub2["movieIds"])
        self.assertNotIn(201, sub2["movieIds"])
        counts = report2["subgenres"]["space-opera"]["counts"]
        self.assertEqual(counts, {"votes500": 52, "votes100": 54})

    def test_top_fifty_cut_and_tie_breaks(self):
        movies = [
            raw_movie(
                movie_id,
                f"Tie {movie_id}",
                rating=7.0,
                votes=1000 if movie_id <= 30 else 900,
                keywords=["space opera"],
            )
            for movie_id in range(1, 61)
        ]
        dataset, _, _, _ = self.run_build(movies, name="ties")
        sub = dataset["subgenres"][0]
        self.assertEqual(sub["count"], 50)
        self.assertEqual(sub["minVotes"], 500)
        self.assertEqual(sub["movieIds"], list(range(1, 51)))
        self.assertTrue(all(movie["weighted"] == 7.0 for movie in dataset["movies"]))

    def test_dedupe_across_subgenres_ranks_and_overall_rank(self):
        movies = [
            raw_movie(1, "Both", rating=8.0, votes=1000, keywords=["space opera", "cyberpunk"]),
            raw_movie(2, "Space", rating=7.0, votes=900, keywords=["space opera"]),
            raw_movie(3, "Cyber", rating=6.0, votes=800, keywords=["cyberpunk"]),
        ]
        dataset, _, _, _ = self.run_build(movies, name="dedupe")
        self.assertEqual(len(dataset["movies"]), 3)
        self.assertEqual(len({m["id"] for m in dataset["movies"]}), 3)
        by_id = {movie["id"]: movie for movie in dataset["movies"]}
        self.assertEqual(by_id[1]["subgenres"], ["space-opera", "cyberpunk"])
        self.assertEqual(set(by_id[1]["ranks"].keys()), {"space-opera", "cyberpunk"})
        for subgenre in dataset["subgenres"]:
            for position, movie_id in enumerate(subgenre["movieIds"], start=1):
                movie = by_id[movie_id]
                self.assertIn(subgenre["id"], movie["subgenres"])
                self.assertEqual(movie["ranks"][subgenre["id"]], position)
                expected_ids = [
                    m["id"]
                    for m in sorted(
                        (m for m in dataset["movies"] if subgenre["id"] in m["subgenres"]),
                        key=lambda m: (-m["weighted"], -m["votes"], m["id"]),
                    )
                ]
                self.assertEqual(subgenre["movieIds"], expected_ids)
        ordered = sorted(dataset["movies"], key=lambda m: m["overallRank"])
        self.assertEqual([m["overallRank"] for m in ordered], [1, 2, 3])
        self.assertEqual(
            [m["id"] for m in ordered],
            [m["id"] for m in sorted(dataset["movies"], key=lambda m: (-m["weighted"], -m["votes"], m["id"]))],
        )

    def test_null_images_missing_text_cast_order_and_output_format(self):
        raw = raw_movie(
            42,
            "外部世界",
            poster=None,
            backdrop=None,
            overview=None,
            tagline=None,
            imdb_id=None,
            keywords=["space opera"],
            directors=("Director Only",),
            cast=[
                {"name": "Later", "character": "C", "order": 5},
                {"name": "First", "character": "A", "order": 0},
                {"name": "Second", "character": "B", "order": 1},
                {"name": "Third", "character": "", "order": 2},
                {"name": "Fourth", "character": "D", "order": 3},
                {"name": "Fifth", "character": "E", "order": 4},
                {"name": "Sixth", "character": "F", "order": 6},
                {"name": "Seventh", "character": "G", "order": 7},
                {"name": "Eighth", "character": "H", "order": 8},
            ],
        )
        raw["external_ids"] = {}
        raw["credits"]["crew"] = [{"name": "Director Only", "job": "Director"}, {"name": "Writer", "job": "Writer"}]
        raw["poster_path"] = None
        raw["backdrop_path"] = None
        dataset, _, out_path, report_path = self.run_build([raw], name="nulls")
        movie = dataset["movies"][0]
        self.assertEqual(movie["title"], "外部世界")
        self.assertIsNone(movie["poster"])
        self.assertIsNone(movie["backdrop"])
        self.assertEqual(movie["overview"], "")
        self.assertEqual(movie["tagline"], "")
        self.assertIsNone(movie["imdbId"])
        self.assertEqual(movie["directors"], ["Director Only"])
        self.assertEqual(len(movie["cast"]), 8)
        self.assertEqual([p["name"] for p in movie["cast"]], ["First", "Second", "Third", "Fourth", "Fifth", "Later", "Sixth", "Seventh"])
        self.assertEqual(movie["cast"][2]["character"], "")
        self.assertEqual(movie["cast"][4]["character"], "E")

        output_text = out_path.read_text(encoding="utf-8")
        self.assertIn("外部世界", output_text)
        parsed = json.loads(output_text)
        self.assertEqual(parsed, dataset)
        compact_movie = json.dumps(movie, ensure_ascii=False, separators=(",", ":"))
        self.assertIn("  " + compact_movie, output_text.splitlines())
        movie_line = next(line for line in output_text.splitlines() if compact_movie in line)
        self.assertTrue(movie_line.startswith('  {"id":42'))
        self.assertTrue(report_path.is_file())

    def test_eligibility_filters_and_oldest_fetch_time(self):
        movies = [
            raw_movie(1, "Valid", keywords=["space opera"]),
            raw_movie(2, "No Year", release_date="", keywords=["space opera"]),
            raw_movie(3, "Short", runtime=39, keywords=["space opera"]),
            raw_movie(4, "Unreleased", status="Planned", keywords=["space opera"]),
            raw_movie(5, "Adult", adult=True, keywords=["space opera"]),
            raw_movie(6, "No Rating", rating=0, keywords=["space opera"]),
        ]
        oldest = self.now - timedelta(days=10)
        middle = self.now - timedelta(days=5)
        newest = self.now - timedelta(days=1)
        times = {"1": iso_utc(oldest), "2": iso_utc(newest), "3": iso_utc(newest)}
        dataset, report, _, _ = self.run_build(movies, fetch_times=times, name="eligible")
        self.assertEqual(report["considered"], 6)
        self.assertEqual(report["eligible"], 1)
        self.assertEqual(report["skipped"]["no-release-year"], 1)
        self.assertEqual(report["skipped"]["runtime-under-40"], 1)
        self.assertEqual(report["skipped"]["not-released"], 1)
        self.assertEqual(report["skipped"]["adult"], 1)
        self.assertEqual(report["skipped"]["no-rating"], 1)
        self.assertEqual([m["id"] for m in dataset["movies"]], [1])
        self.assertEqual(dataset["fetchedAt"], iso_utc(oldest))
        expected_refresh = (oldest.date() + timedelta(days=180)).isoformat()
        self.assertEqual(dataset["refreshBy"], expected_refresh)
        self.assertEqual(dataset["imageBase"], "https://image.tmdb.org/t/p/")
        self.assertEqual(dataset["source"], "TMDB")
        self.assertEqual(dataset["ranking"]["m"], 1000)
        self.assertEqual(
            list(dataset["movies"][0].keys()),
            [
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
                "overview",
                "tagline",
                "directors",
                "cast",
                "poster",
                "backdrop",
                "imdbId",
                "subgenres",
                "ranks",
            ],
        )

    def test_unmatched_keywords_report_order_and_300_cap(self):
        movies = [
            raw_movie(1, "A", keywords=["space opera", "common", "rare"]),
            raw_movie(2, "B", keywords=["space opera", "common"]),
        ]
        dataset, report, _, _ = self.run_build(movies, name="keywords")
        unmatched = report["unmatchedKeywords"]
        self.assertEqual(unmatched[0], {"keyword": "common", "count": 2})
        self.assertEqual(unmatched[1], {"keyword": "rare", "count": 1})
        self.assertNotIn("space opera", [item["keyword"] for item in unmatched])

        many_keywords = ["space opera"] + [f"kw{i:03d}" for i in range(305)]
        dataset2, report2, _, _ = self.run_build(
            [raw_movie(3, "Many Keywords", keywords=many_keywords)], name="kwcap"
        )
        self.assertEqual(len(report2["unmatchedKeywords"]), 300)
        self.assertEqual(report2["unmatchedKeywords"][0]["keyword"], "kw000")
        self.assertEqual(report2["unmatchedKeywords"][-1]["keyword"], "kw299")


# ---------------------------------------------------------------------------
# validate_data tests
# ---------------------------------------------------------------------------


class ValidatorTests(TempCase):
    def make_valid_dataset(self):
        movies = [
            raw_movie(1, "Alpha", rating=8.0, votes=1000, keywords=["space opera"], genres=[878]),
            raw_movie(2, "Beta", rating=7.0, votes=800, keywords=["cyberpunk", "space opera"]),
            raw_movie(3, "Gamma", rating=6.0, votes=600, keywords=["alien", "empire"]),
        ]
        dataset, report, out_path, _ = self.run_build(movies, name="valid")
        return dataset, out_path

    def test_valid_dataset_passes_and_under_50_is_flagged(self):
        dataset, out_path = self.make_valid_dataset()
        errors, warnings = validate_data.validate_data(dataset, now=self.now)
        self.assertEqual(errors, [])
        self.assertTrue(any("<50" in warning for warning in warnings))
        out = io.StringIO()
        err = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = validate_data.main([str(out_path)])
        self.assertEqual(code, 0)
        self.assertIn("space-opera: 3 movie(s)", out.getvalue())
        self.assertIn("[UNDER 50]", out.getvalue())

    def test_duplicate_title_year_is_warning_only(self):
        dataset, _ = self.make_valid_dataset()
        dataset = copy.deepcopy(dataset)
        dataset["movies"][1]["title"] = dataset["movies"][0]["title"]
        dataset["movies"][1]["year"] = dataset["movies"][0]["year"]
        dataset["movies"][1]["releaseDate"] = dataset["movies"][0]["releaseDate"]
        errors, warnings = validate_data.validate_data(dataset, now=self.now)
        self.assertEqual(errors, [])
        self.assertTrue(any("duplicate title+year" in warning for warning in warnings))

    def test_validator_catches_corruptions(self):
        base, _ = self.make_valid_dataset()

        cases = []

        dup = copy.deepcopy(base)
        dup["movies"][1]["id"] = dup["movies"][0]["id"]
        cases.append(("duplicate movie id", dup, "duplicate movie id"))

        bad_rating = copy.deepcopy(base)
        bad_rating["movies"][0]["rating"] = 11.0
        cases.append(("rating out of range", bad_rating, "out of range"))

        missing_rating = copy.deepcopy(base)
        del missing_rating["movies"][0]["rating"]
        cases.append(("missing rating", missing_rating, "missing required field 'rating'"))

        bad_weighted = copy.deepcopy(base)
        bad_weighted["movies"][0]["weighted"] = 8.5
        cases.append(("weighted mismatch", bad_weighted, "does not recompute"))

        low_votes = copy.deepcopy(base)
        low_votes["movies"][2]["votes"] = 50
        cases.append(("votes below minVotes", low_votes, "below minVotes"))

        bad_rank = copy.deepcopy(base)
        bad_rank["movies"][0]["overallRank"] = 99
        cases.append(("overallRank gap", bad_rank, "overallRank must be 1.."))

        unsorted = copy.deepcopy(base)
        unsorted["subgenres"][0]["movieIds"].reverse()
        cases.append(("unsorted list", unsorted, "not sorted"))

        bad_rank_map = copy.deepcopy(base)
        bad_rank_map["movies"][0]["ranks"]["space-opera"] = 99
        cases.append(("ranks mismatch", bad_rank_map, "rank 99"))

        bad_membership = copy.deepcopy(base)
        bad_membership["movies"][0]["subgenres"] = ["cyberpunk"]
        cases.append(("subgenres/ranks disagree", bad_membership, "ranks"))

        bad_image = copy.deepcopy(base)
        bad_image["movies"][0]["poster"] = "https://example.com/poster.jpg"
        cases.append(("bad poster path", bad_image, "poster"))

        bad_imdb = copy.deepcopy(base)
        bad_imdb["movies"][0]["imdbId"] = "not-an-imdb-id"
        cases.append(("bad imdbId", bad_imdb, "imdbId"))

        sample = copy.deepcopy(base)
        sample["sample"] = True
        cases.append(("sample marker", sample, "sample: true"))

        future_refresh = copy.deepcopy(base)
        fetched_date = datetime.fromisoformat(
            base["fetchedAt"].replace("Z", "+00:00")
        ).date()
        future_refresh["refreshBy"] = (fetched_date + timedelta(days=200)).isoformat()
        cases.append(("refreshBy too far", future_refresh, "within 183 days"))

        past_refresh = copy.deepcopy(base)
        past_refresh["refreshBy"] = (self.now.date() - timedelta(days=2)).isoformat()
        cases.append(("refreshBy in past", past_refresh, "in the past"))

        jwt = copy.deepcopy(base)
        jwt["movies"][0]["overview"] = (
            "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.abcdefghijklmnop"
        )
        cases.append(("JWT-like string", jwt, "JWT"))

        hex_key = copy.deepcopy(base)
        hex_key["movies"][0]["overview"] = "0123456789abcdef0123456789abcdef"
        cases.append(("API-key-like hex string", hex_key, "API key"))

        bad_cast = copy.deepcopy(base)
        bad_cast["movies"][0]["cast"] = [
            {"name": "A", "character": "B"} for _ in range(9)
        ]
        cases.append(("cast over 8", bad_cast, "at most 8"))

        bad_image_base = copy.deepcopy(base)
        bad_image_base["imageBase"] = "http://evil.example/"
        cases.append(("bad imageBase", bad_image_base, "imageBase"))

        for label, corrupted, expected_fragment in cases:
            with self.subTest(label=label):
                errors, _ = validate_data.validate_data(corrupted, now=self.now)
                self.assertTrue(errors, f"{label} produced no errors")
                joined = "\n".join(errors)
                self.assertIn(expected_fragment, joined)
                self.assertNotIn("0123456789abcdef0123456789abcdef", joined)
                self.assertNotIn("eyJhbGciOiJIUzI1NiJ9", joined)

    def test_allow_sample_flag(self):
        dataset, _ = self.make_valid_dataset()
        dataset = copy.deepcopy(dataset)
        dataset["sample"] = True
        errors, _ = validate_data.validate_data(dataset, now=self.now)
        self.assertTrue(any("sample: true" in error for error in errors))
        errors_allowed, _ = validate_data.validate_data(
            dataset, allow_sample=True, now=self.now
        )
        self.assertEqual(errors_allowed, [])

    def test_cli_exits_one_on_errors(self):
        dataset, out_path = self.make_valid_dataset()
        broken = copy.deepcopy(dataset)
        broken["movies"][0]["rating"] = 99.0
        bad_path = self.write_json(self.tmp / "broken.json", broken)
        out = io.StringIO()
        err = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = validate_data.main([str(bad_path)])
        self.assertEqual(code, 1)
        self.assertIn("ERROR:", err.getvalue())

# ---------------------------------------------------------------------------
# compare_ratings tests
# ---------------------------------------------------------------------------


class CompareRatingsTests(TempCase):
    def make_movies_file(self):
        movies = [
            raw_movie(
                i,
                f"Compare {i}",
                rating=7.0 + i * 0.1,
                votes=1000 + i,
                keywords=["space opera"],
            )
            for i in range(1, 7)
        ]
        dataset, _, out_path, _ = self.run_build(movies, name="compare")
        return dataset, out_path

    def test_selection_table_and_within_tolerance(self):
        dataset, data_path = self.make_movies_file()
        saved_by_id = {m["id"]: m for m in dataset["movies"]}

        first = compare_ratings.pick_movies(dataset["movies"], 3, seed=123)
        second = compare_ratings.pick_movies(dataset["movies"], 3, seed=123)
        self.assertEqual([m["id"] for m in first], [m["id"] for m in second])
        self.assertEqual(len(compare_ratings.pick_movies(dataset["movies"], 99, seed=1)), len(dataset["movies"]))

        router = Router({}, {})
        for movie_id in saved_by_id:
            live = raw_movie(
                movie_id,
                saved_by_id[movie_id]["title"],
                rating=round(saved_by_id[movie_id]["rating"] + 0.05, 2),
                votes=saved_by_id[movie_id]["votes"] + 1,
            )
            router.details[movie_id] = live
        router.pages[1] = {"page": 1, "total_pages": 1, "results": []}
        client = tmdb_client.TMDBClient(api_key="a" * 32, rate_limit=1000, sleep_fn=lambda _: None)
        out = io.StringIO()
        with mock.patch("tmdb_client.urllib.request.urlopen", side_effect=router):
            code = compare_ratings.run_comparison(
                data_path, n=3, seed=7, client=client, out=out
            )
        self.assertEqual(code, 0)
        text = out.getvalue()
        self.assertIn("saved", text)
        self.assertIn("live", text)
        self.assertIn("saved votes", text)
        self.assertIn("Compared 3 movie(s)", text)
        self.assertEqual(len(router.detail_ids), 3)

    def test_rating_drift_beyond_tolerance_exits_one(self):
        dataset, data_path = self.make_movies_file()
        saved_by_id = {m["id"]: m for m in dataset["movies"]}
        for movie_id in saved_by_id:
            offset = 0.2 if movie_id == 1 else 0.05
            saved_by_id[movie_id]["_live"] = raw_movie(
                movie_id,
                saved_by_id[movie_id]["title"],
                rating=saved_by_id[movie_id]["rating"] + offset,
                votes=saved_by_id[movie_id]["votes"],
            )
        router = Router({}, {movie_id: saved_by_id[movie_id]["_live"] for movie_id in saved_by_id})
        client = tmdb_client.TMDBClient(api_key="a" * 32, rate_limit=1000, sleep_fn=lambda _: None)
        out = io.StringIO()
        with mock.patch("tmdb_client.urllib.request.urlopen", side_effect=router):
            code = compare_ratings.run_comparison(
                data_path, n=len(dataset["movies"]), seed=4, client=client, out=out
            )
        self.assertEqual(code, 1)
        self.assertIn("beyond 0.1 rating drift=1", out.getvalue())

    def test_missing_live_data_or_fetch_error_exits_one(self):
        dataset, data_path = self.make_movies_file()
        router = Router({}, {}, detail_errors={})
        error = urllib.error.HTTPError(
            "https://api.themoviedb.org/3/movie/1?api_key=" + "a" * 32,
            404,
            "Not Found",
            {},
            None,
        )
        router.detail_errors = {m["id"]: error for m in dataset["movies"]}
        client = tmdb_client.TMDBClient(api_key="a" * 32, rate_limit=1000, sleep_fn=lambda _: None)
        out = io.StringIO()
        with mock.patch("tmdb_client.urllib.request.urlopen", side_effect=router):
            code = compare_ratings.run_comparison(
                data_path, n=2, seed=1, client=client, out=out
            )
        self.assertEqual(code, 1)
        self.assertIn("failures=2", out.getvalue())


if __name__ == "__main__":
    unittest.main()
