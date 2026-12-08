"""Optional free poster resolver (AniList GraphQL, then Jikan v4). Cached, throttled, offline-safe."""

import json
import logging
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

logger = logging.getLogger(__name__)

_CACHE_LOCK = threading.RLock()
_POSTER_CACHE: dict[tuple[str, str], str] = {}
_LAST_REQUEST_AT = 0.0
_COOLDOWN_UNTIL = 0.0


def _throttle(min_interval: float = 0.7):
    global _LAST_REQUEST_AT
    wait = min_interval - (time.monotonic() - _LAST_REQUEST_AT)
    if wait > 0:
        time.sleep(wait)
    _LAST_REQUEST_AT = time.monotonic()


def _fetch_anilist_poster(title: str, media_type: str) -> str:
    global _COOLDOWN_UNTIL
    if time.monotonic() < _COOLDOWN_UNTIL:
        return ''
    query = 'query ($search: String, $type: MediaType) { Media(search: $search, type: $type, sort: POPULARITY_DESC) { coverImage { extraLarge large } } }'
    payload = json.dumps({'query': query, 'variables': {'search': title, 'type': 'MANGA' if media_type == 'manga' else 'ANIME'}}).encode()
    req = urllib.request.Request('https://graphql.anilist.co', data=payload, method='POST',
                                 headers={'Content-Type': 'application/json', 'Accept': 'application/json', 'User-Agent': 'AniMatch/1.0'})
    _throttle(0.75)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode())
            cover = (((data.get('data') or {}).get('Media') or {}).get('coverImage') or {})
            return cover.get('large') or cover.get('extraLarge') or ''
    except urllib.error.HTTPError as err:
        if err.code == 429:
            _COOLDOWN_UNTIL = time.monotonic() + 60
        return ''
    except Exception as err:
        logger.debug('AniList lookup failed for %s: %s', title, type(err).__name__)
        return ''


def _fetch_jikan_poster(title: str, media_type: str) -> str:
    global _COOLDOWN_UNTIL
    if time.monotonic() < _COOLDOWN_UNTIL:
        return ''
    kind = 'manga' if media_type == 'manga' else 'anime'
    req = urllib.request.Request(f'https://api.jikan.moe/v4/{kind}?q={urllib.parse.quote(title)}&limit=1', headers={'User-Agent': 'AniMatch/1.0'})
    _throttle(1.0)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            rows = json.loads(resp.read().decode()).get('data') or []
            if not rows:
                return ''
            images = (rows[0].get('images') or {}).get('jpg') or {}
            return images.get('large_image_url') or images.get('image_url') or ''
    except urllib.error.HTTPError as err:
        if err.code == 429:
            _COOLDOWN_UNTIL = time.monotonic() + 60
        return ''
    except Exception:
        return ''


def resolve_poster(title: str, media_type: str = 'anime') -> str:
    key = (title.lower().strip(), media_type)
    with _CACHE_LOCK:
        if key in _POSTER_CACHE:
            return _POSTER_CACHE[key]
    url = _fetch_anilist_poster(title, media_type) or _fetch_jikan_poster(title, media_type)
    if url:
        with _CACHE_LOCK:
            _POSTER_CACHE[key] = url
    return url
