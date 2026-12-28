import os
import time
from collections import defaultdict
from typing import Annotated

from fastapi import Depends, Header, HTTPException
from google.auth.transport import requests
from google.oauth2 import id_token


def verify_google_token(authorization: Annotated[str | None, Header()] = None) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Sign-in required.")

    client_id = os.getenv("GOOGLE_OAUTH_CLIENT_ID")
    if not client_id:
        raise HTTPException(status_code=500, detail="Authentication is not configured.")

    try:
        claims = id_token.verify_oauth2_token(
            authorization.removeprefix("Bearer ").strip(),
            requests.Request(),
            client_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=401, detail="Sign-in session is invalid.") from exc

    if not claims.get("sub"):
        raise HTTPException(status_code=401, detail="Sign-in session is invalid.")
    return claims


AuthenticatedUser = Annotated[dict, Depends(verify_google_token)]

_request_windows: dict[tuple[str, str], list[float]] = defaultdict(list)


def enforce_rate_limit(user_id: str, action: str, limit: int, window_seconds: int) -> None:
    now = time.monotonic()
    key = (user_id, action)
    cutoff = now - window_seconds
    timestamps = [timestamp for timestamp in _request_windows[key] if timestamp > cutoff]
    if len(timestamps) >= limit:
        raise HTTPException(status_code=429, detail="Rate limit exceeded. Try again later.")
    timestamps.append(now)
    _request_windows[key] = timestamps
