"""轮换 A/B/C/D 生成器测试（规格 §5 步骤 8 的验证方式）。"""

from __future__ import annotations

import random

import pytest

from codgen.rotate import (
    gen_add_sub,
    gen_arithmetic_shift,
    gen_circular_shift,
    gen_logical_shift,
    gen_rotate_a,
)

N_RANDOM = 200


def _assert_ok(item):
    assert item.check() is True, item.id
    assert item.stem.strip()
    assert item.answer.strip()


# ---------------- 轮换 A ----------------


@pytest.mark.parametrize("seed", range(N_RANDOM))
def test_rotate_a_random(seed):
    _assert_ok(gen_rotate_a(random.Random(seed)))


@pytest.mark.parametrize(
    "gen",
    [gen_logical_shift, gen_arithmetic_shift, gen_circular_shift, gen_add_sub],
)
@pytest.mark.parametrize("seed", range(60))
def test_rotate_a_subtypes(gen, seed):
    _assert_ok(gen(random.Random(seed)))


def test_shift_covers_both_directions():
    dirs = set()
    for seed in range(200):
        for gen in (gen_logical_shift, gen_arithmetic_shift, gen_circular_shift):
            item = gen(random.Random(seed))
            dirs.add(item.id.rsplit(":", 1)[1])
    assert dirs == {"L", "R"}


def test_arith_shift_covers_all_code_kinds():
    """负数算术移位须覆盖 原/反/补 三种码制（规格 §4.3：RA 去重键含码制维度）。"""
    kinds = set()
    for seed in range(600):
        item = gen_arithmetic_shift(random.Random(seed))
        parts = item.id.split(":")
        kinds.add(f"{parts[3]}:{parts[4]}")  # pos:any 或 neg:原/反/补
    assert "pos:any" in kinds
    assert {"neg:原", "neg:反", "neg:补"} <= kinds


def test_add_sub_covers_overflow_and_no_overflow():
    seen = set()
    for seed in range(600):
        item = gen_add_sub(random.Random(seed))
        seen.add("**无溢出**" in item.answer)
    assert seen == {True, False}


def test_add_sub_both_overflow_directions_forced():
    """规格 §4.7：正溢出与负溢出各须出现。"""
    labels = set()
    for seed in range(800):
        item = gen_add_sub(random.Random(seed))
        if "**正溢出**" in item.answer:
            labels.add("正溢出")
        if "**负溢出**" in item.answer:
            labels.add("负溢出")
    assert labels == {"正溢出", "负溢出"}


def test_add_sub_two_overflow_methods_agree():
    """两种溢出检测法结论必须一致 —— 规格 §4.4 轮换 A 校验 6（交叉验证）。

    若只实现一种判据，check() 内部的断言会让这条测试失败。
    """
    for seed in range(300):
        _assert_ok(gen_add_sub(random.Random(seed)))
