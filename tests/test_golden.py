"""教材标准例题的 golden 向量回归（规格 §10.2）。

**为什么必须存在**：③④ 的回代是 encode/decode 互逆的**自洽校验** ——
若约定本身写错（例如反码规则写反），其逆运算同样错，round-trip 照样通过。
只有外部基准向量能拦住这类「约定性错误」（规格 §4.4 ③ 校验 5）。

本文件按规格 §10.2 的表逐条断言。
- G01~G06、G10~G15：本文件内。
- G07~G09（IEEE 754）：接入于 §5 步骤 7。
- G16~G19（C 语言类型 / 需舍入路径）：接入于 §5 步骤 6。

新增向量属 human gate（规格 §4.12 L5）：不得由自动化循环自行判定通过。
"""

from __future__ import annotations

import pytest

from codgen.core import (
    arithmetic_shift,
    biased_decode,
    biased_encode,
    deformed_add,
    deformed_decode,
    ones_encode,
    sign_magnitude_encode,
    twos_decode,
    twos_encode,
)

# ---------------- G01 ~ G04：真值 → 四码（8 位定点） ----------------

GOLDEN_FOUR_CODES = [
    # 真值, 原码, 反码, 补码, 移码；None 表示该码无此值
    (-23, "10010111", "11101000", "11101001", "01101001"),
    (58, "00111010", "00111010", "00111010", "10111010"),
    (-128, None, None, "10000000", "00000000"),
    (0, "00000000", "00000000", "00000000", "10000000"),
]


@pytest.mark.parametrize("value,sm,oc,tc,bc", GOLDEN_FOUR_CODES)
def test_g01_g04_four_codes(value, sm, oc, tc, bc):
    assert sign_magnitude_encode(value) == sm
    assert ones_encode(value) == oc
    assert twos_encode(value) == tc
    assert biased_encode(value) == bc


def test_g04_zero_biased_differs_from_others():
    """G04 的要点：+0 的移码与其他三码**不同**。"""
    assert sign_magnitude_encode(0) == ones_encode(0) == twos_encode(0) == "00000000"
    assert biased_encode(0) == "10000000"


# ---------------- G05 ~ G06：码互转 ----------------

GOLDEN_CODE_CONVERSION = [
    # (输入码制, 输入位串, 真值, 原码, 反码, 补码, 移码)
    ("补", "11010010", -46, "10101110", "11010001", "11010010", "01010010"),
    ("移", "10110001", 49, "00110001", "00110001", "00110001", "10110001"),
]


@pytest.mark.parametrize("src,src_bits,value,sm,oc,tc,bc", GOLDEN_CODE_CONVERSION)
def test_g05_g06_code_conversion(src, src_bits, value, sm, oc, tc, bc):
    decoded = twos_decode(src_bits) if src == "补" else biased_decode(src_bits)
    assert decoded == value

    assert sign_magnitude_encode(value) == sm
    assert ones_encode(value) == oc
    assert twos_encode(value) == tc
    assert biased_encode(value) == bc

    # 回代：四种码各自 decode 须得同一真值
    assert twos_decode(tc) == value
    assert biased_decode(bc) == value


# ---------------- G12 ~ G13：移位 ----------------

def test_g12_twos_arith_right():
    """补码 `10110010`（−78）算术右移 1 位。"""
    assert twos_decode("10110010") == -78
    out = arithmetic_shift("10110010", "补", "R")
    assert out == "11011001"
    assert twos_decode(out) == -39  # == -78 // 2


def test_g13_twos_arith_left_is_overflowing():
    """补码 `10110010` 算术左移 1 位：位串按规则给出，但已溢出。"""
    out = arithmetic_shift("10110010", "补", "L")
    assert out == "11100100"
    assert twos_decode("10110010") * 2 == -156
    assert not (-128 <= -156 <= 127)  # 确实越出 8 位补码值域
    assert twos_decode(out) != -156  # 因此结果位串不等价于 ×2


# ---------------- G14 ~ G15：变形补码溢出判据（5 位基宽） ----------------

def test_g14_positive_overflow():
    res, ovf = deformed_add(9, 7, width=5)
    assert res == "010000"
    assert ovf == "正溢出"


def test_g15_negative_no_overflow():
    res, ovf = deformed_add(-9, -7, width=5)
    assert res == "110000"
    assert ovf == "无溢出"
    assert deformed_decode(res) == -16  # −16 恰在 5 位补码值域 [−16, 15] 内
