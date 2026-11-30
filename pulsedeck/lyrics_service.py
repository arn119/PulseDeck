"""Synced lyrics fetcher & LRC line/word-level timestamp engine for Spotify Live Lyrics."""

from __future__ import annotations

import json
import re
import threading
import urllib.parse
import urllib.request
from typing import Any

_CACHE_LOCK = threading.Lock()
_LYRICS_CACHE: dict[str, dict[str, Any]] = {}

_LRC_LINE_RE = re.compile(r"\[(\d{1,2}):(\d{2})(?:\.(\d{1,3}))?\]")
_ENHANCED_WORD_RE = re.compile(r"<(\d{1,2}):(\d{2})(?:\.(\d{1,3}))?>\s*([^<]+)")


def _parse_ts(m_str: str, s_str: str, ms_str: str | None) -> float:
    mins = int(m_str)
    secs = int(s_str)
    frac = 0.0
    if ms_str:
        frac = int(ms_str) / (10 ** len(ms_str))
    return mins * 60.0 + secs + frac


def _build_word_timings(text: str, start_sec: float, end_sec: float) -> list[dict[str, Any]]:
    """Generate per-word timestamps either from Enhanced LRC tags or proportional character timing."""
    enhanced = list(_ENHANCED_WORD_RE.finditer(text))
    if enhanced:
        words: list[dict[str, Any]] = []
        for idx, m in enumerate(enhanced):
            w_start = _parse_ts(m.group(1), m.group(2), m.group(3))
            w_text = m.group(4).strip()
            if not w_text:
                continue
            w_end = (
                _parse_ts(enhanced[idx + 1].group(1), enhanced[idx + 1].group(2), enhanced[idx + 1].group(3))
                if idx + 1 < len(enhanced)
                else max(w_start + 0.35, end_sec)
            )
            words.append({"text": w_text, "start": round(w_start, 3), "end": round(max(w_start + 0.08, w_end), 3)})
        if words:
            return words

    tokens = [tok for tok in re.split(r"\s+", text.strip()) if tok]
    if not tokens:
        return []

    span = max(0.6, min(max(0.8, end_sec - start_sec), max(2.2, len(text) * 0.085)))
    weights = [max(1, len(re.sub(r"[^\w]", "", tok)) or len(tok)) for tok in tokens]
    total_w = max(1, sum(weights))
    cur = start_sec
    out: list[dict[str, Any]] = []
    for tok, w in zip(tokens, weights):
        dur = span * (w / total_w)
        out.append({"text": tok, "start": round(cur, 3), "end": round(cur + dur, 3)})
        cur += dur
    return out


def parse_lrc_with_words(synced_lrc: str = "", plain_lyrics: str = "", duration_sec: float = 0.0) -> dict[str, Any]:
    """Parse LRC text into structured sentences with per-word highlight timestamps."""
    raw_entries: list[tuple[float, str]] = []
    if synced_lrc:
        for raw_line in synced_lrc.splitlines():
            matches = list(_LRC_LINE_RE.finditer(raw_line))
            if not matches:
                continue
            lyric_text = _LRC_LINE_RE.sub("", raw_line).strip()
            # Clean enhanced tags when storing clean display sentence, keeping raw for word parser
            clean_text = _ENHANCED_WORD_RE.sub(lambda m: m.group(4), lyric_text).strip()
            for m in matches:
                ts = _parse_ts(m.group(1), m.group(2), m.group(3))
                raw_entries.append((ts, lyric_text if "<" in lyric_text else clean_text))

    raw_entries.sort(key=lambda item: item[0])
    lines: list[dict[str, Any]] = []
    for idx, (ts, text_or_enh) in enumerate(raw_entries):
        next_ts = raw_entries[idx + 1][0] if idx + 1 < len(raw_entries) else (duration_sec if duration_sec > ts else ts + 4.5)
        clean_display = _ENHANCED_WORD_RE.sub(lambda m: m.group(4), text_or_enh).strip()
        if not clean_display:
            clean_display = "♪"
        words = _build_word_timings(text_or_enh, ts, next_ts)
        lines.append(
            {
                "time": round(ts, 3),
                "end": round(max(ts + 0.5, next_ts), 3),
                "text": clean_display,
                "words": words,
            }
        )

    if lines:
        return {
            "ok": True,
            "synced": True,
            "lines": lines,
            "plain": plain_lyrics or "\n".join(item["text"] for item in lines),
        }

    plain_lines = [ln.strip() for ln in (plain_lyrics or "").splitlines() if ln.strip()]
    return {
        "ok": True,
        "synced": False,
        "lines": [{"time": 0.0, "end": 0.0, "text": ln, "words": []} for ln in plain_lines],
        "plain": plain_lyrics or "",
    }


def _http_get_json(url: str, timeout: float = 4.0) -> Any:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "PulseDeck/2.0 (https://github.com/pulsedeck/PulseDeck)", "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _clean_track_query(artist: str, title: str) -> tuple[str, str]:
    clean_title = re.sub(r"\s*[\(\[](feat\.?|ft\.?|with|remaster(?:ed)?|live|edit)[^\)\]]*[\)\]]", "", title, flags=re.IGNORECASE).strip()
    clean_artist = artist.split(",")[0].strip()
    return clean_artist or artist.strip(), clean_title or title.strip()


def get_lyrics_for_track(artist: str, title: str, duration_sec: float = 0.0) -> dict[str, Any]:
    """Fetch and cache synced LRC lyrics (line + word timestamps) for an artist/title pair."""
    a_clean, t_clean = _clean_track_query(artist or "", title or "")
    if not t_clean:
        return {"ok": False, "synced": False, "lines": [], "plain": "", "error": "Kein Titel aktiv"}

    cache_key = f"{a_clean.lower()}::{t_clean.lower()}"
    with _CACHE_LOCK:
        cached = _LYRICS_CACHE.get(cache_key)
    if cached is not None:
        return dict(cached)

    synced_raw = ""
    plain_raw = ""
    found_duration = float(duration_sec or 0.0)
    source = "none"

    # 1. Exact lookup on lrclib.net
    try:
        params: dict[str, Any] = {"artist_name": a_clean, "track_name": t_clean}
        if duration_sec and duration_sec > 5:
            params["duration"] = int(round(duration_sec))
        url = "https://lrclib.net/api/get?" + urllib.parse.urlencode(params)
        data = _http_get_json(url, timeout=4.0)
        if isinstance(data, dict):
            synced_raw = str(data.get("syncedLyrics") or "")
            plain_raw = str(data.get("plainLyrics") or "")
            if data.get("duration"):
                found_duration = float(data["duration"])
            if synced_raw or plain_raw:
                source = "lrclib"
    except Exception:
        pass

    # 2. Fallback fuzzy search on lrclib.net
    if not synced_raw:
        try:
            q = f"{a_clean} {t_clean}".strip()
            url = "https://lrclib.net/api/search?" + urllib.parse.urlencode({"q": q})
            hits = _http_get_json(url, timeout=4.0)
            if isinstance(hits, list) and hits:
                # Prefer entries with syncedLyrics and closest duration
                synced_hits = [h for h in hits if isinstance(h, dict) and h.get("syncedLyrics")]
                pool = synced_hits or [h for h in hits if isinstance(h, dict) and h.get("plainLyrics")]
                if pool:
                    if duration_sec > 5:
                        pool.sort(key=lambda h: abs(float(h.get("duration") or duration_sec) - duration_sec))
                    best = pool[0]
                    synced_raw = str(best.get("syncedLyrics") or "")
                    plain_raw = str(best.get("plainLyrics") or plain_raw)
                    if best.get("duration"):
                        found_duration = float(best["duration"])
                    source = "lrclib-search"
        except Exception:
            pass

    parsed = parse_lrc_with_words(synced_raw, plain_raw, duration_sec=found_duration)
    parsed["artist"] = artist
    parsed["title"] = title
    parsed["source"] = source
    parsed["lyrics_key"] = f"{artist.strip()}::{title.strip()}".lower()

    with _CACHE_LOCK:
        if len(_LYRICS_CACHE) > 64:
            _LYRICS_CACHE.pop(next(iter(_LYRICS_CACHE)))
        _LYRICS_CACHE[cache_key] = parsed
    return dict(parsed)
