"""HTTP helpers with retries. Uses only the standard library."""

from __future__ import annotations

import http.client
import json
import time
import urllib.error
import urllib.request

USER_AGENT = "jobhunt/2.0"
ATTEMPTS = 3
TEMPORARY = {429, 500, 502, 503, 504, 529}  # worth trying again


class RequestFailed(Exception):
    """A request that did not work. `status` is the HTTP code, or None if we never got one."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def request_bytes(url: str, headers: dict | None = None, payload: dict | None = None, timeout: int = 30) -> bytes:
    """GET the url, or POST it when there is a payload.

    Error messages never include the url, because Adzuna puts the API key in it.
    """
    all_headers = {"User-Agent": USER_AGENT, **(headers or {})}
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    for attempt in range(1, ATTEMPTS + 1):
        try:
            request = urllib.request.Request(url, data=body, headers=all_headers)
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            failure = RequestFailed(f"HTTP {error.code} {_reason(error)}".strip(), error.code)
            wait = _retry_after(error) or 2 ** attempt
            if error.code not in TEMPORARY:
                raise failure from None
        except (OSError, http.client.HTTPException) as error:
            # OSError covers timeouts, DNS problems and dropped connections.
            failure = RequestFailed(f"connection problem: {getattr(error, 'reason', None) or error}")
            wait = 2 ** attempt
        if attempt == ATTEMPTS:
            raise failure
        time.sleep(min(wait, 30))
    raise AssertionError("unreachable")


def request_json(url: str, headers: dict | None = None, payload: dict | None = None, timeout: int = 30):
    raw = request_bytes(url, headers, payload, timeout)
    try:
        return json.loads(raw.decode("utf-8"))
    except ValueError:
        raise RequestFailed("the reply was not valid JSON") from None


def _retry_after(error: urllib.error.HTTPError) -> int:
    value = (error.headers or {}).get("Retry-After", "")
    return int(value) if value.isdigit() else 0


def _reason(error: urllib.error.HTTPError) -> str:
    """Use the API's own explanation when it sends one: it is far more useful than '400'."""
    try:
        detail = json.loads(error.read().decode("utf-8"))["error"]["message"]
        return str(detail)[:300]
    except Exception:  # the body can be anything, and we already have the status code
        return str(error.reason or "")
