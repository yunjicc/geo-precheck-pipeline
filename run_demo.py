"""Run the pre-checks on fictional inputs.

    python run_demo.py                       # both gates pass
    python run_demo.py --scenario mismatch   # one keyword edited by hand -> validation gate stops
    python run_demo.py --scenario yt         # one video without a channel -> pre-check stops
"""
import argparse
import sqlite3
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE / "src"))
from precheck import pipeline  # noqa: E402
from precheck.reference import KeywordListMismatchError  # noqa: E402
from precheck.yt_precheck import UnmappedChannelError  # noqa: E402

SD = HERE / "sample_data"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", choices=["ok", "mismatch", "yt"], default="ok")
    args = ap.parse_args()
    if not (SD / "collected.csv").exists():
        import runpy
        runpy.run_path(str(SD / "generate.py"), run_name="__main__")

    # stand-in for the warehouse table produced by the weekly ingestion
    con = sqlite3.connect(":memory:")
    df = pd.read_csv(SD / "collected.csv")
    cols = ", ".join(f'"{c}" TEXT' for c in df.columns)
    con.execute(f"CREATE TABLE collected ({cols})")
    con.executemany(f"INSERT INTO collected VALUES ({','.join('?' for _ in df.columns)})",
                    df.astype(object).where(df.notna(), None).values.tolist())

    out = HERE / "output"
    (out / "schema_cache.json").unlink(missing_ok=True)       # show detection every run
    cfg = {
        "run_name": "foldables",
        "date": "2026-10-11",
        "product_lines": ["Nova Fold", "Orbit Flip"],
        "compare_table": "collected",
        "url_col": "link",
        "keyword_list": SD / ("keyword_list_typo.csv" if args.scenario == "mismatch" else "keyword_list.csv"),
        "yt_mapping": SD / ("yt_mapping_incomplete.csv" if args.scenario == "yt" else "yt_mapping.csv"),
        "output_dir": out,
    }
    try:
        pipeline.run(cfg, con)
        print("\nALL PRE-CHECKS PASSED — safe to start the weekly processing")
    except (KeywordListMismatchError, UnmappedChannelError) as e:
        print(f"\nSTOPPED: {type(e).__name__}\n{e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
