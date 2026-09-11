"""②③④ 生成器测试（规格 §5 步骤 6 的验证方式）。

每模块 200 组随机参数 + 边界定向用例，``check()`` 零失败。
"""

from __future__ import annotations

import random

import pytest

from codgen.modules import (
    C_TYPES,
    c_convert,
    format_radix,
    gen_c_type,
    gen_code_convert,
    gen_radix,
    gen_truth_to_codes,
)

N_RANDOM = 200


def _assert_ok(item):
    assert item.check() is True, item.id
    assert item.stem.strip()
    assert item.answer.strip()


# ---------------- ②a 进制互转 ----------------


@pytest.mark.parametrize("seed", range(N_RANDOM))
def test_radix_random(seed):
    _assert_ok(gen_radix(random.Random(seed)))


def test_radix_covers_all_ordered_pairs():
    seen = set()
    for seed in range(400):
        item = gen_radix(random.Random(seed))
        seen.add(item.id.split(":")[1])
    assert len(seen) == 12  # 4 个源进制 × 3 个目标进制


def test_radix_boundary_values_reachable():
    """值 0 与 255 必须能出到，且校验通过。"""
    found = set()
    for seed in range(3000):
        item = gen_radix(random.Random(seed))
        found.add(int(item.id.rsplit(":", 1)[1]))
    assert 0 in found and 255 in found


def test_format_radix_charsets():
    assert format_radix(255, 2) == "11111111"
    assert format_radix(255, 8) == "377"
    assert format_radix(255, 16) == "FF"
    assert format_radix(0, 16) == "0"


# ---------------- ②b C 语言类型转换 ----------------


@pytest.mark.parametrize("seed", range(N_RANDOM))
def test_c_type_random(seed):
    _assert_ok(gen_c_type(random.Random(seed)))


def test_c_type_golden_vectors():
    """规格 §10.2 的 G16~G18 手算向量 —— 外部锚定，防类型宽度表写错。

    自洽校验（生成与校验用同一条规则）验不出宽度表本身写错，
    只有外部基准能拦住。
    """
    assert c_convert(200, 8, True) == -56  # (char)200
    assert c_convert(-1, 8, False) == 255  # (unsigned char)-1
    assert c_convert(70000, 16, True) == 4464  # (short)70000


def test_c_type_all_types_reachable():
    seen = set()
    for seed in range(400):
        item = gen_c_type(random.Random(seed))
        seen.add(item.id.split(":")[1].split("<-")[0])
    assert seen == {t[0] for t in C_TYPES}


# ---------------- ③ 真值 → 四码 ----------------


@pytest.mark.parametrize("seed", range(N_RANDOM))
def test_truth_to_codes_random(seed):
    _assert_ok(gen_truth_to_codes(random.Random(seed)))


def test_truth_boundaries_forced():
    """规格 §4.7：边界真值必须在轮换中出到。"""
    values = set()
    for seed in range(600):
        item = gen_truth_to_codes(random.Random(seed))
        values.add(int(item.id.split(":")[1]))
    for required in (-128, -127, -1, 0, 1, 127):
        assert required in values, required


def test_truth_minus_128_special_case():
    """−128 在原码与反码下不存在 —— 最容易写错的边界。"""
    for seed in range(600):
        item = gen_truth_to_codes(random.Random(seed))
        if item.id == "M3:-128":
            assert "原码：`不存在`" in item.answer
            assert "反码：`不存在`" in item.answer
            assert "补码：`10000000`" in item.answer
            assert "移码：`00000000`" in item.answer
            return
    pytest.fail("未能抽到 −128")


def test_zero_encoding_relation():
    """+0 的补码为 00000000、移码为 10000000 —— 二者按「符号位取反」对应。"""
    from codgen.core import biased_encode, ones_encode, sign_magnitude_encode, twos_encode

    assert sign_magnitude_encode(0) == ones_encode(0) == twos_encode(0) == "00000000"
    assert biased_encode(0) == "10000000"


# ---------------- ④ 码互转 ----------------


@pytest.mark.parametrize("seed", range(N_RANDOM))
def test_code_convert_random(seed):
    _assert_ok(gen_code_convert(random.Random(seed)))


def test_code_convert_covers_all_kinds():
    kinds = set()
    for seed in range(400):
        item = gen_code_convert(random.Random(seed))
        kinds.add(item.id.split(":")[1])
    assert kinds == {"原", "反", "补", "移"}


def test_code_convert_excludes_negative_zero():
    """输入池必须排除 −0 编码（原码 10000000 / 反码 11111111）—— 否则真值歧义。"""
    for seed in range(2000):
        item = gen_code_convert(random.Random(seed))
        _, kind, bits = item.id.split(":")
        assert not (kind == "原" and bits == "10000000"), item.id
        assert not (kind == "反" and bits == "11111111"), item.id


def test_code_convert_answers_all_four_codes():
    item = gen_code_convert(random.Random(7))
    for kind in ("原", "反", "补", "移"):
        assert f"{kind}码：" in item.answer
    assert "真值：" in item.answer
