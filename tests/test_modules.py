"""②③④ 生成器测试（规格 §5 步骤 6 的验证方式）。

每模块 200 组随机参数 + 边界定向用例，``check()`` 零失败。
"""

from __future__ import annotations

import random

import pytest

from codgen.modules import (
    C_TYPES,
    FLOAT_RANGE_CASES,
    FLOAT_RANGE_M,
    FLOAT_RANGE_N,
    IEEE754_SPECIAL,
    _decode_extreme,
    _special_check,
    c_convert,
    float_range_closed_form,
    format_radix,
    gen_c_type,
    gen_code_convert,
    gen_float_range,
    gen_ieee754,
    gen_normalize,
    gen_radix,
    gen_truth_to_codes,
    ieee754_decode,
    ieee754_encode,
    is_normalized,
    left_normalize,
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


# ---------------- ⑤a 浮点数表示范围 ----------------


@pytest.mark.parametrize("seed", range(N_RANDOM))
def test_float_range_random(seed):
    _assert_ok(gen_float_range(random.Random(seed)))


@pytest.mark.parametrize("m", FLOAT_RANGE_M)
@pytest.mark.parametrize("n", FLOAT_RANGE_N)
@pytest.mark.parametrize("case", [c[0] for c in FLOAT_RANGE_CASES])
def test_float_range_closed_form_matches_extreme_bits(m, n, case):
    """**核心外部锚定**：由极端位串独立解码，须等于闭式。

    若生成与校验共用同一个闭式，公式写错时二者永远相等（重言式），
    这条测试正是用来打破该循环的 —— 它要求 decode(位串) 与闭式在
    两条独立路径上给出同一结果。
    """
    assert _decode_extreme(m, n, case) == float_range_closed_form(m, n, case)


def test_float_range_max_negative_is_not_minus_half():
    """回归：最大负数**不是** $-2^{-1}$ —— 后者补码为 `1.10…0`，非规格化形式。

    这是 v2.0 规格曾犯的错误（混用了原码尾数约定），此测试锁死正确值。
    """
    from fractions import Fraction

    m, n = 3, 4
    got = float_range_closed_form(m, n, "max_neg")
    assert got == -(Fraction(1, 2) + Fraction(1, 2**3)) * Fraction(2) ** -4
    assert got != -(Fraction(2) ** -5)


def test_float_range_covers_all_params():
    seen = set()
    for seed in range(1200):
        item = gen_float_range(random.Random(seed))
        seen.add(item.id.split(":")[1])
    assert len(seen) == len(FLOAT_RANGE_M) * len(FLOAT_RANGE_N)  # 20 组 (m,n)


# ---------------- ⑤b IEEE 754 ----------------


@pytest.mark.parametrize("seed", range(N_RANDOM))
def test_ieee754_random(seed):
    _assert_ok(gen_ieee754(random.Random(seed)))


def test_ieee754_golden_vectors():
    """规格 §10.2 的 G07 ~ G09。"""
    assert ieee754_encode(10.5) == "01000001001010000000000000000000"
    assert ieee754_encode(-0.75) == "10111111010000000000000000000000"
    assert ieee754_decode("01000001010100000000000000000000") == 13.0


def test_ieee754_g19_rounding_requires_sticky():
    """规格 §10.2 的 G19：真值 0.1 必须舍入到 `0x3DCCCCCD`。

    该向量**只有实现了粘位 S 才会进位** —— 若只有 G/R 两位，
    会落到「恰好半数 → 向偶舍去」，得到 `0x3DCCCCCC`。这是唯一能
    判别「漏实现粘位」的向量。
    """
    bits = ieee754_encode(0.1)
    assert int(bits, 2) == 0x3DCCCCCD
    assert int(bits, 2) != 0x3DCCCCCC


def test_ieee754_special_values_by_bit_pattern():
    for key in ("pzero", "nzero", "pinf", "ninf", "nan", "maxnorm"):
        bits = ieee754_encode(IEEE754_SPECIAL[key])
        assert _special_check(key, bits) is True, key
        assert len(bits) == 32


def test_ieee754_negative_zero_bit_pattern():
    """−0.0 必须得到 0x80000000 —— 与 +0.0 的符号位不同。"""
    assert ieee754_encode(-0.0) == "1" + "0" * 31
    assert ieee754_encode(0.0) == "0" * 32


def test_ieee754_reverse_only_for_exact_values():
    """反向题只出 A 类 —— 其真值可简洁表示，位串往返须一致。"""
    for seed in range(400):
        item = gen_ieee754(random.Random(seed))
        if ":rev:" in item.id:
            hex_str = item.id.rsplit(":", 1)[1]
            bits = format(int(hex_str, 16), "032b")
            assert ieee754_encode(ieee754_decode(bits)) == bits


# ---------------- ⑥ 浮点数规格化 ----------------


@pytest.mark.parametrize("seed", range(N_RANDOM))
def test_normalize_random(seed):
    _assert_ok(gen_normalize(random.Random(seed)))


def test_is_normalized_rule():
    """补码规格化判定：正数 0.1xx、负数 1.0xx。"""
    assert is_normalized("01100") is True
    assert is_normalized("00011") is False
    assert is_normalized("10010") is True
    assert is_normalized("11101") is False


SPEC_NORMALIZE_TABLE = [
    # (阶码, 尾数, 已规格化?, 期望阶, 期望尾数, 左规次数) —— 规格 §4.6 复算表
    ("0011", "00011", False, "0001", "01100", 2),
    ("0101", "01100", True, "0101", "01100", 0),
    ("0001", "11001", False, "0000", "10010", 1),
    ("0010", "10110", True, "0010", "10110", 0),
    ("0110", "00110", False, "0101", "01100", 1),
    ("0000", "11101", False, "1110", "10100", 2),
    ("0100", "01001", True, "0100", "01001", 0),
    ("0011", "10010", True, "0011", "10010", 0),
    ("0010", "00001", False, "1111", "01000", 3),
    ("0101", "11011", False, "0100", "10110", 1),
]


@pytest.mark.parametrize("exp_bits,mant,already,want_exp_bits,want_mant,want_count", SPEC_NORMALIZE_TABLE)
def test_normalize_user_example_table(exp_bits, mant, already, want_exp_bits, want_mant, want_count):
    """规格 §4.6 的复算表 —— 这是抓出用户示例 4 处阶码方向错误的表，锁死它。

    用户示例的尾数多为正确，但**左规被当成阶码加**（方向系统性搞反）；
    正因如此模块 ⑥ 的校验必须同时验数值守恒与后置规格化形式。
    """
    from codgen.core import twos_decode, twos_encode

    exp = twos_decode(exp_bits)
    assert is_normalized(mant) is already
    new_mant, new_exp, count, _ = left_normalize(mant, exp)
    assert new_mant == want_mant
    assert twos_encode(new_exp, 4) == want_exp_bits
    assert count == want_count


def test_normalize_preserves_value():
    """数值守恒：规格化前后 `尾数 × 2^阶码` 必须精确相等。"""
    from fractions import Fraction

    from codgen.modules import mantissa_value

    for seed in range(300):
        item = gen_normalize(random.Random(seed))
        assert item.check() is True, item.id
    # 直接抽一组验证守恒式
    mant, exp = "11101", 0
    new_mant, new_exp, _, _ = left_normalize(mant, exp)
    assert mantissa_value(mant) * Fraction(2) ** exp == mantissa_value(new_mant) * Fraction(2) ** new_exp


def test_normalize_never_zero_mantissa():
    """零尾数不进入移位循环（会死循环）—— 生成阶段已剔除。"""
    for seed in range(600):
        item = gen_normalize(random.Random(seed))
        mant = item.id.rsplit(":m", 1)[1]
        assert int(mant[1:], 2) != 0, item.id
