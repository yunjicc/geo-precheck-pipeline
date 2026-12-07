"""Find the date / filter / keyword / language columns of any comparison table.

Comparison tables differ by source (`query` vs `prompt_text`, `country_code` vs `mkt`).
Rule for every role: **look at column names first; if that is not decisive, look at values.**
Each lookup must return exactly one column, otherwise it stops with a clear error instead of
guessing. Results are cached per table so later runs skip the scan.
"""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path

from .reference import COUNTRY_TO_LANG


class SchemaDetectError(ValueError):
    pass


def columns(con: sqlite3.Connection, table: str) -> list[tuple[str, str]]:
    return [(r[1], (r[2] or "").upper()) for r in con.execute(f'PRAGMA table_info("{table}")')]


def _exists(con, table, col, values) -> bool:
    q = ",".join("?" for _ in values)
    sql = f'SELECT EXISTS(SELECT 1 FROM "{table}" WHERE "{col}" IN ({q}))'
    return bool(con.execute(sql, list(values)).fetchone()[0])


def _has_list_values(con, table, col) -> bool:
    """A free-text list column ("Nova, Orbit") is never a category filter."""
    return bool(con.execute(f'SELECT EXISTS(SELECT 1 FROM "{table}" WHERE "{col}" LIKE \'%,%\')').fetchone()[0])


def _one(hits: list[str], role: str, table: str) -> str:
    if len(hits) != 1:
        raise SchemaDetectError(f"{table}: {role} column — found {len(hits)} candidates {hits}, need exactly 1")
    return hits[0]


def find_date_column(con, table, date_value: str) -> str:
    cols = columns(con, table)
    typed = [c for c, t in cols if t == "DATE"]
    if len(typed) == 1:
        return typed[0]
    text_cols = [c for c, t in cols if t in ("TEXT", "")]
    return _one([c for c in text_cols if _exists(con, table, c, [date_value])], "date", table)


def find_filter_column(con, table, filter_value: str) -> str:
    text_cols = [c for c, t in columns(con, table) if t in ("TEXT", "")]
    single = [c for c in text_cols if not _has_list_values(con, table, c)]
    return _one([c for c in single if _exists(con, table, c, [filter_value])], "filter", table)


def find_keyword_column(con, table, sample_keywords: list[str]) -> str:
    cols = columns(con, table)
    by_name = [c for c, _ in cols if re.search(r"keyword|query|prompt", c, re.I)]
    if len(by_name) == 1:
        return by_name[0]
    pool = by_name or [c for c, t in cols if t in ("TEXT", "")]
    return _one([c for c in pool if _exists(con, table, c, sample_keywords)], "keyword", table)


def find_language_column(con, table) -> dict:
    cols = columns(con, table)
    names = [c for c, _ in cols]
    lang = [c for c in names if re.search("lang", c, re.I)]
    if len(lang) == 1:
        return {"column": lang[0], "from_country": False}
    country = [c for c in names if re.search("country", c, re.I)]
    if len(country) == 1:
        return {"column": country[0], "from_country": True}
    text_cols = [c for c, t in cols if t in ("TEXT", "")]
    hit = _one([c for c in text_cols if _exists(con, table, c, list(COUNTRY_TO_LANG))], "language/country", table)
    return {"column": hit, "from_country": True}


def detect(con, table, date_value, filter_value, sample_keywords, cache_path: Path | None = None) -> dict:
    cache = json.loads(cache_path.read_text()) if cache_path and cache_path.exists() else {}
    if table in cache:
        return cache[table]
    lang = find_language_column(con, table)
    schema = {
        "date_col": find_date_column(con, table, date_value),
        "filter_col": find_filter_column(con, table, filter_value),
        "keyword_col": find_keyword_column(con, table, sample_keywords),
        "language_col": lang["column"],
        "language_from_country": lang["from_country"],
    }
    if cache_path:
        cache[table] = schema
        cache_path.write_text(json.dumps(cache, indent=2))
    return schema
