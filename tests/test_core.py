"""core.py 码制原语测试（规格 §5 步骤 2 的验证方式）。

覆盖：码制往返、值域边界、变形补码溢出判据（含进位异或法交叉验证）、
移位规则表 7 行、算术移位的语义等价（右移 == floor(v/2)，左移 == v×2）。
"""

from __future__ import annotations

import random
from fractions import Fraction

import pytest

from codgen.core import (
    arithmetic_shift,
    biased_decode,
    biased_encode,
    carry_xor_overflow,
    circular_shift,
    deformed_add,
    deformed_decode,
    deformed_sub,
    logical_shift,
    ones_decode,
    ones_encode,
    sign_magnitude_decode,
    sign_magnitude_encode,
    twos_decode,
    twos_encode,
    fixed_point_value,
)

FULL_8 = list(range(-128, 128))
SM_RANGE = list(range(-127, 128))  # 原码 / 反码不含 −128


# ---------------- 补码 ----------------


class TestTwosComplement:
    @pytest.mark.parametrize("v", FULL_8)
    def test_roundtrip(self, v):
        assert twos_decode(twos_encode(v)) == v

    def test_out_of_range_raises(self):
        with pytest.raises(ValueError):
            twos_encode(128)
        with pytest.raises(ValueError):
            twos_encode(-129)

    def test_boundaries(self):
        assert twos_encode(-128) == "10000000"
        assert twos_encode(127) == "01111111"
        assert twos_encode(-1) == "11111111"
        assert twos_encode(0) == "00000000"

    def test_g01_g02(self):
        """golden G01 / G02 的补码栏。"""
        assert twos_encode(-23) == "11101001"
        assert twos_encode(58) == "00111010"


# ---------------- 移码 ----------------


class TestBiased:
    @pytest.mark.parametrize("v", FULL_8)
    def test_roundtrip(self, v):
        assert biased_decode(biased_encode(v)) == v

    @pytest.mark.parametrize("v", FULL_8)
    def test_equals_twos_with_flipped_sign(self, v):
        t, b = twos_encode(v), biased_encode(v)
        assert b == ("0" if t[0] == "1" else "1") + t[1:]

    def test_g01_g03(self):
        """golden G01 移码栏、G03 的 −128 与 +0 移码。"""
        assert biased_encode(-23) == "01101001"
        assert biased_encode(-128) == "00000000"
        assert biased_encode(0) == "10000000"


# ---------------- 原码 ----------------


class TestSignMagnitude:
    @pytest.mark.parametrize("v", SM_RANGE)
    def test_roundtrip(self, v):
        assert sign_magnitude_decode(sign_magnitude_encode(v)) == v

    def test_out_of_range_returns_none(self):
        assert sign_magnitude_encode(-128) is None
        assert sign_magnitude_encode(128) is None

    def test_zero_normalized_to_positive(self):
        """规格 §3.1：原码 −0 编码不参与出题，0 一律给 +0。"""
        assert sign_magnitude_encode(0) == "00000000"

    def test_g01(self):
        assert sign_magnitude_encode(-23) == "10010111"


# ---------------- 反码 ----------------


class TestOnesComplement:
    @pytest.mark.parametrize("v", SM_RANGE)
    def test_roundtrip(self, v):
        assert ones_decode(ones_encode(v)) == v

    def test_out_of_range_returns_none(self):
        assert ones_encode(-128) is None

    def test_negative_flips_magnitude_bits(self):
        assert ones_encode(-23) == "11101000"
        assert ones_encode(-124) == "10000011"

    def test_positive_same_as_sign_magnitude(self):
        assert ones_encode(58) == sign_magnitude_encode(58) == "00111010"


# ---------------- 变形补码（双符号位） ----------------


class TestDeformedComplement:
    def test_g14_positive_overflow(self):
        res, ovf = deformed_add(9, 7, width=5)
        assert res == "010000"
        assert ovf == "正溢出"

    def test_g15_negative_no_overflow(self):
        res, ovf = deformed_add(-9, -7, width=5)
        assert res == "110000"
        assert ovf == "无溢出"
        assert deformed_decode(res) == -16

    @pytest.mark.parametrize("width,base", [(5, 5), (8, 8)])
    def test_exhaustive_against_python(self, width, base):
        """全值域穷举：溢出判定须与 Python 整数运算一致，
        且与进位异或法结论一致；无溢出时结果须精确。"""
        lo, hi = -(1 << (width - 1)), (1 << (width - 1)) - 1
        for x in range(lo, hi + 1):
            for y in range(lo, hi + 1):
                res, ovf = deformed_add(x, y, width)
                expected_overflow = not (lo <= x + y <= hi)
                assert (ovf != "无溢出") == expected_overflow, f"{x}+{y}"
                assert carry_xor_overflow(x, y, width) == expected_overflow, f"{x}+{y}"
                if not expected_overflow:
                    assert deformed_decode(res) == x + y, f"{x}+{y}"

    def test_sub_equals_add_of_negation(self):
        """规格 §4.4：$[x-y]_补 = [x]_补 + [-y]_补$。"""
        res_sub, ovf_sub = deformed_sub(10, 6, width=8)
        res_add, ovf_add = deformed_add(10, -6, width=8)
        assert (res_sub, ovf_sub) == (res_add, ovf_add)
        assert ovf_sub == "无溢出"
        assert deformed_decode(res_sub) == 4


# ---------------- 移位运算 ----------------


class TestLogicalShift:
    def test_left(self):
        assert logical_shift("10110010", "L") == "01100100"

    def test_right(self):
        assert logical_shift("10110010", "R") == "01011001"

    def test_bad_direction(self):
        with pytest.raises(ValueError):
            logical_shift("10110010", "X")


class TestArithmeticShift:
    """规格 §4.4 轮换 A 的 7 行移位规则表。"""

    def test_negative_sign_magnitude_left(self):
        assert arithmetic_shift("10110010", "原", "L") == "11100100"

    def test_negative_sign_magnitude_right(self):
        """原码负数算术右移：符号位不动，数值位右移、空位补 0。

        注：用户原始示例此栏给 `10101100`（原码 −44），与规则不符 ——
        `10110010` 是原码 −50，算术右移应得 −25 即 `10011001`。
        与规格 §4.6 记载的 ⑥ 阶码方向错误同源：示例答案不可照抄。

        （该示例的左移栏 `11100100` 正确，本类 test_negative_sign_magnitude_left 已覆盖。）
        """
        out = arithmetic_shift("10110010", "原", "R")
        assert out == "10011001"
        assert sign_magnitude_decode(out) == -25

    def test_negative_twos_left(self):
        assert arithmetic_shift("10110010", "补", "L") == "11100100"

    def test_negative_twos_right(self):
        """golden G12。"""
        assert arithmetic_shift("10110010", "补", "R") == "11011001"

    def test_negative_ones_right_fills_one(self):
        """负数反码右移补 1（与补码同结果，但规则来源不同）。"""
        assert arithmetic_shift("10110010", "反", "R") == "11011001"

    def test_negative_ones_left_fills_one(self):
        assert arithmetic_shift("10110010", "反", "L") == "11100101"

    def test_positive_three_codes_identical(self):
        for code in ("原", "反", "补"):
            assert arithmetic_shift("00110010", code, "L") == "01100100"
            assert arithmetic_shift("00110010", code, "R") == "00011001"

    @pytest.mark.parametrize("v", FULL_8)
    def test_twos_right_equals_floor_div_2(self, v):
        """算术右移语义：等于向 −∞ 取整的整除 2。"""
        assert twos_decode(arithmetic_shift(twos_encode(v), "补", "R")) == v // 2

    @pytest.mark.parametrize("v", range(-64, 64))
    def test_twos_left_equals_double_when_no_overflow(self, v):
        """无溢出区间的算术左移语义：等于 ×2。"""
        assert twos_decode(arithmetic_shift(twos_encode(v), "补", "L")) == v * 2

    def test_negative_twos_left_overflow_is_flagged_by_value(self):
        """golden G13：−78 算术左移 1 位得 `11100100`，值已不等于 −156（溢出）。"""
        out = arithmetic_shift(twos_encode(-78), "补", "L")
        assert out == "11100100"
        assert twos_decode(out) != -78 * 2


class TestCircularShift:
    def test_right(self):
        assert circular_shift("10110010", "R") == "01011001"

    def test_left(self):
        assert circular_shift("10110010", "L") == "01100101"

    def test_popcount_preserved_and_periodic(self):
        """循环移位：popcount 不变；连移 width 次回到原串。"""
        rng = random.Random(0)
        for _ in range(200):
            bits = format(rng.randrange(256), "08b")
            for direction in ("L", "R"):
                cur = bits
                for _ in range(8):
                    cur = circular_shift(cur, direction)
                    assert cur.count("1") == bits.count("1")
                assert cur == bits


# ---------------- 定点小数精确值 ----------------


class TestFixedPointValue:
    def test_positive(self):
        assert fixed_point_value("0.1011") == Fraction(11, 16)

    def test_negative_twos(self):
        assert fixed_point_value("1.0010", "补") == Fraction(-14, 16)

    def test_dot_optional(self):
        assert fixed_point_value("01011") == fixed_point_value("0.1011")

    def test_bad_code(self):
        with pytest.raises(ValueError):
            fixed_point_value("0.1011", "移")
