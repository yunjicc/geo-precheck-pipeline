"""Stage 2 — YouTube channel mapping pre-check.

Channel-level metrics ("how often is the brand's own channel cited") need every cited
YouTube link resolved to a channel. Links come in many shapes; each is reduced to a
canonical key and looked up in a mapping table. Anything still unmapped stops the run
with a review sheet, before the expensive downstream processing starts.

In production, unmapped watch links were resolved automatically by reading the public
watch page; that resolver is pluggable here (`resolver=`) and off by default.
"""
from __future__ import annotations

import re
import sqlite3
from typing import Callable
from urllib.parse import parse_qs, urlparse

import pandas as pd

_YT_HOSTS = ("youtube.com", "youtu.be", "m.youtube.com", "www.youtube.com", "music.youtube.com")


class UnmappedChannelError(RuntimeError):
    pass


def canonical_key(url: str) -> tuple[str, str] | None:
    """Return ('video', id) | ('handle', '@name') | ('channel', 'UC…') | ('playlist', id) | None."""
    if not url:
        return None
    u = urlparse(url.strip())
    host = u.netloc.lower()
    if not any(host == h or host.endswith("." + h) for h in _YT_HOSTS):
        return None
    path = u.path.rstrip("/")
    if host.endswith("youtu.be"):
        return ("video", path.lstrip("/").split("/")[0]) if path else None
    if m := re.match(r"^/(?:shorts|live|embed)/([\w-]{6,})", path):
        return "video", m.group(1)
    if path == "/watch":
        vid = parse_qs(u.query).get("v", [""])[0]
        return ("video", vid) if vid else None
    if m := re.match(r"^/(@[\w.\-]+)", path):
        return "handle", m.group(1).lower()
    if m := re.match(r"^/channel/(UC[\w-]+)", path):
        return "channel", m.group(1)
    if path == "/playlist":
        return "playlist", parse_qs(u.query).get("list", [""])[0]
    return None


def precheck(con: sqlite3.Connection, table: str, url_col: str, mapping: pd.DataFrame,
             resolver: Callable[[str], str | None] | None = None) -> pd.DataFrame:
    """mapping columns: key_type, key, channel. Returns one row per distinct YouTube link."""
    urls = [r[0] for r in con.execute(f'SELECT DISTINCT "{url_col}" FROM "{table}" WHERE "{url_col}" IS NOT NULL')]
    lookup = {(t, k.lower() if t == "handle" else k): ch
              for t, k, ch in mapping[["key_type", "key", "channel"]].itertuples(index=False)}
    out = []
    for url in urls:
        key = canonical_key(url)
        if key is None:
            continue
        ktype, kval = key
        # handle/channel URLs already name the channel; video links need the mapping table
        channel = lookup.get(key, kval) if ktype in ("handle", "channel") else lookup.get(key)
        source = "mapping" if key in lookup else ("url" if channel else None)
        if channel is None and resolver and ktype == "video":
            channel, source = resolver(url), "resolver"
        out.append({"url": url, "key_type": ktype, "key": kval, "channel": channel,
                    "status": "ok" if channel else ("needs review" if ktype != "playlist" else "unsupported"),
                    "source": source})
    return pd.DataFrame(out, columns=["url", "key_type", "key", "channel", "status", "source"])


def gate(result: pd.DataFrame, review_path) -> None:
    result.to_csv(review_path, index=False, encoding="utf-8-sig")
    bad = result[result.status != "ok"]
    if not bad.empty:
        raise UnmappedChannelError(f"{len(bad)} YouTube link(s) without a channel — review {review_path}")
