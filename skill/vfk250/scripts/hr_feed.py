#!/usr/bin/env python3
"""Latest-only live HR sample.

One small file, overwritten atomically on every beat. No session history, no
growing JSONL trace — readers only ever see the newest heart rate and its time.
"""
from __future__ import annotations

import json
import os
import time

DEFAULT_PATH = os.path.expanduser(
    os.environ.get("K250_HR_TRACE", "~/.cache/k250/hr-live.json")
)


def write_hr(path: str, hr: int) -> None:
    """Atomically replace the file with the current sample."""
    path = os.path.expanduser(path)
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    obj = {"hr": int(hr), "t": round(time.time(), 3)}
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def read_hr(path: str) -> tuple[float | None, float | None]:
    """Return (hr, age_seconds), or (None, None) if missing/unreadable."""
    try:
        with open(os.path.expanduser(path), encoding="utf-8") as fh:
            rec = json.load(fh)
        return float(rec["hr"]), time.time() - float(rec.get("t", 0))
    except Exception:
        return None, None
