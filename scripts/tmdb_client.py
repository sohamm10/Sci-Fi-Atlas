"""Small standard-library-only client for the TMDB v3 API.

The client accepts either a v3 API key (sent as the ``api_key`` query
parameter) or a v4 read access token (sent as a Bearer header).  Secrets are
never included in error messages, representations or logs.
"""

from __future__ import annotations

import email.utils
import http.client
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ENV_PATH = PROJECT_ROOT / ".env"
DEFAULT_BASE_URL = "https://api.themoviedb.org/3"
DEFAULT_TIMEOUT = 15.0
DEFAULT_RATE_LIMIT = 20.0
DEFAULT_MAX_RETRIES = 4
BACKOFF_BASE = 0.5
BACKOFF_MAX = 30.0


class TMDBError(Exception):
    """A sanitised error raised for TMDB or network failures."""


class TMDBConfigError(TMDBError):
    """Raised when the TMDB API key/token is missing or invalid."""


def configure_stdio() -> None:
    """Make stdout/stderr UTF-8 so non-Latin titles print safely on Windows."""

    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (AttributeError, OSError, ValueError):
                pass


def _scrub(text: str, secret: str | None) -> str:
    if not secret:
        return text
    out = str(text)
    replacements = {secret}
    try:
        replacements.add(urllib.parse.quote(secret, safe=""))
        replacements.add(urllib.parse.quote_plus(secret, safe=""))
    except Exception:
        pass
    # Replace the longest form first so an encoded variant cannot leave a
    # shorter, accidental match behind.
    for value in sorted(replacements, key=len, reverse=True):
        if value:
            out = out.replace(value, "***")
    return out


def _read_key_from_env_file(path: Path) -> str | None:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        if "=" not in line:
            continue
        name, value = line.split("=", 1)
        if name.strip() != "TMDB_API_KEY":
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if value:
            return value
    return None


def load_api_key(env_path: str | os.PathLike[str] | None = None) -> str:
    """Return TMDB_API_KEY from the environment, else from the project .env."""

    env_value = os.environ.get("TMDB_API_KEY")
    if isinstance(env_value, str) and env_value.strip():
        return env_value.strip()
    path = Path(env_path) if env_path is not None else DEFAULT_ENV_PATH
    found = _read_key_from_env_file(path)
    if found:
        return found.strip()
    raise TMDBConfigError(
        "TMDB_API_KEY is not set in the environment or the project .env file"
    )


class _RateLimiter:
    """Thread-safe limiter that spaces requests at a fixed maximum rate."""

    def __init__(self, requests_per_second: float = DEFAULT_RATE_LIMIT) -> None:
        if requests_per_second <= 0:
            raise ValueError("requests_per_second must be positive")
        self._interval = 1.0 / float(requests_per_second)
        self._lock = threading.Lock()
        self._next_slot = 0.0

    def wait(self, sleep_fn=None) -> None:
        sleeper = sleep_fn or time.sleep
        with self._lock:
            now = time.monotonic()
            target = self._next_slot
            if target <= now:
                self._next_slot = now + self._interval
            else:
                self._next_slot = target + self._interval
        delay = target - now
        if delay > 0:
            sleeper(delay)


def _parse_retry_after(value: str | None) -> float | None:
    if not value:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return max(0.0, float(text))
    except ValueError:
        pass
    try:
        parsed = email.utils.parsedate_to_datetime(text)
    except (TypeError, ValueError, IndexError):
        return None
    if parsed is None:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return max(0.0, (parsed - datetime.now(timezone.utc)).total_seconds())


class TMDBClient:
    """Thread-safe TMDB client with rate limiting and retries."""

    def __init__(
        self,
        api_key: str | None = None,
        *,
        env_path: str | os.PathLike[str] | None = None,
        timeout: float = DEFAULT_TIMEOUT,
        max_retries: int = DEFAULT_MAX_RETRIES,
        rate_limit: float = DEFAULT_RATE_LIMIT,
        base_url: str = DEFAULT_BASE_URL,
        sleep_fn=None,
    ) -> None:
        if api_key is None or (isinstance(api_key, str) and not api_key.strip()):
            api_key = load_api_key(env_path)
        if not isinstance(api_key, str) or not api_key.strip():
            raise TMDBConfigError(
                "TMDB_API_KEY is not set in the environment or the project .env file"
            )
        self._api_key = api_key.strip()
        if "\n" in self._api_key or "\r" in self._api_key:
            raise TMDBConfigError("TMDB_API_KEY is malformed")
        self._use_bearer = len(self._api_key) > 60
        self._timeout = float(timeout)
        self._max_retries = max(0, int(max_retries))
        self._base_url = str(base_url).rstrip("/")
        self._limiter = _RateLimiter(rate_limit)
        self._sleep = sleep_fn

    def __repr__(self) -> str:
        return f"TMDBClient(base_url={self._base_url!r})"

    def sanitize(self, text: Any) -> str:
        """Remove the configured credential from arbitrary text."""

        cleaned = _scrub(str(text), self._api_key)
        cleaned = re.sub(r"https?://\S+", "<url>", cleaned)
        if len(cleaned) > 400:
            cleaned = cleaned[:397] + "..."
        return cleaned

    def _display_path(self, path: str) -> str:
        clean = path if str(path).startswith("/") else "/" + str(path)
        # Drop any query string someone might have put in path.
        return urllib.parse.urlsplit(clean).path or "/"

    def _build_url_and_headers(
        self, path: str, params: dict[str, Any] | None
    ) -> tuple[str, dict[str, str]]:
        clean_path = path if str(path).startswith("/") else "/" + str(path)
        query_params: dict[str, Any] = {}
        if params:
            for key, value in params.items():
                if value is not None:
                    query_params[str(key)] = value
        headers = {
            "Accept": "application/json",
            "User-Agent": "Sci-Fi-Atlas/1.0",
        }
        if self._use_bearer:
            headers["Authorization"] = f"Bearer {self._api_key}"
        else:
            query_params["api_key"] = self._api_key
        url = self._base_url + clean_path
        if query_params:
            url += "?" + urllib.parse.urlencode(query_params, doseq=True)
        return url, headers

    def _retry_delay(self, attempt: int, retry_after: float | None) -> float:
        if retry_after is not None:
            return min(max(0.0, retry_after), 300.0)
        return min(BACKOFF_MAX, BACKOFF_BASE * (2 ** attempt))

    def _sleep_for(self, delay: float) -> None:
        if delay <= 0:
            return
        if self._sleep is not None:
            self._sleep(delay)
        else:
            time.sleep(delay)

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        """GET a TMDB endpoint and return decoded JSON."""

        display_path = self._display_path(path)
        url, headers = self._build_url_and_headers(path, params)
        attempts = self._max_retries + 1
        for attempt in range(attempts):
            self._limiter.wait(self._sleep)
            request = urllib.request.Request(url, headers=headers, method="GET")
            try:
                response = urllib.request.urlopen(request, timeout=self._timeout)
                try:
                    raw = response.read()
                finally:
                    close = getattr(response, "close", None)
                    if callable(close):
                        close()
                if isinstance(raw, bytes):
                    raw = raw.decode("utf-8")
                return json.loads(raw)
            except urllib.error.HTTPError as exc:
                code = int(getattr(exc, "code", 0) or 0)
                retry_after = None
                try:
                    retry_after = _parse_retry_after(
                        exc.headers.get("Retry-After")
                        if getattr(exc, "headers", None) is not None
                        else None
                    )
                except Exception:
                    retry_after = None
                close = getattr(exc, "close", None)
                if callable(close):
                    try:
                        close()
                    except Exception:
                        pass
                if (code == 429 or 500 <= code < 600) and attempt < self._max_retries:
                    delay = self._retry_delay(attempt, retry_after if code == 429 else None)
                    self._sleep_for(delay)
                    continue
                raise TMDBError(
                    f"TMDB request failed for {display_path}: HTTP {code}"
                ) from None
            except urllib.error.URLError as exc:
                if attempt < self._max_retries:
                    delay = self._retry_delay(attempt, None)
                    self._sleep_for(delay)
                    continue
                reason = self._safe_reason(exc)
                raise TMDBError(
                    f"TMDB network error for {display_path}: {reason}"
                ) from None
            except (TimeoutError, ConnectionError, OSError) as exc:
                if attempt < self._max_retries:
                    delay = self._retry_delay(attempt, None)
                    self._sleep_for(delay)
                    continue
                reason = self._safe_reason(exc)
                raise TMDBError(
                    f"TMDB network error for {display_path}: {reason}"
                ) from None
            except http.client.HTTPException as exc:
                if attempt < self._max_retries:
                    delay = self._retry_delay(attempt, None)
                    self._sleep_for(delay)
                    continue
                reason = self._safe_reason(exc)
                raise TMDBError(
                    f"TMDB network error for {display_path}: {reason}"
                ) from None
            except (json.JSONDecodeError, UnicodeDecodeError):
                raise TMDBError(
                    f"TMDB returned invalid JSON for {display_path}"
                ) from None
        raise TMDBError(f"TMDB request failed for {display_path}") from None

    def _safe_reason(self, exc: BaseException) -> str:
        text = f"{type(exc).__name__}: {exc}"
        # Exception strings from urllib can include the full request URL; the
        # credential is scrubbed and URLs themselves are redacted.
        text = _scrub(text, self._api_key)
        text = re.sub(r"https?://\S+", "<url>", text)
        text = " ".join(text.split())
        if len(text) > 200:
            text = text[:197] + "..."
        return text
