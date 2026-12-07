"""Stage checkpoints: a finished stage is skipped on re-run, unless its inputs changed.

The signature hashes the relevant config values plus each input file's size and mtime,
so overwriting the keyword list (same path, new content) invalidates the checkpoint.
"""
from __future__ import annotations

import hashlib
import json
import pickle
from pathlib import Path


def signature(cfg: dict, keys: list[str], file_keys: list[str] = ()) -> str:
    payload = {k: cfg.get(k) for k in keys}
    for fk in file_keys:
        p = Path(cfg[fk])
        payload[f"_file_{fk}"] = f"{p}:{p.stat().st_mtime_ns}:{p.stat().st_size}" if p.exists() else "missing"
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()


def _path(out_dir: Path, run_id: str, stage: str) -> Path:
    d = Path(out_dir) / ".checkpoints"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{run_id}_{stage}.pkl"


def save(out_dir, run_id, stage, obj, sig: str) -> None:
    with open(_path(out_dir, run_id, stage), "wb") as f:
        pickle.dump({"signature": sig, "obj": obj}, f)


def load(out_dir, run_id, stage, sig: str):
    p = _path(out_dir, run_id, stage)
    if not p.exists():
        return None
    with open(p, "rb") as f:
        payload = pickle.load(f)
    return payload["obj"] if payload["signature"] == sig else None
