import html
import json
import os
import tempfile
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import quote
from urllib.request import Request, urlopen

import streamlit as st
import streamlit.components.v1 as components
import yt_dlp

BASE_DIR = Path(__file__).resolve().parent
FAVORITES_FILE = BASE_DIR / "favorites.json"
HISTORY_FILE = BASE_DIR / "history.json"
MAX_FAVORITES = 200
MAX_HISTORY_ITEMS = 50
SEARCH_LIMIT = 12
RECOMMENDATION_LIMIT = 30
PRELOAD_NEXT = 2

_FALLBACK_SVG = (
    "<svg xmlns='http://www.w3.org/2000/svg' width='600' height='600'>"
    "<rect width='100%' height='100%' fill='#181818'/>"
    "<circle cx='300' cy='300' r='110' fill='none' stroke='#ff0033' stroke-width='14'/>"
    "<polygon points='275,250 275,350 355,300' fill='#ffffff'/></svg>"
)
FALLBACK_THUMBNAIL = "data:image/svg+xml;charset=utf-8," + quote(_FALLBACK_SVG)

st.set_page_config(
    page_title="YouTube Music",
    page_icon="🎵",
    layout="wide",
    initial_sidebar_state="expanded",
)

YTM_CSS = """
<style>
    @import url('https://fonts.googleapis.com/css2?family=Roboto:wght@400;500;700;900&display=swap');

    :root {
        --ytm-bg: #030303;
        --ytm-rail: #030303;
        --ytm-surface: #121212;
        --ytm-surface-hover: #212121;
        --ytm-pill: #212121;
        --ytm-pill-hover: #383838;
        --ytm-border: rgba(255, 255, 255, 0.12);
        --ytm-silver: #c0c0c0;
        --ytm-text: #ffffff;
        --ytm-text-muted: #aaaaaa;
        --ytm-red: #ff0033;
        --ytm-player-h: 82px;
    }

    html, body, [data-testid="stAppViewContainer"], [data-testid="stMain"], section.main {
        background-color: var(--ytm-bg) !important;
        color: var(--ytm-text) !important;
        font-family: 'Roboto', -apple-system, BlinkMacSystemFont, sans-serif !important;
        scroll-behavior: smooth;
    }

    #MainMenu, footer, [data-testid="stDecoration"], [data-testid="stStatusWidget"] {
        display: none !important;
    }
    header[data-testid="stHeader"] {
        background: rgba(3, 3, 3, 0.94) !important;
        backdrop-filter: blur(12px);
        border-bottom: 1px solid var(--ytm-border);
        height: 56px !important;
    }

    /* Left Navigation Rail */
    section[data-testid="stSidebar"] {
        background-color: var(--ytm-rail) !important;
        border-right: 1px solid var(--ytm-border) !important;
        width: 240px !important;
        min-width: 240px !important;
        max-width: 240px !important;
        padding-top: 8px !important;
        padding-bottom: calc(var(--ytm-player-h) + 16px) !important;
    }
    section[data-testid="stSidebar"] > div:first-child {
        padding: 0.75rem 0.75rem 5rem 0.75rem !important;
    }
    section[data-testid="stSidebar"] * {
        font-family: 'Roboto', sans-serif !important;
    }

    /* Main Content Canvas */
    .block-container {
        padding-top: 4.2rem !important;
        padding-left: 2rem !important;
        padding-right: 2rem !important;
        padding-bottom: calc(var(--ytm-player-h) + 36px) !important;
        max-width: 100% !important;
    }

    h1, h2, h3, h4, p, label, span, div {
        color: var(--ytm-text);
        font-family: 'Roboto', sans-serif !important;
    }

    /* Invisible helper iframes & hidden sync button */
    [data-testid="stElementContainer"]:has(iframe[height="0"]) {
        position: absolute !important;
        width: 0 !important;
        height: 0 !important;
        overflow: hidden !important;
        opacity: 0 !important;
        pointer-events: none !important;
        margin: 0 !important;
    }
    .st-key-player_sync_btn {
        display: none !important;
    }

    /* YTM Brand Header */
    .ytm-brand {
        display: flex;
        align-items: center;
        gap: 10px;
        padding: 4px 8px 14px 8px;
        user-select: none;
    }
    .ytm-logo-circle {
        width: 28px;
        height: 28px;
        border-radius: 50%;
        background: var(--ytm-red);
        display: inline-flex;
        align-items: center;
        justify-content: center;
        box-shadow: inset 0 0 0 2px #ffffff;
        flex-shrink: 0;
    }
    .ytm-logo-tri {
        width: 0;
        height: 0;
        border-top: 5px solid transparent;
        border-bottom: 5px solid transparent;
        border-left: 9px solid #ffffff;
        margin-left: 2px;
    }
    .ytm-brand-text {
        font-size: 1.28rem;
        font-weight: 700;
        letter-spacing: -0.5px;
        color: #ffffff;
    }

    /* Full Black Search Bar with Silver Border */
    [data-testid="stForm"] {
        background-color: #000000 !important;
        border: 1.5px solid #c0c0c0 !important;
        border-radius: 999px !important;
        padding: 5px 14px !important;
        max-width: 680px;
        box-shadow: 0 4px 18px rgba(0, 0, 0, 0.85) !important;
        transition: border-color 0.15s ease, box-shadow 0.15s ease;
    }
    [data-testid="stForm"]:focus-within {
        background-color: #000000 !important;
        border-color: #e5e5e5 !important;
        box-shadow: 0 0 0 2px rgba(192, 192, 192, 0.35) !important;
    }
    [data-testid="stForm"] [data-testid="stHorizontalBlock"],
    [data-testid="stForm"] [data-testid="column"],
    [data-testid="stTextInput"],
    [data-testid="stTextInput"] > div,
    [data-testid="stTextInput"] [data-baseweb="input"],
    [data-testid="stTextInput"] [data-baseweb="base-input"] {
        background-color: #000000 !important;
        border: none !important;
        box-shadow: none !important;
    }
    [data-testid="stTextInput"] input,
    input[type="text"] {
        background-color: #000000 !important;
        color: #ffffff !important;
        -webkit-text-fill-color: #ffffff !important;
        caret-color: #ffffff !important;
        border: none !important;
        box-shadow: none !important;
        font-size: 0.96rem !important;
        font-weight: 400 !important;
        padding: 0.42rem 0.6rem !important;
    }
    [data-testid="stTextInput"] input::placeholder,
    input[type="text"]::placeholder {
        color: #9a9aa0 !important;
        -webkit-text-fill-color: #9a9aa0 !important;
        opacity: 1 !important;
    }
    input:-webkit-autofill,
    input:-webkit-autofill:hover,
    input:-webkit-autofill:focus {
        -webkit-box-shadow: 0 0 0 1000px #000000 inset !important;
        -webkit-text-fill-color: #ffffff !important;
        caret-color: #ffffff !important;
    }

    /* Section Headers */
    .ytm-section-eyebrow {
        font-size: 0.75rem;
        font-weight: 500;
        text-transform: uppercase;
        letter-spacing: 0.08em;
        color: var(--ytm-text-muted) !important;
        margin-bottom: 2px;
    }
    .ytm-section-title {
        font-size: 1.65rem;
        font-weight: 700;
        letter-spacing: -0.02em;
        color: #ffffff !important;
        margin-bottom: 14px;
        line-height: 1.2;
    }

    /* YTM Square Media Cards */
    .ytm-card {
        background: transparent;
        border-radius: 6px;
        padding: 0 0 12px 0;
        transition: transform 0.16s ease;
    }
    .ytm-thumb-wrap {
        position: relative;
        width: 100%;
        aspect-ratio: 1 / 1;
        border-radius: 6px;
        overflow: hidden;
        background: #181818;
        margin-bottom: 8px;
    }
    .ytm-thumb-wrap img {
        width: 100%;
        height: 100%;
        object-fit: cover;
        display: block;
        transition: filter 0.18s ease, transform 0.22s ease;
    }
    .ytm-card:hover .ytm-thumb-wrap img {
        filter: brightness(0.75);
        transform: scale(1.02);
    }
    .ytm-card-title {
        font-size: 0.94rem;
        font-weight: 500;
        color: #ffffff !important;
        line-height: 1.3;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
        margin-bottom: 3px;
    }
    .ytm-card-sub {
        font-size: 0.84rem;
        font-weight: 400;
        color: var(--ytm-text-muted) !important;
        line-height: 1.3;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
        margin-bottom: 8px;
    }

    /* YTM Pill Buttons */
    div.stButton > button, div.stFormSubmitButton > button {
        background-color: var(--ytm-pill) !important;
        color: #ffffff !important;
        border: 1px solid rgba(255, 255, 255, 0.14) !important;
        border-radius: 999px !important;
        font-weight: 500 !important;
        font-size: 0.82rem !important;
        padding: 0.28rem 0.85rem !important;
        min-height: 2rem !important;
        transition: background-color 0.12s ease, border-color 0.12s ease !important;
    }
    div.stButton > button:hover, div.stFormSubmitButton > button:hover {
        background-color: var(--ytm-pill-hover) !important;
        border-color: rgba(255, 255, 255, 0.28) !important;
        color: #ffffff !important;
    }
    div.stFormSubmitButton > button {
        background-color: #000000 !important;
        color: #ffffff !important;
        border: 1px solid #c0c0c0 !important;
        font-weight: 600 !important;
    }
    div.stFormSubmitButton > button:hover {
        background-color: #1c1c1e !important;
        color: #ffffff !important;
    }

    /* Sidebar Navigation Items */
    section[data-testid="stSidebar"] div.stButton > button {
        background-color: transparent !important;
        border: none !important;
        border-radius: 8px !important;
        justify-content: flex-start !important;
        text-align: left !important;
        font-size: 0.92rem !important;
        font-weight: 500 !important;
        padding: 0.52rem 0.75rem !important;
        color: #ffffff !important;
    }
    section[data-testid="stSidebar"] div.stButton > button:hover {
        background-color: var(--ytm-surface-hover) !important;
    }

    /* Watch / Song Page Split Layout */
    .ytm-watch-art {
        max-width: 360px;
        margin: 0 auto;
        text-align: center;
    }
    .ytm-watch-art img {
        width: 100%;
        aspect-ratio: 1 / 1;
        object-fit: cover;
        border-radius: 8px;
        box-shadow: 0 18px 44px rgba(0, 0, 0, 0.85);
    }
    .ytm-watch-title {
        font-size: 1.45rem;
        font-weight: 700;
        color: #ffffff !important;
        margin-top: 16px;
        line-height: 1.25;
    }
    .ytm-watch-artist {
        font-size: 0.95rem;
        color: var(--ytm-text-muted) !important;
        margin-top: 4px;
        margin-bottom: 14px;
    }

    /* Queue Row */
    .ytm-queue-row {
        display: flex;
        align-items: center;
        gap: 12px;
        padding: 6px 8px;
        border-radius: 6px;
        border-bottom: 1px solid rgba(255, 255, 255, 0.06);
    }
    .ytm-queue-row.active {
        background: rgba(255, 255, 255, 0.12);
    }
    .ytm-queue-thumb {
        width: 44px;
        height: 44px;
        border-radius: 4px;
        object-fit: cover;
        flex-shrink: 0;
    }
    .ytm-queue-meta {
        min-width: 0;
        flex: 1;
    }
    .ytm-queue-title {
        font-size: 0.9rem;
        font-weight: 500;
        color: #ffffff !important;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }
    .ytm-queue-sub {
        font-size: 0.8rem;
        color: var(--ytm-text-muted) !important;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }

    /* Responsive Breakpoints */
    @media (max-width: 1024px) {
        .block-container {
            padding-left: 1.1rem !important;
            padding-right: 1.1rem !important;
        }
        .ytm-section-title {
            font-size: 1.35rem;
        }
    }
    @media (max-width: 768px) {
        .block-container {
            padding-top: 3.6rem !important;
            padding-left: 0.75rem !important;
            padding-right: 0.75rem !important;
            padding-bottom: 104px !important;
        }
        .ytm-watch-art {
            max-width: 240px;
        }
        .ytm-watch-title {
            font-size: 1.15rem;
        }
    }
</style>
"""
st.markdown(YTM_CSS, unsafe_allow_html=True)


# ----------------------------------------------------------------------------
# Persistence (Atomic local JSON + merge-only GitHub Gist)
# ----------------------------------------------------------------------------
def get_gist_config() -> tuple:
    try:
        token = st.secrets.get("GITHUB_TOKEN")
        gist_id = st.secrets.get("GIST_ID")
    except Exception:
        return None, None
    if token and gist_id:
        return str(token).strip(), str(gist_id).strip()
    return None, None


def _gist_headers(token: str, with_body: bool = False) -> Dict[str, str]:
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "YTMusicStreamerApp",
    }
    if with_body:
        headers["Content-Type"] = "application/json"
    return headers


def fetch_gist_files() -> Optional[Dict[str, Any]]:
    token, gist_id = get_gist_config()
    if not token or not gist_id:
        return None
    req = Request(f"https://api.github.com/gists/{gist_id}", headers=_gist_headers(token), method="GET")
    try:
        with urlopen(req, timeout=8) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        files = payload.get("files")
        return files if isinstance(files, dict) else None
    except Exception:
        return None


class GistWriter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._pending: Dict[str, str] = {}
        self._running = False
        self.last_error: Optional[str] = None

    def submit(self, token: str, gist_id: str, filename: str, content: str) -> None:
        with self._lock:
            self._pending[filename] = content
            if self._running:
                return
            self._running = True
        threading.Thread(target=self._drain, args=(token, gist_id), daemon=True).start()

    def _drain(self, token: str, gist_id: str) -> None:
        while True:
            with self._lock:
                if not self._pending:
                    self._running = False
                    return
                name, content = self._pending.popitem()
            try:
                body = json.dumps({"files": {name: {"content": content}}}).encode("utf-8")
                req = Request(
                    f"https://api.github.com/gists/{gist_id}",
                    data=body,
                    headers=_gist_headers(token, with_body=True),
                    method="PATCH",
                )
                with urlopen(req, timeout=12) as resp:
                    resp.read()
            except Exception as exc:
                self.last_error = f"Could not sync {name} to Gist: {exc}"


@st.cache_resource
def get_gist_writer() -> GistWriter:
    return GistWriter()


def format_duration(seconds: Optional[float]) -> str:
    if not seconds or seconds <= 0:
        return "0:00"
    total = int(seconds)
    mins, secs = divmod(total, 60)
    hours, mins = divmod(mins, 60)
    if hours > 0:
        return f"{hours}:{mins:02d}:{secs:02d}"
    return f"{mins}:{secs:02d}"


def pick_thumbnail(entry: Dict[str, Any]) -> str:
    if entry.get("thumbnail"):
        return str(entry["thumbnail"])
    thumbs = entry.get("thumbnails")
    if isinstance(thumbs, list) and thumbs:
        for item in reversed(thumbs):
            if isinstance(item, dict) and item.get("url"):
                return str(item["url"])
    return FALLBACK_THUMBNAIL


def normalize_track(entry: Any, fallback_index: int = 0) -> Optional[Dict[str, Any]]:
    if not isinstance(entry, dict):
        return None
    video_id = entry.get("id") or entry.get("webpage_url_basename")
    url = entry.get("webpage_url") or entry.get("url")
    if not url and video_id:
        url = f"https://www.youtube.com/watch?v={video_id}"
    try:
        duration = float(entry.get("duration") or 0.0)
    except (TypeError, ValueError):
        duration = 0.0
    try:
        play_count = int(entry.get("play_count") or 1)
    except (TypeError, ValueError):
        play_count = 1
    return {
        "id": str(video_id or url or f"track_{fallback_index}"),
        "title": str(entry.get("title") or entry.get("name") or "Untitled Track"),
        "artist": str(
            entry.get("artist") or entry.get("uploader") or entry.get("channel") or "Unknown Artist"
        ),
        "duration": duration,
        "thumbnail": pick_thumbnail(entry),
        "webpage_url": str(url or ""),
        "play_count": max(1, play_count),
    }


def parse_track_list(raw_data: Any, max_items: Optional[int] = None) -> List[Dict[str, Any]]:
    if not isinstance(raw_data, list):
        return []
    normalized: List[Dict[str, Any]] = []
    seen_ids = set()
    for idx, item in enumerate(raw_data):
        clean = normalize_track(item, fallback_index=idx)
        if clean and clean["id"] not in seen_ids:
            seen_ids.add(clean["id"])
            normalized.append(clean)
            if max_items and len(normalized) >= max_items:
                break
    return normalized


def merge_unique(primary: List[Dict[str, Any]], secondary: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    by_id: Dict[str, Dict[str, Any]] = {}
    ordered_ids: List[str] = []
    for item in primary + secondary:
        tid = str(item.get("id") or "")
        if not tid:
            continue
        if tid not in by_id:
            by_id[tid] = dict(item)
            ordered_ids.append(tid)
        else:
            existing_count = int(by_id[tid].get("play_count") or 1)
            incoming_count = int(item.get("play_count") or 1)
            by_id[tid]["play_count"] = max(existing_count, incoming_count)
    return [by_id[tid] for tid in ordered_ids]


def load_json_list(
    file_path: Path, gist_files: Optional[Dict[str, Any]], max_items: Optional[int] = None
) -> List[Dict[str, Any]]:
    gist_items: List[Dict[str, Any]] = []
    local_items: List[Dict[str, Any]] = []

    if gist_files and file_path.name in gist_files:
        file_obj = gist_files[file_path.name]
        raw = file_obj.get("content") if isinstance(file_obj, dict) else None
        if isinstance(raw, str) and raw.strip():
            try:
                gist_items = parse_track_list(json.loads(raw), max_items=max_items)
            except json.JSONDecodeError:
                pass

    if file_path.exists():
        try:
            with file_path.open("r", encoding="utf-8") as f:
                local_items = parse_track_list(json.load(f), max_items=max_items)
        except (json.JSONDecodeError, OSError):
            pass

    merged = merge_unique(gist_items, local_items)
    return merged[:max_items] if max_items else merged


def save_json_list(file_path: Path, items: List[Dict[str, Any]]) -> None:
    serialized = json.dumps(items, indent=2, ensure_ascii=False)
    try:
        fd, tmp = tempfile.mkstemp(dir=BASE_DIR, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(serialized)
        os.replace(tmp, file_path)
    except OSError:
        pass
    token, gist_id = get_gist_config()
    if token and gist_id and st.session_state.get("gist_ready", True):
        get_gist_writer().submit(token, gist_id, file_path.name, serialized)


# ----------------------------------------------------------------------------
# Fast yt-dlp helpers & Trending Nepali Loader
# ----------------------------------------------------------------------------
def _yt_search(query: str, limit: int) -> List[Dict[str, Any]]:
    clean_query = query.strip()
    if not clean_query:
        return []
    opts = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": "in_playlist",
        "skip_download": True,
        "socket_timeout": 6,
        "retries": 1,
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(f"ytsearch{limit}:{clean_query}", download=False)
    entries = info.get("entries") if isinstance(info, dict) else []
    tracks: List[Dict[str, Any]] = []
    for idx, raw in enumerate(entries or []):
        track = normalize_track(raw, fallback_index=idx)
        if track and track.get("webpage_url"):
            tracks.append(track)
    return tracks[:limit]


@st.cache_data(ttl=900, show_spinner=False)
def search_tracks(query: str, limit: int = SEARCH_LIMIT) -> List[Dict[str, Any]]:
    return _yt_search(query, limit)


@st.cache_data(ttl=1800, show_spinner=False)
def get_trending_nepali_tracks(limit: int = 8) -> List[Dict[str, Any]]:
    seed_queries = [
        "trending nepali songs 2026 official",
        "top nepali pop songs 2026",
    ]
    collected: List[Dict[str, Any]] = []
    seen_ids = set()
    for q in seed_queries:
        try:
            results = _yt_search(q, limit=8)
        except Exception:
            results = []
        for item in results:
            if item.get("duration", 0) > 660:
                continue
            if item["id"] not in seen_ids:
                seen_ids.add(item["id"])
                collected.append(item)
                if len(collected) >= limit:
                    return collected
    return collected[:limit]


@st.cache_data(ttl=900, show_spinner=False)
def get_similar_tracks(
    track_id: str,
    title: str,
    artist: str,
    last_query: str = "",
    limit: int = RECOMMENDATION_LIMIT,
) -> List[Dict[str, Any]]:
    similar: List[Dict[str, Any]] = []
    seen_ids = {track_id} if track_id else set()

    if track_id and not track_id.startswith("http") and not track_id.startswith("track_"):
        opts = {
            "quiet": True,
            "no_warnings": True,
            "extract_flat": "in_playlist",
            "skip_download": True,
            "playlistend": limit + 8,
            "socket_timeout": 6,
            "retries": 1,
        }
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(
                    f"https://www.youtube.com/watch?v={track_id}&list=RD{track_id}", download=False
                )
            entries = info.get("entries") if isinstance(info, dict) else []
            for idx, raw in enumerate(entries or []):
                item = normalize_track(raw, fallback_index=idx)
                if item and item["id"] not in seen_ids and item.get("webpage_url"):
                    seen_ids.add(item["id"])
                    similar.append(item)
                    if len(similar) >= limit:
                        return similar
        except Exception:
            pass

    queries: List[str] = []
    if last_query.strip():
        queries.append(f"{last_query.strip()} songs")
    if artist and artist != "Unknown Artist":
        queries.append(f"{artist} top songs")
        queries.append(f"songs like {artist}")
    if title and title != "Untitled Track":
        queries.append(f"{title} similar songs")

    def safe_search(q: str) -> List[Dict[str, Any]]:
        try:
            return _yt_search(q, 12)
        except Exception:
            return []

    if queries:
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(safe_search, queries))
        for batch in results:
            for item in batch:
                if item["id"] not in seen_ids:
                    seen_ids.add(item["id"])
                    similar.append(item)
                    if len(similar) >= limit:
                        return similar
    return similar[:limit]


@st.cache_data(ttl=1200, show_spinner=False)
def get_related_tracks(artist: str, title: str, exclude_id: str, limit: int = 12) -> List[Dict[str, Any]]:
    queries = []
    if artist and artist != "Unknown Artist":
        queries.append(f"{artist} official audio")
        queries.append(f"artists similar to {artist}")
    if title and title != "Untitled Track":
        queries.append(f"{title} acoustic or remix")

    collected: List[Dict[str, Any]] = []
    seen = {exclude_id}
    with ThreadPoolExecutor(max_workers=3) as pool:
        batches = list(pool.map(lambda q: _yt_search(q, 8), queries))
    for batch in batches:
        for item in batch:
            if item["id"] not in seen:
                seen.add(item["id"])
                collected.append(item)
                if len(collected) >= limit:
                    return collected
    return collected[:limit]


@st.cache_data(ttl=1800, show_spinner=False)
def resolve_stream(webpage_url: str) -> Optional[Dict[str, Any]]:
    if not webpage_url:
        return None
    opts = {
        "quiet": True,
        "no_warnings": True,
        "format": "bestaudio[ext=m4a]/bestaudio[acodec!=none]/bestaudio/best",
        "noplaylist": True,
        "socket_timeout": 6,
        "retries": 1,
        "extractor_args": {"youtube": {"player_client": ["android", "web"]}},
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(webpage_url, download=False)
    if not isinstance(info, dict):
        return None
    url = info.get("url")
    if not url:
        for fmt in reversed(info.get("formats") or []):
            if isinstance(fmt, dict) and fmt.get("url") and fmt.get("acodec") != "none":
                url = fmt["url"]
                break
    if not url:
        return None
    try:
        duration = float(info.get("duration") or 0.0)
    except (TypeError, ValueError):
        duration = 0.0
    return {"url": str(url), "duration": duration}


# ----------------------------------------------------------------------------
# Session state
# ----------------------------------------------------------------------------
def init_state() -> None:
    ss = st.session_state
    if "sid" in ss:
        return
    ss.sid = uuid.uuid4().hex
    ss.page = "Home"
    ss.watch_tab = "UP NEXT"
    ss.mood_filter = "All"

    configured = bool(get_gist_config()[0])
    gist_files = fetch_gist_files() if configured else None
    ss.gist_ready = (gist_files is not None) or not configured
    ss.favorites = load_json_list(FAVORITES_FILE, gist_files, max_items=MAX_FAVORITES)
    ss.history = load_json_list(HISTORY_FILE, gist_files, max_items=MAX_HISTORY_ITEMS)

    ss.recommendations = []
    ss.related_cache = {}
    ss.search_results = []
    ss.last_query = ""
    ss.current_track = ss.history[0] if ss.history else None
    ss.is_playing = False
    ss.player_seq = 0
    ss.last_emitted_seq = -1
    ss.cached_current_payload = None
    ss.scroll_top = False
    ss.upcoming_cache = []


def ensure_storage_ready() -> None:
    ss = st.session_state
    if ss.gist_ready or not get_gist_config()[0]:
        return
    files = fetch_gist_files()
    if files is None:
        return
    ss.gist_ready = True
    ss.favorites = merge_unique(
        ss.favorites, load_json_list(FAVORITES_FILE, files, max_items=MAX_FAVORITES)
    )[:MAX_FAVORITES]
    ss.history = merge_unique(
        ss.history, load_json_list(HISTORY_FILE, files, max_items=MAX_HISTORY_ITEMS)
    )[:MAX_HISTORY_ITEMS]
    save_json_list(FAVORITES_FILE, ss.favorites)
    save_json_list(HISTORY_FILE, ss.history)


def toggle_favorite(track: Dict[str, Any]) -> None:
    """Strictly updates favorites ONLY—never alters current_track, is_playing, or player_seq."""
    safe = normalize_track(track)
    if not safe:
        return
    favs = st.session_state.favorites
    if any(item.get("id") == safe["id"] for item in favs):
        updated = [item for item in favs if item.get("id") != safe["id"]]
    else:
        updated = ([safe] + favs)[:MAX_FAVORITES]
    st.session_state.favorites = updated
    save_json_list(FAVORITES_FILE, updated)


def record_history(track: Dict[str, Any]) -> None:
    safe = normalize_track(track)
    if not safe:
        return
    history = st.session_state.history
    existing = next((t for t in history if t.get("id") == safe["id"]), None)
    if existing:
        safe["play_count"] = int(existing.get("play_count") or 1) + 1
    else:
        safe["play_count"] = 1
    updated = ([safe] + [t for t in history if t.get("id") != safe["id"]])[:MAX_HISTORY_ITEMS]
    st.session_state.history = updated
    save_json_list(HISTORY_FILE, updated)


def get_most_listened_tracks(limit: int = 8) -> List[Dict[str, Any]]:
    history = st.session_state.history
    if not history:
        return []
    ranked = sorted(
        history,
        key=lambda t: int(t.get("play_count") or 1),
        reverse=True,
    )
    return ranked[:limit]


# ----------------------------------------------------------------------------
# Queue & Playback Controls
# ----------------------------------------------------------------------------
def ensure_recommendations(seed: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    ss = st.session_state
    if not ss.recommendations and seed:
        ss.recommendations = get_similar_tracks(
            track_id=seed.get("id", ""),
            title=seed.get("title", ""),
            artist=seed.get("artist", ""),
            last_query=ss.last_query,
            limit=RECOMMENDATION_LIMIT,
        )
    return ss.recommendations


def next_track_for(current: Optional[Dict[str, Any]], delta: int) -> Optional[Dict[str, Any]]:
    ss = st.session_state
    cid = current.get("id") if current else None
    favs = ss.favorites
    ids = [t.get("id") for t in favs]
    if delta > 0:
        if favs:
            return favs[(ids.index(cid) + 1) % len(favs)] if cid in ids else favs[0]
        for t in ensure_recommendations(current):
            if t.get("id") != cid:
                return t
        return None
    if favs and cid in ids:
        return favs[(ids.index(cid) - 1) % len(favs)]
    for t in ss.history:
        if t.get("id") != cid:
            return t
    return favs[-1] if favs else None


def upcoming_tracks(current: Dict[str, Any], count: int) -> List[Dict[str, Any]]:
    ss = st.session_state
    if not ss.favorites:
        cid = current.get("id")
        return [t for t in ensure_recommendations(current) if t.get("id") != cid][:count]
    out: List[Dict[str, Any]] = []
    cursor: Optional[Dict[str, Any]] = current
    for _ in range(count):
        cursor = next_track_for(cursor, 1)
        if not cursor:
            break
        out.append(cursor)
    return out


def find_known_track(track_id: str) -> Optional[Dict[str, Any]]:
    ss = st.session_state
    for pool in (ss.favorites, ss.recommendations, ss.upcoming_cache, ss.history, ss.search_results):
        for item in pool:
            if item.get("id") == track_id:
                return item
    return None


def start_track(track: Dict[str, Any], autoplay: bool = True, navigate: bool = True) -> None:
    clean = normalize_track(track)
    if not clean:
        return
    ss = st.session_state
    ss.current_track = clean
    ss.is_playing = autoplay
    ss.recommendations = []
    ss.watch_tab = "UP NEXT"
    ss.cached_current_payload = None
    ss.player_seq += 1
    if navigate:
        ss.page = "Song Page"
        ss.scroll_top = True
    record_history(clean)


def open_song_page(track: Dict[str, Any], autoplay: bool = True) -> None:
    start_track(track, autoplay=autoplay)
    st.rerun()


def step_track(delta: int, rerun: bool = True, navigate: bool = True) -> None:
    current = normalize_track(st.session_state.current_track)
    target = next_track_for(current, delta)
    if not target:
        return
    start_track(target, autoplay=True, navigate=navigate)
    if rerun:
        st.rerun()


def stop_playback() -> None:
    st.session_state.is_playing = False
    st.session_state.player_seq += 1
    st.rerun()


def apply_player_sync() -> None:
    ss = st.session_state
    np_id = st.query_params.get("np")
    st.query_params.clear()
    if not np_id:
        return
    if np_id in ("__next__", "__prev__"):
        step_track(1 if np_id == "__next__" else -1, rerun=False, navigate=False)
        return
    if np_id == "__pause__":
        ss.is_playing = False
        return
    if np_id == "__play__":
        if ss.current_track:
            ss.is_playing = True
        return
    track = find_known_track(np_id)
    if track:
        ss.current_track = track
        ss.is_playing = True
        ss.recommendations = []
        if ss.page == "Song Page":
            ss.scroll_top = True
        record_history(track)


# ----------------------------------------------------------------------------
# Full-Width Bottom Player Bar with Interactive Seek Slider + Faint Hover Timer
# ----------------------------------------------------------------------------
PLAYER_JS = r"""
<script>
(function () {
  var P = window.parent, D = P.document;
  var payload = __PAYLOAD__;

  function fmtTime(sec) {
    if (!sec || isNaN(sec) || sec < 0) return "0:00";
    var s = Math.floor(sec);
    var m = Math.floor(s / 60);
    var r = s % 60;
    return m + ":" + (r < 10 ? "0" : "") + r;
  }

  function build() {
    var pl = { v: 6, track: null, upcoming: [], seq: -1, sid: null, advancing: false, dragging: false };

    var existing = D.getElementById("ytm-bottom-bar");
    if (existing) existing.remove();
    var oldTip = D.getElementById("ytm-seek-tooltip");
    if (oldTip) oldTip.remove();

    var bar = D.createElement("div");
    bar.id = "ytm-bottom-bar";
    bar.style.cssText =
      "position:fixed;left:0;right:0;bottom:0;height:82px;z-index:999999;" +
      "background:#141414;border-top:1px solid rgba(255,255,255,0.16);" +
      "display:none;flex-direction:column;justify-content:center;" +
      "padding:6px 18px 8px 18px;font-family:Roboto,sans-serif;color:#fff;box-sizing:border-box;";

    // Faint floating timer tooltip while moving/dragging slider
    var hoverTimer = D.createElement("div");
    hoverTimer.id = "ytm-seek-tooltip";
    hoverTimer.style.cssText =
      "position:fixed;bottom:88px;transform:translateX(-50%);" +
      "background:rgba(15,15,15,0.72);backdrop-filter:blur(6px);" +
      "border:1px solid rgba(255,255,255,0.22);color:rgba(255,255,255,0.78);" +
      "font-size:11px;font-weight:500;padding:3px 9px;border-radius:999px;" +
      "pointer-events:none;opacity:0;transition:opacity 0.1s ease;z-index:1000001;";
    hoverTimer.textContent = "0:00";
    D.body.appendChild(hoverTimer);

    // Top-edge full-width interactive seek bar
    var topSeekWrap = D.createElement("div");
    topSeekWrap.style.cssText =
      "position:absolute;top:-7px;left:0;right:0;height:14px;cursor:pointer;" +
      "display:flex;align-items:center;touch-action:none;";
    var trackBg = D.createElement("div");
    trackBg.style.cssText =
      "position:relative;width:100%;height:4px;background:rgba(255,255,255,0.24);transition:height 0.12s ease;";
    var progFill = D.createElement("div");
    progFill.style.cssText = "height:100%;width:0%;background:#ff0033;position:relative;";
    var thumbKnob = D.createElement("div");
    thumbKnob.style.cssText =
      "position:absolute;right:-7px;top:50%;transform:translateY(-50%);" +
      "width:14px;height:14px;border-radius:50%;background:#ff0033;box-shadow:0 0 8px rgba(0,0,0,0.9);";
    progFill.appendChild(thumbKnob);
    trackBg.appendChild(progFill);
    topSeekWrap.appendChild(trackBg);
    bar.appendChild(topSeekWrap);

    // Main horizontal row inside bottom bar
    var mainRow = D.createElement("div");
    mainRow.style.cssText =
      "display:flex;align-items:center;justify-content:space-between;width:100%;gap:12px;";

    // Left: Transport buttons + Time + Visible Range Slider
    var left = D.createElement("div");
    left.style.cssText = "display:flex;align-items:center;gap:10px;flex:1;min-width:0;";

    var prevBtn = D.createElement("button");
    prevBtn.textContent = "⏮";
    prevBtn.title = "Previous";
    prevBtn.style.cssText = "background:none;border:none;color:#fff;font-size:17px;cursor:pointer;padding:4px;";

    var playBtn = D.createElement("button");
    playBtn.textContent = "▶";
    playBtn.title = "Play / Pause";
    playBtn.style.cssText =
      "background:#fff;border:none;color:#030303;width:36px;height:36px;border-radius:50%;" +
      "font-size:14px;font-weight:700;cursor:pointer;display:flex;align-items:center;justify-content:center;flex-shrink:0;";

    var nextBtn = D.createElement("button");
    nextBtn.textContent = "⏭";
    nextBtn.title = "Next";
    nextBtn.style.cssText = "background:none;border:none;color:#fff;font-size:17px;cursor:pointer;padding:4px;";

    var curTimeEl = D.createElement("span");
    curTimeEl.textContent = "0:00";
    curTimeEl.style.cssText = "font-size:11px;color:#cccccc;min-width:34px;text-align:right;font-variant-numeric:tabular-nums;";

    var inlineSlider = D.createElement("input");
    inlineSlider.type = "range";
    inlineSlider.min = "0";
    inlineSlider.max = "1000";
    inlineSlider.step = "1";
    inlineSlider.value = "0";
    inlineSlider.title = "Drag to move song forward or backward";
    inlineSlider.style.cssText =
      "flex:1;max-width:240px;min-width:80px;height:4px;accent-color:#ff0033;cursor:pointer;";

    var durTimeEl = D.createElement("span");
    durTimeEl.textContent = "0:00";
    durTimeEl.style.cssText = "font-size:11px;color:#aaaaaa;min-width:34px;font-variant-numeric:tabular-nums;";

    left.appendChild(prevBtn);
    left.appendChild(playBtn);
    left.appendChild(nextBtn);
    left.appendChild(curTimeEl);
    left.appendChild(inlineSlider);
    left.appendChild(durTimeEl);

    // Center: Cover Art + Title + Artist
    var center = D.createElement("div");
    center.style.cssText =
      "display:flex;align-items:center;gap:12px;max-width:36vw;min-width:0;overflow:hidden;";
    var cover = D.createElement("img");
    cover.style.cssText = "width:44px;height:44px;border-radius:4px;object-fit:cover;flex-shrink:0;";
    var meta = D.createElement("div");
    meta.style.cssText = "min-width:0;overflow:hidden;";
    var titleEl = D.createElement("div");
    titleEl.style.cssText =
      "font-size:13.5px;font-weight:500;color:#fff;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;";
    var artistEl = D.createElement("div");
    artistEl.style.cssText =
      "font-size:11.5px;color:#aaaaaa;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;";
    meta.appendChild(titleEl);
    meta.appendChild(artistEl);
    center.appendChild(cover);
    center.appendChild(meta);

    // Right: Volume Slider
    var right = D.createElement("div");
    right.style.cssText = "display:flex;align-items:center;gap:8px;min-width:105px;justify-content:flex-end;";
    var volIcon = D.createElement("span");
    volIcon.textContent = "🔊";
    volIcon.style.cssText = "font-size:14px;color:#aaaaaa;";
    var volSlider = D.createElement("input");
    volSlider.type = "range";
    volSlider.min = "0";
    volSlider.max = "1";
    volSlider.step = "0.02";
    volSlider.value = "1";
    volSlider.style.cssText = "width:74px;accent-color:#ffffff;cursor:pointer;";
    right.appendChild(volIcon);
    right.appendChild(volSlider);

    mainRow.appendChild(left);
    mainRow.appendChild(center);
    mainRow.appendChild(right);
    bar.appendChild(mainRow);
    D.body.appendChild(bar);

    var audio = D.createElement("audio");
    audio.preload = "auto";
    audio.setAttribute("playsinline", "");

    function getDuration() {
      var t = pl.track;
      if (t && t.duration > 0) return t.duration;
      return (audio.duration && !isNaN(audio.duration)) ? audio.duration : 0;
    }

    function syncVisualSeek(ratio, clientX, applyToAudio) {
      var clampedRatio = Math.max(0, Math.min(1, ratio));
      var dur = getDuration();
      var targetSec = clampedRatio * dur;
      progFill.style.width = (clampedRatio * 100) + "%";
      inlineSlider.value = String(Math.round(clampedRatio * 1000));
      curTimeEl.textContent = fmtTime(targetSec);
      if (dur > 0) durTimeEl.textContent = fmtTime(dur);

      if (typeof clientX === "number") {
        var clampedX = Math.max(30, Math.min(P.innerWidth - 30, clientX));
        hoverTimer.style.left = clampedX + "px";
        hoverTimer.textContent = fmtTime(targetSec);
        hoverTimer.style.opacity = "1";
      }
      if (applyToAudio && dur > 0) {
        audio.currentTime = targetSec;
      }
    }

    // Top bar pointer scrubbing
    function handleTopBarPointer(e, apply) {
      var rect = topSeekWrap.getBoundingClientRect();
      var ratio = (e.clientX - rect.left) / rect.width;
      syncVisualSeek(ratio, e.clientX, apply);
    }

    topSeekWrap.addEventListener("pointerenter", function () { trackBg.style.height = "6px"; });
    topSeekWrap.addEventListener("pointerleave", function () {
      if (!pl.dragging) {
        trackBg.style.height = "4px";
        hoverTimer.style.opacity = "0";
      }
    });
    topSeekWrap.addEventListener("pointerdown", function (e) {
      pl.dragging = true;
      topSeekWrap.setPointerCapture(e.pointerId);
      handleTopBarPointer(e, true);
    });
    topSeekWrap.addEventListener("pointermove", function (e) {
      handleTopBarPointer(e, pl.dragging);
    });
    topSeekWrap.addEventListener("pointerup", function (e) {
      if (pl.dragging) {
        handleTopBarPointer(e, true);
        pl.dragging = false;
        trackBg.style.height = "4px";
        hoverTimer.style.opacity = "0";
      }
    });

    // Inline range slider scrubbing with faint floating timer
    inlineSlider.addEventListener("pointerdown", function () { pl.dragging = true; });
    inlineSlider.addEventListener("input", function () {
      var ratio = parseFloat(inlineSlider.value) / 1000;
      var rect = inlineSlider.getBoundingClientRect();
      var thumbX = rect.left + ratio * rect.width;
      syncVisualSeek(ratio, thumbX, true);
    });
    inlineSlider.addEventListener("pointermove", function (e) {
      var rect = inlineSlider.getBoundingClientRect();
      var ratio = pl.dragging ? (parseFloat(inlineSlider.value) / 1000) : ((e.clientX - rect.left) / rect.width);
      var clampedX = Math.max(30, Math.min(P.innerWidth - 30, e.clientX));
      var dur = getDuration();
      hoverTimer.style.left = clampedX + "px";
      hoverTimer.textContent = fmtTime(Math.max(0, Math.min(1, ratio)) * dur);
      hoverTimer.style.opacity = "1";
    });
    inlineSlider.addEventListener("pointerleave", function () {
      if (!pl.dragging) hoverTimer.style.opacity = "0";
    });
    inlineSlider.addEventListener("pointerup", function () {
      pl.dragging = false;
      hoverTimer.style.opacity = "0";
    });
    inlineSlider.addEventListener("change", function () {
      pl.dragging = false;
      hoverTimer.style.opacity = "0";
    });

    function scrollTop() {
      var el = D.querySelector('[data-testid="stMain"]') || D.querySelector("section.main");
      if (el && el.scrollTo) el.scrollTo({ top: 0, behavior: "smooth" });
      P.scrollTo({ top: 0, behavior: "smooth" });
    }

    function clickSync(tries) {
      var btn = D.querySelector(".st-key-player_sync_btn button");
      if (!btn) {
        var all = D.querySelectorAll("button");
        for (var i = 0; i < all.length; i++) {
          if ((all[i].textContent || "").trim() === "player-sync") { btn = all[i]; break; }
        }
      }
      if (btn) { btn.click(); return; }
      if (tries < 10) setTimeout(function () { clickSync(tries + 1); }, 300);
    }

    function notify(id) {
      try {
        var u = new URL(P.location.href);
        u.searchParams.set("np", id);
        P.history.replaceState(null, "", u.toString());
      } catch (e) {}
      clickSync(0);
    }

    function setMedia(t) {
      try {
        if ("mediaSession" in P.navigator) {
          P.navigator.mediaSession.metadata = new P.MediaMetadata({
            title: t.title, artist: t.artist,
            artwork: [{ src: t.thumb, sizes: "512x512", type: "image/jpeg" }]
          });
        }
      } catch (e) {}
    }

    function load(t, play) {
      pl.track = t;
      pl.advancing = false;
      cover.src = t.thumb;
      titleEl.textContent = t.title;
      artistEl.textContent = t.artist;
      durTimeEl.textContent = fmtTime(t.duration);
      curTimeEl.textContent = "0:00";
      inlineSlider.value = "0";
      progFill.style.width = "0%";
      bar.style.display = "flex";
      audio.src = t.url;
      if (play) {
        var p = audio.play();
        if (p && p.catch) p.catch(function () {});
        playBtn.textContent = "⏸";
      } else {
        playBtn.textContent = "▶";
      }
      setMedia(t);
    }

    function advance() {
      if (pl.advancing) return;
      pl.advancing = true;
      var next = pl.upcoming.shift();
      if (next) {
        load(next, true);
        notify(next.id);
      } else {
        audio.pause();
        playBtn.textContent = "▶";
        notify("__next__");
      }
    }

    playBtn.addEventListener("click", function () {
      if (!audio.src) return;
      if (audio.paused) {
        audio.play();
        playBtn.textContent = "⏸";
        notify("__play__");
      } else {
        audio.pause();
        playBtn.textContent = "▶";
        notify("__pause__");
      }
    });
    prevBtn.addEventListener("click", function () { notify("__prev__"); });
    nextBtn.addEventListener("click", advance);
    volSlider.addEventListener("input", function () { audio.volume = parseFloat(volSlider.value); });

    audio.addEventListener("play", function () { playBtn.textContent = "⏸"; });
    audio.addEventListener("pause", function () { playBtn.textContent = "▶"; });
    audio.addEventListener("ended", advance);
    audio.addEventListener("timeupdate", function () {
      if (pl.dragging) return;
      var t = pl.track;
      var dur = getDuration();
      if (dur > 0) {
        var ratio = Math.min(1, audio.currentTime / dur);
        progFill.style.width = (ratio * 100) + "%";
        inlineSlider.value = String(Math.round(ratio * 1000));
        curTimeEl.textContent = fmtTime(audio.currentTime);
        durTimeEl.textContent = fmtTime(dur);
      }
      if (t && !pl.advancing && t.duration > 5 && audio.currentTime >= t.duration - 0.4) {
        advance();
      }
    });

    try {
      var ms = P.navigator.mediaSession;
      if (ms) {
        ms.setActionHandler("nexttrack", advance);
        ms.setActionHandler("previoustrack", function () { notify("__prev__"); });
      }
    } catch (e) {}

    pl.sync = function (p) {
      if (pl.sid !== p.sid) { pl.sid = p.sid; pl.seq = -1; }
      if (Array.isArray(p.upcoming)) {
        var ups = p.upcoming.filter(function (x) { return x && x.url; });
        if (pl.track) {
          for (var i = 0; i < ups.length; i++) {
            if (ups[i].id === pl.track.id) { ups = ups.slice(i + 1); break; }
          }
        }
        pl.upcoming = ups;
      }
      // Strictly ignore reruns where p.seq === pl.seq (e.g. clicking Like or switching pages)
      if (p.seq > pl.seq) {
        pl.seq = p.seq;
        if (!p.playing) {
          audio.pause();
          playBtn.textContent = "▶";
        } else if (p.current) {
          if (!pl.track || pl.track.id !== p.current.id || pl.advancing) {
            load(p.current, true);
          } else if (audio.paused) {
            var pr = audio.play();
            if (pr && pr.catch) pr.catch(function () {});
            playBtn.textContent = "⏸";
          }
        }
      }
      if (p.scroll) setTimeout(scrollTop, 80);
    };

    P.__ytmPlayer = pl;
    return pl;
  }

  var pl = P.__ytmPlayer;
  if (!pl || pl.v !== 6) pl = build();
  pl.sync(payload);
})();
</script>
"""


def emit_player_payload(payload: Dict[str, Any]) -> None:
    data = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    components.html(PLAYER_JS.replace("__PAYLOAD__", data), height=0)


def player_track(track: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    info = resolve_stream(track.get("webpage_url", ""))
    if not info:
        return None
    return {
        "id": track.get("id"),
        "title": track.get("title", ""),
        "artist": track.get("artist", ""),
        "thumb": track.get("thumbnail", FALLBACK_THUMBNAIL),
        "url": info["url"],
        "duration": info.get("duration") or track.get("duration") or 0,
    }


def render_player() -> None:
    ss = st.session_state
    scroll = bool(ss.pop("scroll_top", False))
    track = normalize_track(ss.current_track)
    base = {"sid": ss.sid, "seq": ss.player_seq, "playing": bool(ss.is_playing and track), "scroll": scroll}

    # If no new playback command was issued (e.g. user clicked Like or navigated tabs),
    # do NOT re-resolve streams or interrupt the active audio element.
    if ss.player_seq == ss.last_emitted_seq and not scroll:
        return

    ss.last_emitted_seq = ss.player_seq

    if not base["playing"]:
        emit_player_payload({**base, "current": None, "upcoming": None})
        return

    if ss.cached_current_payload and ss.cached_current_payload.get("id") == track.get("id"):
        current = ss.cached_current_payload
    else:
        try:
            current = player_track(track)
        except Exception as exc:
            st.error(f"Could not extract audio stream: {exc}")
            emit_player_payload({**base, "current": None, "upcoming": None})
            return
        if not current:
            st.warning("Direct audio stream unavailable for this track.")
            emit_player_payload({**base, "current": None, "upcoming": None})
            return
        ss.cached_current_payload = current

    # 1) Start playing immediately
    emit_player_payload({**base, "current": current, "upcoming": None})

    # 2) Preload upcoming songs in parallel for continuous queue / lock-screen playback
    queue = upcoming_tracks(track, PRELOAD_NEXT)
    ss.upcoming_cache = queue
    upcoming: List[Dict[str, Any]] = []
    if queue:
        with ThreadPoolExecutor(max_workers=PRELOAD_NEXT) as pool:
            for ready in pool.map(player_track, queue):
                if ready:
                    upcoming.append(ready)
    emit_player_payload({**base, "scroll": False, "current": current, "upcoming": upcoming})


# ----------------------------------------------------------------------------
# YouTube Music UI Components
# ----------------------------------------------------------------------------
def render_sidebar() -> None:
    ss = st.session_state
    with st.sidebar:
        st.markdown(
            """
            <div class="ytm-brand">
                <span class="ytm-logo-circle"><span class="ytm-logo-tri"></span></span>
                <span class="ytm-brand-text">Music</span>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if st.button("⌂  Home", key="ytm_nav_home", use_container_width=True):
            ss.page = "Home"
            ss.last_query = ""
            ss.mood_filter = "All"
            st.rerun()

        if st.button("🧭  Explore", key="ytm_nav_explore", use_container_width=True):
            ss.page = "Explore"
            st.rerun()

        if st.button(f"▤  Library ({len(ss.favorites)})", key="ytm_nav_library", use_container_width=True):
            ss.page = "Library"
            st.rerun()

        if ss.current_track:
            status_dot = "🔊" if ss.is_playing else "◉"
            if st.button(f"{status_dot}  Now Playing", key="ytm_nav_watch", use_container_width=True):
                ss.page = "Song Page"
                st.rerun()

        st.markdown("<hr style='border-color:rgba(255,255,255,0.1);margin:10px 0;'>", unsafe_allow_html=True)

        if st.button(
            f"👍  Liked Music  ·  {len(ss.favorites)} songs",
            key="ytm_nav_liked_playlist",
            use_container_width=True,
        ):
            ss.page = "Library"
            st.rerun()

        if ss.favorites:
            if st.button("▶  Play Liked Music", key="ytm_play_liked", use_container_width=True):
                open_song_page(ss.favorites[0], autoplay=True)

        gist_err = get_gist_writer().last_error
        if gist_err:
            st.caption(f"Sync warning: {gist_err}")


def render_top_search_bar() -> None:
    ss = st.session_state
    with st.form("ytm_search_form", clear_on_submit=False):
        c_input, c_btn = st.columns([6, 1])
        with c_input:
            query = st.text_input(
                "Search",
                value=ss.last_query,
                placeholder="Search songs, albums, artists, podcasts",
                label_visibility="collapsed",
            )
        with c_btn:
            submitted = st.form_submit_button("Search", use_container_width=True)

    if submitted:
        ss.last_query = query.strip()
        ss.page = "Home"
        if ss.last_query:
            with st.spinner(f'Searching "{ss.last_query}"...'):
                try:
                    ss.search_results = search_tracks(ss.last_query, limit=SEARCH_LIMIT)
                except Exception as exc:
                    st.error(f"Search failed: {exc}")
                    ss.search_results = []
        else:
            ss.search_results = []


def render_mood_chips() -> None:
    ss = st.session_state
    moods = ["All", "Nepali Hits", "Energize", "Relax", "Workout", "Focus"]
    cols = st.columns(len(moods))
    for col, mood in zip(cols, moods):
        with col:
            label = f"● {mood}" if ss.mood_filter == mood else mood
            if st.button(label, key=f"mood_chip_{mood}", use_container_width=True):
                ss.mood_filter = mood
                if mood == "All":
                    ss.last_query = ""
                else:
                    q = "trending nepali songs 2026" if mood == "Nepali Hits" else f"{mood} music mix"
                    ss.last_query = q
                    with st.spinner(f"Loading {mood}..."):
                        try:
                            ss.search_results = search_tracks(q, limit=SEARCH_LIMIT)
                        except Exception:
                            ss.search_results = []
                ss.page = "Home"
                st.rerun()


def render_ytm_grid(
    tracks: List[Dict[str, Any]],
    key_prefix: str,
    cols_per_row: int = 4,
    show_play_count: bool = False,
) -> None:
    if not tracks:
        st.caption("No songs found here yet.")
        return

    fav_ids = {t.get("id") for t in st.session_state.favorites}
    for row_start in range(0, len(tracks), cols_per_row):
        row = tracks[row_start : row_start + cols_per_row]
        cols = st.columns(cols_per_row)
        for col, track in zip(cols, row):
            clean = normalize_track(track)
            if not clean:
                continue
            tid = clean["id"]
            is_fav = tid in fav_ids
            thumb = html.escape(clean["thumbnail"] or FALLBACK_THUMBNAIL)
            title = html.escape(clean["title"])
            artist = html.escape(clean["artist"])
            dur = format_duration(clean["duration"])
            plays = clean.get("play_count", 1)
            sub_line = (
                f"{artist} · {plays} {'play' if plays == 1 else 'plays'}"
                if show_play_count
                else f"Song · {artist} · {dur}"
            )

            with col:
                st.markdown(
                    f"""
                    <div class="ytm-card">
                        <div class="ytm-thumb-wrap">
                            <img src="{thumb}" alt="{title}" loading="lazy" />
                        </div>
                        <div class="ytm-card-title" title="{title}">{title}</div>
                        <div class="ytm-card-sub" title="{artist}">{sub_line}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                b_play, b_like = st.columns([3, 1])
                with b_play:
                    if st.button("▶ Play", key=f"{key_prefix}_play_{tid}", use_container_width=True):
                        open_song_page(clean, autoplay=True)
                with b_like:
                    if st.button("♥" if is_fav else "♡", key=f"{key_prefix}_fav_{tid}", use_container_width=True):
                        toggle_favorite(clean)
                        st.rerun()


def render_home_view() -> None:
    ss = st.session_state
    render_top_search_bar()
    render_mood_chips()
    st.markdown("<div style='height:14px;'></div>", unsafe_allow_html=True)

    if ss.last_query:
        st.markdown('<div class="ytm-section-eyebrow">TOP RESULTS</div>', unsafe_allow_html=True)
        st.markdown(
            f'<div class="ytm-section-title">Results for “{html.escape(ss.last_query)}”</div>',
            unsafe_allow_html=True,
        )
        render_ytm_grid(ss.search_results, key_prefix="ytm_search")
        return

    # 1. FIRST ON STARTUP: Trending Nepali Songs
    st.markdown('<div class="ytm-section-eyebrow">CHARTS · NEPAL</div>', unsafe_allow_html=True)
    st.markdown('<div class="ytm-section-title">Trending Nepali Songs</div>', unsafe_allow_html=True)
    trending_nepali = get_trending_nepali_tracks(limit=8)
    render_ytm_grid(trending_nepali, key_prefix="ytm_trending_nepali")

    st.markdown("<div style='height:22px;'></div>", unsafe_allow_html=True)

    # 2. BELOW: User's Most Listened Songs
    st.markdown('<div class="ytm-section-eyebrow">ON REPEAT · YOUR TOP PLAYS</div>', unsafe_allow_html=True)
    st.markdown('<div class="ytm-section-title">Your Most Listened Songs</div>', unsafe_allow_html=True)
    most_listened = get_most_listened_tracks(limit=8)
    if most_listened:
        render_ytm_grid(most_listened, key_prefix="ytm_most_listened", show_play_count=True)
    else:
        st.caption("Songs you play will automatically rank here by listen count.")

    if ss.favorites:
        st.markdown("<div style='height:22px;'></div>", unsafe_allow_html=True)
        st.markdown('<div class="ytm-section-eyebrow">SAVED IN LIBRARY</div>', unsafe_allow_html=True)
        st.markdown('<div class="ytm-section-title">Liked Music</div>', unsafe_allow_html=True)
        render_ytm_grid(ss.favorites[:8], key_prefix="ytm_home_liked")


def render_explore_view() -> None:
    render_top_search_bar()
    st.markdown("<div style='height:12px;'></div>", unsafe_allow_html=True)
    st.markdown('<div class="ytm-section-eyebrow">DISCOVER</div>', unsafe_allow_html=True)
    st.markdown('<div class="ytm-section-title">Moods & genres</div>', unsafe_allow_html=True)

    categories = [
        ("🇳🇵 Trending Nepali Hits", "trending nepali songs 2026 official"),
        ("🔥 Global Top Hits", "top hits music 2026"),
        ("🌙 Late Night Chill", "chill lofi beats night"),
        ("⚡ Workout & Energy", "high energy workout music"),
        ("🎹 Focus & Study", "instrumental focus piano music"),
        ("🎸 Nepali Lok & Folk", "nepali lok dohori hit songs 2026"),
    ]
    cols = st.columns(3)
    for idx, (label, q) in enumerate(categories):
        with cols[idx % 3]:
            if st.button(label, key=f"explore_cat_{idx}", use_container_width=True):
                st.session_state.last_query = q
                st.session_state.page = "Home"
                with st.spinner(f"Loading {label}..."):
                    try:
                        st.session_state.search_results = search_tracks(q, limit=SEARCH_LIMIT)
                    except Exception:
                        st.session_state.search_results = []
                st.rerun()


def render_library_view() -> None:
    ss = st.session_state
    render_top_search_bar()
    st.markdown("<div style='height:12px;'></div>", unsafe_allow_html=True)
    st.markdown('<div class="ytm-section-eyebrow">AUTO PLAYLIST · PERSISTENT</div>', unsafe_allow_html=True)
    st.markdown(
        f'<div class="ytm-section-title">Liked Music ({len(ss.favorites)} songs)</div>',
        unsafe_allow_html=True,
    )
    if ss.favorites:
        if st.button("▶  Play All Liked Music", key="lib_play_all"):
            open_song_page(ss.favorites[0], autoplay=True)
        st.markdown("<div style='height:10px;'></div>", unsafe_allow_html=True)
        render_ytm_grid(ss.favorites, key_prefix="ytm_library_grid")
    else:
        st.info("Songs you like (♥) stay saved here permanently until you remove them.")


def render_song_watch_view() -> None:
    ss = st.session_state
    track = normalize_track(ss.current_track)
    if not track:
        ss.page = "Home"
        st.rerun()
        return

    fav_ids = {t.get("id") for t in ss.favorites}
    is_fav = track["id"] in fav_ids

    left_col, right_col = st.columns([5, 6], gap="large")

    with left_col:
        if st.button("← Back", key="watch_back_btn"):
            ss.page = "Home"
            st.rerun()

        thumb = html.escape(track["thumbnail"] or FALLBACK_THUMBNAIL)
        title = html.escape(track["title"])
        artist = html.escape(track["artist"])
        dur = format_duration(track["duration"])

        st.markdown(
            f"""
            <div class="ytm-watch-art">
                <img src="{thumb}" alt="{title}" />
                <div class="ytm-watch-title">{title}</div>
                <div class="ytm-watch-artist">{artist} · {dur}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        c1, c2, c3, c4 = st.columns(4)
        with c1:
            if st.button("♥ Liked" if is_fav else "♡ Like", key="watch_like", use_container_width=True):
                toggle_favorite(track)
                st.rerun()
        with c2:
            if st.button("⏸ Pause" if ss.is_playing else "▶ Play", key="watch_toggle", use_container_width=True):
                ss.is_playing = not ss.is_playing
                ss.player_seq += 1
                st.rerun()
        with c3:
            if st.button("⏭ Next", key="watch_next", use_container_width=True):
                step_track(1)
        with c4:
            if st.button("⏹ Stop", key="watch_stop", use_container_width=True):
                stop_playback()

    with right_col:
        t_col1, t_col2 = st.columns(2)
        with t_col1:
            up_label = "● UP NEXT" if ss.watch_tab == "UP NEXT" else "UP NEXT"
            if st.button(up_label, key="tab_up_next", use_container_width=True):
                ss.watch_tab = "UP NEXT"
                st.rerun()
        with t_col2:
            rel_label = "● RELATED" if ss.watch_tab == "RELATED" else "RELATED"
            if st.button(rel_label, key="tab_related", use_container_width=True):
                ss.watch_tab = "RELATED"
                st.rerun()

        st.markdown("<div style='height:6px;'></div>", unsafe_allow_html=True)

        if ss.watch_tab == "RELATED":
            tid = track["id"]
            if tid not in ss.related_cache:
                with st.spinner("Finding related songs..."):
                    ss.related_cache[tid] = get_related_tracks(
                        artist=track["artist"],
                        title=track["title"],
                        exclude_id=tid,
                        limit=12,
                    )
            queue_list = ss.related_cache.get(tid, [])
            if not queue_list:
                st.caption("No related tracks found for this song.")
        else:
            recs = ensure_recommendations(track)
            queue_list = [track] + [t for t in recs if t.get("id") != track["id"]][:15]

        for idx, item in enumerate(queue_list):
            q_clean = normalize_track(item)
            if not q_clean:
                continue
            is_active = q_clean["id"] == track["id"]
            row_cls = "ytm-queue-row active" if is_active else "ytm-queue-row"
            q_thumb = html.escape(q_clean["thumbnail"] or FALLBACK_THUMBNAIL)
            q_title = html.escape(q_clean["title"])
            q_artist = html.escape(q_clean["artist"])
            q_dur = format_duration(q_clean["duration"])

            rc1, rc2 = st.columns([6, 1])
            with rc1:
                st.markdown(
                    f"""
                    <div class="{row_cls}">
                        <img class="ytm-queue-thumb" src="{q_thumb}" alt="{q_title}" />
                        <div class="ytm-queue-meta">
                            <div class="ytm-queue-title">{'🔊 ' if is_active else ''}{q_title}</div>
                            <div class="ytm-queue-sub">{q_artist} · {q_dur}</div>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            with rc2:
                if not is_active:
                    if st.button("▶", key=f"q_play_{ss.watch_tab}_{idx}_{q_clean['id']}", use_container_width=True):
                        open_song_page(q_clean, autoplay=True)


def main() -> None:
    init_state()
    ensure_storage_ready()
    apply_player_sync()

    if st.button("player-sync", key="player_sync_btn"):
        st.rerun()

    render_sidebar()

    page = st.session_state.page
    if page == "Song Page":
        render_song_watch_view()
    elif page == "Explore":
        render_explore_view()
    elif page == "Library":
        render_library_view()
    else:
        render_home_view()

    render_player()


if __name__ == "__main__":
    main()
