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


# ==================================================================
# 轮换 B —— 定点数乘法
# ==================================================================

#: 题面可声明的数值位宽（规格 §4.4 轮换 B：默认 8 位即 7 数值位，
#: 但为保持部分积表可读，题面实际取 3~5 位并显式写死）
MUL_MAG_BITS = (3, 4, 5)


def _fmt_fixed(value: int, n: int) -> str:
    """n 位数值位的定点小数显示（可能带整数位，如 `1.0011`）。"""
    return f"{format(value, f'0{n + 1}b')[0]}.{format(value, f'0{n + 1}b')[1:]}"


def _asr(value: int, width: int) -> int:
    """把 value 当作 width 位补码做算术右移 1 位。"""
    sign = (value >> (width - 1)) & 1
    shifted = value >> 1
    if sign:
        shifted |= 1 << (width - 1)
    return shifted & ((1 << width) - 1)


def sm_multiply_steps(x_mag: int, y_mag: int, n: int) -> tuple[int, list[int]]:
    """原码一位乘（数值部分）。

    `x_mag = |x|·2^n`、`y_mag = |y|·2^n` 均为 n 位整数。
    返回 ``(乘积绝对值整数, 每轮「加之后、右移之前」的部分积)``。
    """
    acc = 0
    q = y_mag
    rows = []
    for _ in range(n):
        if q & 1:
            acc += x_mag
        rows.append(acc)
        low = acc & 1
        acc >>= 1
        q = (low << (n - 1)) | (q >> 1)
    return (acc << n) | q, rows


def gen_sm_multiply(rng: random.Random) -> Item:
    """B-1 原码一位乘（规格 §4.4 轮换 B 子型 1）。"""
    n = rng.choice(MUL_MAG_BITS)
    x_mag = rng.randrange(1, 1 << n)
    y_mag = rng.randrange(1, 1 << n)
    x_sign = rng.randrange(2)
    y_sign = rng.randrange(2)

    product_mag, rows = sm_multiply_steps(x_mag, y_mag, n)
    sign = x_sign ^ y_sign
    product_bits = f"{sign}{format(product_mag, f'0{2 * n}b')}"

    x_bits = f"{x_sign}{format(x_mag, f'0{n}b')}"
    y_bits = f"{y_sign}{format(y_mag, f'0{n}b')}"

    step_lines = []
    for i, acc in enumerate(rows, 1):
        addend = f"+x" if (y_mag >> (i - 1)) & 1 else "+0"
        step_lines.append(f"     第 {i} 轮 {addend:<3} {_fmt_fixed(acc, n)}")
    steps_md = "\n".join(step_lines)

    stem = (
        f"原码一位乘：$x = {_fmt_fixed(x_mag, n) if not x_sign else '-' + _fmt_fixed(x_mag, n)}$，"
        f"$y = {_fmt_fixed(y_mag, n) if not y_sign else '-' + _fmt_fixed(y_mag, n)}$"
        f"（数值位 {n} 位，结果 {2 * n} 位）"
    )
    answer = (
        f"符号：{x_sign} ⊕ {y_sign} = {sign}（{'负' if sign else '正'}），数值部分取绝对值相乘\n"
        f"   部分积序列（每轮右移 1 位）：\n{steps_md}\n"
        f"   乘积 = `{product_bits[:1]}{product_bits[1:n + 1]}│{product_bits[n + 1:]}`"
        f" = **{_fmt_fixed(product_mag, 2 * n)}**（{'负' if sign else '正'}）"
    )

    def check() -> bool:
        # 1. 乘积 decode 须等于两操作数真值之积（Fraction 精确）
        xv = Fraction(x_mag, 1 << n) * (-1 if x_sign else 1)
        yv = Fraction(y_mag, 1 << n) * (-1 if y_sign else 1)
        got = Fraction(product_mag, 1 << (2 * n)) * (-1 if sign else 1)
        if got != xv * yv:
            return False
        # 2. 部分积行数须等于迭代次数
        if len(rows) != n:
            return False
        # 3. 逐行断言：每行须等于按算法手推的结果
        acc = 0
        q = y_mag
        for i, row in enumerate(rows):
            if q & 1:
                acc += x_mag
            if row != acc:
                return False
            low = acc & 1
            acc >>= 1
            q = (low << (n - 1)) | (q >> 1)
        # 4. 符号位正确
        if product_bits[0] != str(sign):
            return False
        # 5. 位宽正确
        return len(product_bits) == 2 * n + 1

    return Item(
        id=f"RB:sm:{x_bits}:{y_bits}",
        section="3-3",
        stem=stem,
        answer=answer,
        check=check,
    )


def booth_steps(x_val: int, y_val: int, n: int) -> tuple[int, list[tuple[int, int, int]]]:
    """补码 Booth 一位乘。

    - 操作数为 ``w = n + 1`` 位补码（含符号位），`x_val`/`y_val` 为其整数表示。
    - **A 取 ``w + 1`` 位（双符号位防溢出），Q 取 w 位**，附加位 $y_{n+1}$ 初值 0。
    - 迭代 w 次，每轮整体算术右移 `A:Q:y_{n+1}`。
    - 结果取 **A 的低 w 位拼上 Q**，共 ``2w`` 位（补码），数值位为 ``2n`` 位。

    返回 ``(2w 位乘积, 每轮 (A, y_n, y_{n+1}))``。
    """
    w = n + 1
    a_width = w + 1
    mask_a = (1 << a_width) - 1
    a = 0
    q = y_val & ((1 << w) - 1)
    q_prev = 0
    rows: list[tuple[int, int, int]] = []
    for _ in range(w):
        q0 = q & 1
        if q0 == 0 and q_prev == 1:
            a = (a + x_val) & mask_a
        elif q0 == 1 and q_prev == 0:
            a = (a - x_val) & mask_a
        rows.append((a, q0, q_prev))
        new_q_prev = q & 1
        q = (q >> 1) | ((a & 1) << (w - 1))
        a = _asr(a, a_width)
        q_prev = new_q_prev
    product = ((a & ((1 << w) - 1)) << w) | q
    return product, rows


def _fmt_partial(a: int, n: int) -> str:
    """双符号位部分积 A 的显示（取低 w 位的符号位与数值位）。"""
    w = n + 1
    s = format(a & ((1 << w) - 1), f"0{w}b")
    return f"{s[0]}.{s[1:]}"


def gen_booth_multiply(rng: random.Random) -> Item:
    """B-2 补码 Booth 一位乘（规格 §4.4 轮换 B 子型 2）。"""
    n = rng.choice(MUL_MAG_BITS)
    w = n + 1
    x_val = rng.randrange(-(1 << n), 1 << n)
    y_val = rng.randrange(-(1 << n), 1 << n)
    x_bits = twos_encode(x_val, w)
    y_bits = twos_encode(y_val, w)

    product, rows = booth_steps(x_val, y_val, n)

    step_lines = []
    for i, (a, q0, q_prev) in enumerate(rows, 1):
        pair = f"{q0}{q_prev}"
        action = {"00": "+0", "11": "+0", "01": "+x", "10": "−x"}[pair]
        step_lines.append(
            f"     第 {i} 轮 $y_n y_{{n+1}}={pair}$ → {action}　A = {_fmt_partial(a, n)}"
        )
    steps_md = "\n".join(step_lines)
    bits_text = format(product & ((1 << (2 * w)) - 1), f"0{2 * w}b")

    stem = (
        f"补码一位乘（Booth 算法）：$[x]_补 = {x_bits}$，$[y]_补 = {y_bits}$"
        f"（各 {w} 位，含 1 个符号位；附加位 $y_{{n+1}}$ 初值 0）"
        f"，迭代 {w} 次求 $x \\times y$，结果取 {2 * w} 位"
    )
    answer = f"迭代 {w} 次（含符号位），每轮整体算术右移：\n{steps_md}\n   乘积 = `{bits_text}`"

    def check() -> bool:
        xv = Fraction(x_val, 1 << n)
        yv = Fraction(y_val, 1 << n)
        got = Fraction(_to_signed(product, 2 * w), 1 << (2 * n))
        if got != xv * yv:
            return False
        if len(rows) != w:
            return False
        # 逐行断言（不只验最终值）
        if rows != booth_steps(x_val, y_val, n)[1]:
            return False
        # 结果位宽须为 2w
        if product >> (2 * w):
            return False
        return True

    return Item(
        id=f"RB:booth:{x_bits}:{y_bits}",
        section="3-3",
        stem=stem,
        answer=answer,
        check=check,
    )


def _to_signed(value: int, width: int) -> int:
    """把 width 位无符号位串值解为补码有符号整数。"""
    if value >> (width - 1):
        return value - (1 << width)
    return value


#: 轮换 B 的子型生成器与权重
ROTATE_B = (
    (gen_sm_multiply, 1),
    (gen_booth_multiply, 1),
)


def gen_rotate_b(rng: random.Random) -> Item:
    """轮换 B 入口。"""
    gens = [g for g, w in ROTATE_B for _ in range(w)]
    return rng.choice(gens)(rng)
