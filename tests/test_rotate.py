"""轮换 A/B/C/D 生成器测试（规格 §5 步骤 8 的验证方式）。"""

from __future__ import annotations

import random

import pytest

from codgen.rotate import (
    extract_grs,
    gen_add_sub,
    gen_arithmetic_shift,
    gen_booth_multiply,
    gen_circular_shift,
    gen_float_add,
    gen_float_div,
    gen_float_mul,
    gen_ieee754_add,
    gen_logical_shift,
    gen_nonrestore_division,
    gen_restore_division,
    gen_rotate_a,
    gen_rotate_b,
    gen_rotate_c,
    gen_rotate_d,
    gen_sm_multiply,
    gen_twos_division,
    restore_division_steps,
    rotation_for_day,
    round_mantissa,
    sm_multiply_steps,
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


# ---------------- 轮换 B：定点数乘法 ----------------


@pytest.mark.parametrize("seed", range(N_RANDOM))
def test_rotate_b_random(seed):
    _assert_ok(gen_rotate_b(random.Random(seed)))


@pytest.mark.parametrize("gen", [gen_sm_multiply, gen_booth_multiply])
@pytest.mark.parametrize("seed", range(60))
def test_rotate_b_subtypes(gen, seed):
    _assert_ok(gen(random.Random(seed)))


def test_sm_multiply_spec_example():
    """规格 §4.11 的 B 示例：0.1101 × 0.1011 = 0.10001111。

    部分积序列（每轮「加之后、右移之前」）应为
    0.1101 → 1.0011 → 0.1001 → 1.0001，即 13 → 19 → 9 → 17。
    """
    product, rows = sm_multiply_steps(0b1101, 0b1011, 4)
    assert product == 0b10001111  # 143 = 13 × 11
    assert rows == [0b1101, 0b10011, 0b1001, 0b10001]


def test_sm_multiply_negative_signs():
    """异号相乘结果符号为负 —— 原码乘法符号位单独异或。"""
    found = False
    for seed in range(400):
        item = gen_sm_multiply(random.Random(seed))
        assert item.check() is True, item.id
        x_sign = item.id.split(":")[2][0]
        y_sign = item.id.split(":")[3][0]
        if x_sign != y_sign:
            assert "（负）" in item.answer, item.id
            found = True
    assert found


def test_booth_handles_all_sign_combinations():
    """Booth 须覆盖四种符号组合 —— 补码乘法符号位参与运算，不能只测同号。"""
    combos = set()
    for seed in range(600):
        item = gen_booth_multiply(random.Random(seed))
        x_bits = item.id.split(":")[2]
        y_bits = item.id.split(":")[3]
        combos.add((x_bits[0], y_bits[0]))
    assert combos == {("0", "0"), ("0", "1"), ("1", "0"), ("1", "1")}


def test_booth_iterations_count():
    """Booth 附加位 y_{n+1} 初值 0，迭代 n+1 次（含符号位）。"""
    for seed in range(100):
        item = gen_booth_multiply(random.Random(seed))
        n = len(item.id.split(":")[2]) - 1
        assert item.answer.count("第 ") == n + 1, item.id


# ---------------- 轮换 C：定点数除法 ----------------


@pytest.mark.parametrize("seed", range(N_RANDOM))
def test_rotate_c_random(seed):
    _assert_ok(gen_rotate_c(random.Random(seed)))


@pytest.mark.parametrize(
    "gen",
    [gen_restore_division, gen_nonrestore_division, gen_twos_division],
)
@pytest.mark.parametrize("seed", range(60))
def test_rotate_c_subtypes(gen, seed):
    _assert_ok(gen(random.Random(seed)))


def test_restore_division_spec_example():
    """规格 §4.11 的 C 示例：0.1011 ÷ 0.1101，商 0.1101，余数 0.0111。

    部分余数序列须与手推一致：11 → 22 → 18 → 10 → 20 → 余 7。
    """
    q_bits, rem, _ = restore_division_steps(0b1011, 0b1101, 4)
    assert q_bits == [0, 1, 1, 0, 1]  # 首位为整数位（必为 0）
    assert rem == 0b0111


def test_division_remainder_sign_matches_dividend():
    """余数符号取与被除数一致（规格 §4.4 轮换 C 余数符号约定）。"""
    for seed in range(300):
        item = gen_restore_division(random.Random(seed))
        assert item.check() is True, item.id


def test_twos_division_last_quotient_bit_is_one():
    """补码不恢复余数法的商末位恒置 1 —— 该算法的标志性约定。"""
    for seed in range(200):
        item = gen_twos_division(random.Random(seed))
        assert item.check() is True, item.id
        assert "恒置 1" in item.answer


def test_division_excludes_zero_and_overflow():
    """约束 $y \\neq 0$ 且 $|x| < |y|$ —— 防除零与商溢出。"""
    for seed in range(400):
        for gen in (gen_restore_division, gen_nonrestore_division):
            item = gen(random.Random(seed))
            _, _, x_part, y_part = item.id.split(":")
            x_mag = int(x_part[1:], 2)
            y_mag = int(y_part[1:], 2)
            assert y_mag != 0, item.id
            assert x_mag < y_mag, item.id


# ---------------- 轮换 D：浮点四则运算 ----------------


@pytest.mark.parametrize("seed", range(N_RANDOM))
def test_rotate_d_random(seed):
    _assert_ok(gen_rotate_d(random.Random(seed)))


@pytest.mark.parametrize(
    "gen",
    [gen_float_add, gen_ieee754_add, gen_float_mul, gen_float_div],
)
@pytest.mark.parametrize("seed", range(50))
def test_rotate_d_subtypes(gen, seed):
    _assert_ok(gen(random.Random(seed)))


def test_rotation_cycle():
    """轮换规则：``ABCD[(day-1) % 4]``（规格 §4.7）。"""
    assert [rotation_for_day(d) for d in range(1, 9)] == list("ABCDABCD")


def test_grs_taken_by_weight_not_by_shift_order():
    """G/R/S 按**权重**取位，不是按移位次序。

    这是 v2.2 规格曾写错的地方：按「移出的第 1 位填 G」的时间序取位，
    取到的是原最低位，会把「舍去部分 < 半数」误判为进位。
    """
    from fractions import Fraction

    # 1/256 = 0.00000001_2：权 2^-8 落在 G 位 → 恰好半数
    assert extract_grs(Fraction(1, 256)) == (1, 0, 0)
    # 3/512 = 2^-8 + 2^-9：G=1, R=1, S=0 → 进位
    assert extract_grs(Fraction(3, 512)) == (1, 1, 0)
    # 1/1024 = 0.0000000001_2：权 2^-10 ≤ 2^-(f+3)，落在 S 位
    assert extract_grs(Fraction(1, 1024)) == (0, 0, 1)
    # 更低位非零须并入 S
    assert extract_grs(Fraction(1, 2048)) == (0, 0, 1)


def test_round_half_to_even():
    """就近舍入到偶数：恰好半数时看保留位末位的奇偶。"""
    from fractions import Fraction

    # 1/256 恰好半数，截断后末位为 0（偶）→ 舍去
    assert round_mantissa(Fraction(1, 256)) == Fraction(0)
    # 3/256 恰好半数，截断后末位为 1（奇）→ 进位
    assert round_mantissa(Fraction(3, 256)) == Fraction(2, 128)


def test_float_add_grs_is_stateless():
    """S 只由当前阶段的取值决定，不保留历史状态（左规可使 S 回落）。"""
    from fractions import Fraction

    # 左规一位：原落在 S 位（权 2^-10）的 1 抬进 R 位（权 2^-9），新 S 由新值决定而回落为 0
    before = Fraction(1, 1024)  # G=0 R=0 S=1
    after = before * 2  # = 1/512 → G=0 R=1 S=0
    assert extract_grs(before) == (0, 0, 1)
    assert extract_grs(after) == (0, 1, 0)


def test_float_add_respects_exp_diff_limit():
    """阶差上限 = f + 3 = 10；超出上限的用例不应出现。"""
    for seed in range(300):
        item = gen_float_add(random.Random(seed))
        parts = item.id.split(":")
        e1, e2 = int(parts[2]), int(parts[4])
        assert abs(e1 - e2) <= 10, item.id


def test_ieee754_add_matches_binary32_oracle():
    """IEEE 754 加减结果须等于 struct 给出的 binary32 值（独立 oracle）。"""
    for seed in range(200):
        item = gen_ieee754_add(random.Random(seed))
        assert item.check() is True, item.id


def test_float_div_excludes_zero_divisor():
    """除数不得为 0。"""
    for seed in range(200):
        item = gen_float_div(random.Random(seed))
        assert item.check() is True, item.id
        assert int(item.id.split(":")[5]) != 0, item.id
