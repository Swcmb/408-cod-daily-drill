"""progress.json 状态逻辑测试（规格 §5 步骤 3 的验证方式）。

覆盖：空状态、往返、原子写（不留 .tmp）、损坏恢复（.bak + 空状态重建）、
schema 版本不匹配、`--no-state`（enabled=False）不读写。
"""

from __future__ import annotations

import json

import pytest

from codgen.core import STATE_SCHEMA, Progress


def test_missing_file_starts_empty(tmp_path):
    p = Progress(tmp_path / "progress.json")
    assert p.day == 0
    assert len(p.seen) == 0
    assert not (tmp_path / "progress.json").exists()


def test_save_load_roundtrip(tmp_path):
    path = tmp_path / "progress.json"
    p = Progress(path)
    p.day = 7
    p.add(["M3:-51", "M3:+23", "M6:e0011:m00011"])
    p.save()

    q = Progress(path)
    assert q.day == 7
    assert q.seen == {"M3:-51", "M3:+23", "M6:e0011:m00011"}


def test_seen_is_sorted_on_disk(tmp_path):
    """写回时排序，保证 git diff 稳定。"""
    path = tmp_path / "progress.json"
    p = Progress(path)
    p.add(["z9", "a1", "m5"])
    p.save()
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["seen"] == ["a1", "m5", "z9"]
    assert data["schema"] == STATE_SCHEMA


def test_atomic_write_leaves_no_tmp(tmp_path):
    path = tmp_path / "progress.json"
    p = Progress(path)
    p.add(["x"])
    p.save()
    assert not (tmp_path / "progress.json.tmp").exists()


def test_utf8_no_bom_and_lf(tmp_path):
    """规格 §3.4：UTF-8 无 BOM、换行 LF。"""
    path = tmp_path / "progress.json"
    p = Progress(path)
    p.add(["M1:概念题-中文"])
    p.save()
    raw = path.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    assert b"\r\n" not in raw
    assert json.loads(raw.decode("utf-8"))["seen"] == ["M1:概念题-中文"]


def test_corrupt_file_backed_up_and_rebuilt(tmp_path):
    path = tmp_path / "progress.json"
    path.write_text("{ 这不是 JSON ", encoding="utf-8")

    p = Progress(path)
    assert p.day == 0
    assert len(p.seen) == 0
    assert (tmp_path / "progress.json.bak").exists()
    assert not path.exists()


def test_schema_mismatch_treated_as_corrupt(tmp_path):
    path = tmp_path / "progress.json"
    path.write_text(
        json.dumps({"schema": 999, "day": 3, "seen": ["a"]}), encoding="utf-8"
    )
    p = Progress(path)
    assert p.day == 0
    assert len(p.seen) == 0
    assert (tmp_path / "progress.json.bak").exists()


def test_disabled_does_not_read(tmp_path):
    path = tmp_path / "progress.json"
    p = Progress(path)
    p.day = 5
    p.add(["a"])
    p.save()

    q = Progress(path, enabled=False)
    assert q.day == 0
    assert len(q.seen) == 0


def test_disabled_does_not_write(tmp_path):
    path = tmp_path / "progress.json"
    q = Progress(path, enabled=False)
    q.add(["a"])
    q.save()
    assert not path.exists()


def test_contains_and_add():
    p = Progress(enabled=False)
    assert not p.contains("M3:-51")
    p.add(["M3:-51"])
    assert p.contains("M3:-51")
    p.add(["M3:-51"])
    assert len(p) == 1
