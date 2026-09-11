"""轮换 A/B/C/D 生成器（规格 §4.4）。

轮换规则：``组 = "ABCD"[(day - 1) % 4]``（规格 §4.7）。
"""

from __future__ import annotations

import random
from fractions import Fraction

from .core import (
    DEFAULT_WIDTH,
    Item,
    arithmetic_shift,
    carry_xor_overflow,
    circular_shift,
    deformed_add,
    deformed_decode,
    deformed_sub,
    fixed_point_value,
    logical_shift,
    sign_magnitude_decode,
    twos_decode,
    twos_encode,
)

# ==================================================================
# 轮换 A —— 移位运算 + 补码加减 + 溢出判断
# ==================================================================

_DIRECTIONS = (("L", "左移"), ("R", "右移"))


def gen_logical_shift(rng: random.Random) -> Item:
    """逻辑移位：无符号数整体移位，空位一律补 0（规格 §4.4 轮换 A 规则表）。"""
    bits = format(rng.randrange(256), "08b")
    direction, label = rng.choice(_DIRECTIONS)
    out = logical_shift(bits, direction)

    stem = f"8 位无符号数 `{bits}` 逻辑{label} 1 位，结果是"
    answer = f"`{out}`\n   逻辑移位：包含最高位在内整体移位，空位一律补 0"

    def check() -> bool:
        if len(bits) != 8 or len(out) != 8:
            return False
        if logical_shift(bits, direction) != out:
            return False
        if direction == "L":
            # 不溢出时等价于乘 2（按 8 位取模）
            return int(out, 2) == (int(bits, 2) * 2) % 256
        return int(out, 2) == int(bits, 2) // 2

    return Item(
        id=f"RA:shift:logic:{bits}:{direction}",
        section="3-1-1",
        stem=stem,
        answer=answer,
        check=check,
    )


def gen_arithmetic_shift(rng: random.Random) -> Item:
    """算术移位：符号位不动，空位按码制与方向补入（规格 §4.4 规则表 7 行）。"""
    bits = format(rng.randrange(256), "08b")
    direction, label = rng.choice(_DIRECTIONS)

    if bits[0] == "0":
        code = "any"
        code_label = "正数（原/反/补三码同形）"
        out = arithmetic_shift(bits, "补", direction)
        id_part = "pos:any"
    else:
        code = rng.choice(("原", "反", "补"))
        code_label = f"负数{code}码"
        out = arithmetic_shift(bits, code, direction)
        id_part = f"neg:{code}"

    fill_desc = {
        ("any", "L"): "补 0",
        ("any", "R"): "补 0",
        ("原", "L"): "补 0",
        ("原", "R"): "补 0",
        ("反", "L"): "补 1",
        ("反", "R"): "补 1",
        ("补", "L"): "补 0",
        ("补", "R"): "补 1",
    }[(code, direction)]

    stem = f"{code_label} `{bits}` 算术{label} 1 位，结果是"
    answer = (
        f"`{out}`\n"
        f"   算术移位：符号位不动，数值位{label}、空位{fill_desc}"
    )

    def check() -> bool:
        if len(bits) != 8 or len(out) != 8:
            return False
        if arithmetic_shift(bits, code if code != "any" else "补", direction) != out:
            return False
        # 符号位必须不动
        if out[0] != bits[0]:
            return False
        # 补码语义校验：右移 == floor(v/2)；左移 == v×2（未溢出时）
        if code in ("补", "any"):
            v = twos_decode(bits)
            if direction == "R" and twos_decode(out) != v // 2:
                return False
        if code == "原":
            # 原码：数值部分是绝对值，右移后取 -(幅值整除 2)
            # （不能用 Python 的 //，它对负数是向 −∞ 取整）
            v = sign_magnitude_decode(bits)
            if direction == "R" and sign_magnitude_decode(out) != -((-v) // 2):
                return False
        return True

    return Item(
        id=f"RA:shift:arith:{id_part}:{bits}:{direction}",
        section="3-1-2",
        stem=stem,
        answer=answer,
        check=check,
    )


def gen_circular_shift(rng: random.Random) -> Item:
    """循环移位：移出位补入另一端，符号位参与移位（规格 §4.4 规则表）。"""
    bits = format(rng.randrange(256), "08b")
    direction, label = rng.choice(_DIRECTIONS)
    out = circular_shift(bits, direction)

    stem = f"8 位二进制数 `{bits}` 循环{label} 1 位，结果是"
    answer = (
        f"`{out}`\n"
        f"   循环移位：移出的位补到另一端，各二进制位的总数不变"
    )

    def check() -> bool:
        if len(bits) != 8 or len(out) != 8:
            return False
        if circular_shift(bits, direction) != out:
            return False
        # popcount 不变 —— 循环移位只做环形重排
        if out.count("1") != bits.count("1"):
            return False
        # 连移 8 次回到原串
        cur = bits
        for _ in range(8):
            cur = circular_shift(cur, direction)
        return cur == bits

    return Item(
        id=f"RA:shift:circ:{bits}:{direction}",
        section="3-1-3",
        stem=stem,
        answer=answer,
        check=check,
    )


#: 强制出现的溢出边界（规格 §4.7：正、负溢出各一）
_OVERFLOW_BOUNDARY_PAIRS = (
    (127, 1),
    (-128, -1),
    (127, 127),
    (-128, -128),
    (100, 100),
    (-100, -100),
)


def gen_add_sub(rng: random.Random) -> Item:
    """补码加减 + 溢出判断（变形补码 + 进位异或法交叉验证）。"""
    width = DEFAULT_WIDTH
    use_sub = rng.random() < 0.5

    if rng.random() < 0.35:
        x, y = rng.choice(_OVERFLOW_BOUNDARY_PAIRS)
    else:
        x = rng.randrange(-128, 128)
        y = rng.randrange(-128, 128)

    # 补码的不对称点：$y = -2^{w-1}$ 时 $-y$ 越出值域，$[-y]_补$ 在 w 位下不存在，
    # 硬件减法会算错。这类题目病态，不作为减法题出现。
    # （加法题不受影响：$-128 + (-128)$ 是合法的负溢出用例。）
    if use_sub and y == -128:
        y = rng.randrange(-127, 128)

    if use_sub:
        res, ovf = deformed_sub(x, y, width)
        expr = f"$({x}) - ({y})$"
        op = "-"
    else:
        res, ovf = deformed_add(x, y, width)
        expr = f"$({x}) + ({y})$"
        op = "+"

    xa = twos_encode(x, width)
    ya = twos_encode(y, width)
    dx = xa[0] + xa
    if use_sub:
        # 必须**先扩展双符号位、再整体取反加一**。
        # 若先在 8 位取反加一（y = −128 时会得到 10000000 即 −128 本身）再复制符号位，
        # 得到的位串并不等于 +128 的双符号位形式，结果会错。
        doubled_y = ya[0] + ya
        dy = format(
            (~int(doubled_y, 2) + 1) & ((1 << (width + 1)) - 1), f"0{width + 1}b"
        )
        y_desc = f"$[-y]_补 = {dy}$（由 $[y]_补 = {ya}$ 的双符号位形式整体取反加一得到）"
        true_sum = x - y
    else:
        dy = ya[0] + ya
        y_desc = f"$[y]_补 = {dy}$"
        true_sum = x + y

    # 进位异或法：加法器实际相加的第二个位模式（减法时是 [-y]补 的低 8 位）
    addend = int(dy, 2) & ((1 << width) - 1)
    xor_ovf = carry_xor_overflow(x, addend, width)

    stem = (
        f"用变形补码（双符号位）计算 {expr}，写出运算过程并判断是否溢出"
        f"（8 位补码，另提供进位异或法交叉验证）"
    )
    answer = (
        f"$[x]_补 = {dx}$，{y_desc}\n"
        f"   相加：`{dx}` + `{dy}` = `{res}`\n"
        f"   双符号位 `{res[:2]}` → **{ovf}**\n"
        f"   进位异或法：{xor_ovf} → {'溢出' if xor_ovf else '不溢出'}\n"
        f"   真值和：${true_sum}$"
    )

    def check() -> bool:
        expected = deformed_sub(x, y, width) if use_sub else deformed_add(x, y, width)
        if (res, ovf) != expected:
            return False
        # 1. 双符号位判据与 Python 整数运算一致
        lo, hi = -(1 << (width - 1)), (1 << (width - 1)) - 1
        if (ovf != "无溢出") != (not (lo <= true_sum <= hi)):
            return False
        # 2. 两种溢出检测法结论必须一致
        if xor_ovf != (ovf != "无溢出"):
            return False
        # 3. 无溢出时结果须精确
        if ovf == "无溢出" and deformed_decode(res) != true_sum:
            return False
        return True

    return Item(
        id=f"RA:addsub:{op}:{x}:{y}",
        section="3-2-1",
        stem=stem,
        answer=answer,
        check=check,
    )


#: 轮换 A 的子型生成器与权重
ROTATE_A = (
    (gen_logical_shift, 1),
    (gen_arithmetic_shift, 2),
    (gen_circular_shift, 1),
    (gen_add_sub, 3),
)


def gen_rotate_a(rng: random.Random) -> Item:
    """轮换 A 入口：按权重抽取一个子型。"""
    gens = [g for g, w in ROTATE_A for _ in range(w)]
    return rng.choice(gens)(rng)
