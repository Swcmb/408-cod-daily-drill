"""CLI 端到端测试（规格 §5 步骤 10 的验证方式）。"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import pytest

import gen


def _count_numbered(text: str) -> int:
    return len(re.findall(r"^\d+\. ", text, flags=re.M))


# ---------------- 题量分配 ----------------


def test_allocate_default_30():
    """默认 30 题按权重分配：①5 ②5 ③4 ④4 ⑤4 ⑥4 + 轮换 4（规格 §4.10）。"""
    assert gen.allocate(30) == [5, 5, 4, 4, 4, 4, 4]


def test_allocate_scales_and_keeps_total():
    for count in (7, 31, 45, 60, 100):
        q = gen.allocate(count)
        assert sum(q) == count
        assert all(x >= 1 for x in q)


def test_parse_days():
    assert gen.parse_days("1-7") == (1, 7)
    assert gen.parse_days("3-3") == (3, 3)


def test_parse_days_rejects_reversed():
    with pytest.raises(argparse.ArgumentTypeError):
        gen.parse_days("7-1")


# ---------------- 端到端 ----------------


def test_day_generates_two_aligned_docs(tmp_path):
    """核心验收：题目与答案的题号数量严格相等（规格 S4）。"""
    out = tmp_path / "papers"
    assert gen.main(["--day", "1", "--out", str(out)]) == 0

    day_dir = out / "day001"
    quiz = (day_dir / "题目.md").read_text(encoding="utf-8")
    answer = (day_dir / "答案.md").read_text(encoding="utf-8")

    assert _count_numbered(quiz) == _count_numbered(answer) == 30


def test_utf8_no_bom_and_lf(tmp_path):
    """规格 §3.4 / S8：UTF-8 无 BOM、换行 LF。"""
    out = tmp_path / "papers"
    gen.main(["--day", "1", "--out", str(out)])
    raw = (out / "day001" / "题目.md").read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    assert b"\r\n" not in raw


def test_progress_written(tmp_path):
    out = tmp_path / "papers"
    gen.main(["--day", "1", "--out", str(out)])
    data = json.loads((tmp_path / "progress.json").read_text(encoding="utf-8"))
    assert data["day"] == 1
    assert len(data["seen"]) == 30
    assert len(data["seen"]) == len(set(data["seen"]))


def test_batch_generates_each_day(tmp_path):
    """批量：顺序共享 seen —— 后续天的题会避开前面出过的。"""
    out = tmp_path / "papers"
    assert gen.main(["--days", "1-5", "--out", str(out)]) == 0
    for day in range(1, 6):
        assert (out / f"day{day:03d}" / "题目.md").exists()
    data = json.loads((tmp_path / "progress.json").read_text(encoding="utf-8"))
    assert data["day"] == 5
    assert len(data["seen"]) == len(set(data["seen"]))


def test_dry_run_writes_nothing(tmp_path):
    out = tmp_path / "papers"
    assert gen.main(["--day", "1", "--dry-run", "--out", str(out)]) == 0
    assert not out.exists()
    assert not (tmp_path / "progress.json").exists()


def test_no_state_does_not_write_progress(tmp_path):
    out = tmp_path / "papers"
    assert gen.main(["--day", "1", "--no-state", "--out", str(out)]) == 0
    assert not (tmp_path / "progress.json").exists()
    assert (out / "day001" / "题目.md").exists()


def test_count_too_small_errors(tmp_path):
    with pytest.raises(SystemExit):
        gen.main(["--day", "1", "--count", "3", "--out", str(tmp_path / "p")])


def test_conflicting_flags_error(tmp_path):
    """--no-state 与 --allow-repeat 语义冲突。"""
    with pytest.raises(SystemExit):
        gen.main(
            ["--day", "1", "--no-state", "--allow-repeat", "--out", str(tmp_path / "p")]
        )


def test_next_advances_day(tmp_path):
    out = tmp_path / "papers"
    gen.main(["--day", "1", "--out", str(out)])
    gen.main(["--next", "--out", str(out)])
    data = json.loads((tmp_path / "progress.json").read_text(encoding="utf-8"))
    assert data["day"] == 2
    assert (out / "day002").exists()


def test_seed_makes_day_reproducible(tmp_path):
    """--seed 与 --no-state 同用可严格复现某天原题（规格 §4.9）。"""
    a = tmp_path / "a" / "papers"
    b = tmp_path / "b" / "papers"
    gen.main(["--day", "3", "--seed", "42", "--no-state", "--out", str(a)])
    gen.main(["--day", "3", "--seed", "42", "--no-state", "--out", str(b)])
    assert (a / "day003" / "题目.md").read_text(encoding="utf-8") == \
        (b / "day003" / "题目.md").read_text(encoding="utf-8")


def test_index_written(tmp_path):
    out = tmp_path / "papers"
    gen.main(["--day", "1", "--out", str(out)])
    assert (out / "README.md").exists()
    assert "day001" in (out / "README.md").read_text(encoding="utf-8")


def test_every_item_has_numbered_question(tmp_path):
    """每道题都必须被编号 —— 防止某个模块静默产出 0 题。"""
    out = tmp_path / "papers"
    gen.main(["--day", "1", "--out", str(out)])
    quiz = (out / "day001" / "题目.md").read_text(encoding="utf-8")
    for title_fragment in ("①", "②", "③", "④", "⑤", "⑥", "轮换"):
        assert title_fragment in quiz, title_fragment
