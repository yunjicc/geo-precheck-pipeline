import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from precheck import checkpoint, schema_detect, validate, yt_precheck  # noqa: E402
from precheck.keyword_list import parse_header, to_long  # noqa: E402
from precheck.reference import KeywordListMismatchError  # noqa: E402


# ── keyword list headers ─────────────────────────────────────────────────────
@pytest.mark.parametrize("header,expected", [
    ("Nova EN", ("Nova", "en")), ("NOVA_jp", ("Nova", "ja")), ("orbit-KO", ("Orbit", "ko")),
    ("Orbit es(mx)", ("Orbit", "es_mx")), ("Category", None), ("No", None), ("Nova Orbit EN", None),
])
def test_parse_header(header, expected):
    assert parse_header(header) == expected


def test_swiss_rule_copies_german_when_no_swiss_column():
    long = to_long(pd.DataFrame({"Nova DE": ["handy"], "Nova EN": ["phone"]}))
    assert set(long.language_code) == {"de", "de_ch", "en"}


def test_swiss_rule_respects_an_explicit_swiss_column():
    long = to_long(pd.DataFrame({"Nova DE": ["handy"], "Nova de(ch)": ["natel"]}))
    assert long[long.language_code == "de_ch"].keyword.tolist() == ["natel"]


# ── schema detection ─────────────────────────────────────────────────────────
def odd_table():
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE partner (snapshot TEXT, product_line TEXT, prompt_text TEXT, prompt_type TEXT, "
                "mkt TEXT, brands TEXT, note TEXT)")
    con.executemany("INSERT INTO partner VALUES (?,?,?,?,?,?,?)", [
        ("2026-10-11", "Nova Fold", "best foldable phone", "generic", "us", "Nova, Orbit", "x"),
        ("2026-10-11", "Nova Fold", "가장 좋은 폴더블폰", "generic", "kr", "Nova Fold", "x"),
    ])
    return con


def test_detects_unfamiliar_columns_by_name_then_value():
    s = schema_detect.detect(odd_table(), "partner", "2026-10-11", "Nova Fold", ["best foldable phone"])
    assert s == {"date_col": "snapshot", "filter_col": "product_line", "keyword_col": "prompt_text",
                 "language_col": "mkt", "language_from_country": True}


def test_list_column_is_never_chosen_as_filter():
    # `brands` also contains the exact value "Nova Fold" in one row, but other rows are comma lists
    assert schema_detect.find_filter_column(odd_table(), "partner", "Nova Fold") == "product_line"


def test_refuses_to_guess_when_ambiguous():
    con = odd_table()
    con.execute("UPDATE partner SET note = '2026-10-11'")
    with pytest.raises(schema_detect.SchemaDetectError, match="date column"):
        schema_detect.find_date_column(con, "partner", "2026-10-11")


def test_schema_is_cached(tmp_path):
    cache = tmp_path / "cache.json"
    schema_detect.detect(odd_table(), "partner", "2026-10-11", "Nova Fold", ["best foldable phone"], cache)
    empty = sqlite3.connect(":memory:")            # second call must not need the data at all
    assert schema_detect.detect(empty, "partner", "x", "y", [], cache)["keyword_col"] == "prompt_text"


# ── validation gate ──────────────────────────────────────────────────────────
def test_gate_stops_on_difference_in_either_direction(tmp_path):
    kl = pd.DataFrame({"company": ["Nova", "Nova"], "language_code": ["en", "en"], "keyword": ["a", "b"]})
    data = pd.DataFrame({"company": ["Nova", "Nova"], "language_code": ["en", "en"], "keyword": ["A", "c"]})
    with pytest.raises(KeywordListMismatchError):
        validate.gate(kl, data, tmp_path / "r.csv")
    assert sorted(pd.read_csv(tmp_path / "r.csv").side) == ["only in collected data", "only in keyword list"]


def test_gate_passes_on_exact_match(tmp_path):
    kl = pd.DataFrame({"company": ["Nova"], "language_code": ["en"], "keyword": ["a"]})
    validate.gate(kl, kl.copy(), tmp_path / "r.csv")


# ── YouTube ──────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("url,key", [
    ("https://www.youtube.com/watch?v=abc123&t=10", ("video", "abc123")),
    ("https://youtu.be/abc123?si=x", ("video", "abc123")),
    ("https://m.youtube.com/shorts/abc123", ("video", "abc123")),
    ("https://www.youtube.com/@NovaOfficial/videos", ("handle", "@novaofficial")),
    ("https://www.youtube.com/channel/UCxyz", ("channel", "UCxyz")),
    ("https://techsite.example/watch?v=abc", None),
])
def test_youtube_canonical_key(url, key):
    assert yt_precheck.canonical_key(url) == key


def test_resolver_fills_unmapped_video():
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE t (link TEXT)")
    con.execute("INSERT INTO t VALUES ('https://youtu.be/new1')")
    empty = pd.DataFrame(columns=["key_type", "key", "channel"])
    res = yt_precheck.precheck(con, "t", "link", empty, resolver=lambda url: "@Found")
    assert res.loc[0, "channel"] == "@Found" and res.loc[0, "source"] == "resolver"


# ── checkpoints ──────────────────────────────────────────────────────────────
def test_checkpoint_invalidated_when_input_file_changes(tmp_path):
    f = tmp_path / "kl.csv"
    f.write_text("a")
    cfg = {"keyword_list": f, "date": "2026-10-11"}
    sig = checkpoint.signature(cfg, ["date"], ["keyword_list"])
    checkpoint.save(tmp_path, "run", "stage", {"ok": 1}, sig)
    assert checkpoint.load(tmp_path, "run", "stage", sig) == {"ok": 1}
    time.sleep(0.01)
    f.write_text("ab")
    assert checkpoint.load(tmp_path, "run", "stage", checkpoint.signature(cfg, ["date"], ["keyword_list"])) is None


# ── end to end ───────────────────────────────────────────────────────────────
@pytest.mark.parametrize("scenario,code", [("ok", 0), ("mismatch", 1), ("yt", 1)])
def test_demo_scenarios(scenario, code):
    r = subprocess.run([sys.executable, str(ROOT / "run_demo.py"), "--scenario", scenario],
                       capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == code, r.stdout + r.stderr
