"""Pre-checks that must pass before the weekly processing starts.

  0. keyword list (wide sheet)  -> long format           checkpointed on the file's content
  1. validation gate            keyword list vs collected data, 100% match on keys
  2. YouTube pre-check          every cited YouTube link resolves to a channel

Each gate passes or stops the run with a report people can fix from.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd

from . import checkpoint, schema_detect, validate, yt_precheck
from .keyword_list import to_long


def _section(title: str, log) -> None:
    log(f"\n{'=' * 60}\n {title}\n{'=' * 60}")


def run(cfg: dict, con: sqlite3.Connection, log=print) -> dict:
    out = Path(cfg["output_dir"])
    out.mkdir(parents=True, exist_ok=True)
    run_id = f"{cfg['run_name']}_{cfg['date'].replace('-', '')}"

    _section("0. Keyword list -> long format", log)
    sig = checkpoint.signature(cfg, ["date"], ["keyword_list"])
    kl = checkpoint.load(out, run_id, "keyword_long", sig)
    if kl is None:
        kl = to_long(pd.read_csv(cfg["keyword_list"]))
        checkpoint.save(out, run_id, "keyword_long", kl, sig)
    else:
        log("  checkpoint: keyword list unchanged, reused")
    log(kl.groupby(["company", "language_code"]).size().rename("keywords").to_string())

    _section("1. Validation gate (keyword list vs collected data)", log)
    table = cfg["compare_table"]
    schema = schema_detect.detect(con, table, cfg["date"], cfg["product_lines"][0],
                                  kl.keyword.head(20).tolist(), cache_path=out / "schema_cache.json")
    log(f"  detected columns: {schema}")
    collected = validate.load_collected(con, table, schema, cfg["date"], cfg["product_lines"])
    validate.gate(kl, collected, out / f"KeywordMismatch_{run_id}.csv")
    log(f"  PASS: {len(kl)} keywords match 100%")

    _section("2. YouTube channel pre-check", log)
    yt = yt_precheck.precheck(con, table, cfg["url_col"], pd.read_csv(cfg["yt_mapping"]))
    yt_precheck.gate(yt, out / f"YtChannelReview_{run_id}.csv")
    log(f"  PASS: {len(yt)} distinct YouTube links, all mapped to a channel")
    return {"run_id": run_id, "keywords": len(kl), "yt_links": len(yt)}
