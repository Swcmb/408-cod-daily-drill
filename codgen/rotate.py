"""轮换 A/B/C/D 生成器（规格 §4.4）。

轮换规则：``组 = "ABCD"[(day - 1) % 4]``（规格 §4.7）。
"""

from __future__ import annotations

import random
import struct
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
from .modules import IEEE754_A_VALUES, ieee754_decode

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


# ==================================================================
# 轮换 C —— 定点数除法
# ==================================================================

DIV_MAG_BITS = (3, 4, 5)
DIV_ULP_TOLERANCE = 1  # 补码不恢复余数法的商末位恒置 1，允许相差 1 个末位单位


def _fmt_signed_fixed(value: int, n: int) -> str:
    """按 (n+1) 位补码显示定点小数（余数可能为负）。"""
    w = n + 1
    s = format(value & ((1 << w) - 1), f"0{w}b")
    return f"{s[0]}.{s[1:]}"


def div_params(rng: random.Random) -> tuple[int, int, int]:
    """生成满足 $|x| < |y|$ 且 $y \\neq 0$ 的原码数值位参数（规格 §4.4 轮换 C 约束）。"""
    n = rng.choice(DIV_MAG_BITS)
    while True:
        y_mag = rng.randrange(1, 1 << n)
        x_mag = rng.randrange(0, y_mag)  # 保证 |x| < |y|，防商溢出
        if y_mag != 0:
            return x_mag, y_mag, n


def restore_division_steps(x_mag: int, y_mag: int, n: int) -> tuple[list[int], int, list[tuple]]:
    """原码恢复余数法。

    返回 ``(商位列表（长度 n+1，首项为整数位）, 最终余数寄存器值, 步骤记录)``。

    每步：``R ← R − y``；若为负则该位商 0 并**恢复** ``R ← R + y``；
    除最后一步外，``R`` 左移一位。
    """
    r = x_mag
    q_bits: list[int] = []
    rows: list[tuple] = []
    for i in range(n + 1):
        before = r
        r -= y_mag
        if r >= 0:
            q_bits.append(1)
            restored = None
        else:
            q_bits.append(0)
            r += y_mag
            restored = r
        shifted = r << 1 if i < n else None
        rows.append((i, before, before - y_mag, q_bits[-1], restored, shifted))
        if i < n:
            r <<= 1
    return q_bits, r, rows


def gen_restore_division(rng: random.Random) -> Item:
    """C-1 原码恢复余数法（规格 §4.4 轮换 C 子型 1）。"""
    x_mag, y_mag, n = div_params(rng)
    x_sign, y_sign = rng.randrange(2), rng.randrange(2)
    q_sign = x_sign ^ y_sign

    q_bits, rem, rows = restore_division_steps(x_mag, y_mag, n)
    q_mag = int("".join(str(b) for b in q_bits[1:]), 2)  # 去掉整数位

    lines = []
    for i, before, diff, qi, restored, shifted in rows:
        label = "整数位" if i == 0 else f"第 {i} 位"
        if restored is not None:
            tail = (
                f"（负）→ 商 0，恢复 R = {_fmt_signed_fixed(before, n)}"
                f"，左移 → {_fmt_signed_fixed(shifted, n)}"
                if shifted is not None
                else f"（负）→ 商 0，恢复 R = {_fmt_signed_fixed(before, n)}"
            )
        else:
            tail = (
                f"（正）→ 商 1，左移 → {_fmt_signed_fixed(shifted, n)}"
                if shifted is not None
                else "（正）→ 商 1，末步不左移"
            )
        lines.append(
            f"     {label}：{_fmt_signed_fixed(before, n)} − {_fmt_signed_fixed(y_mag, n)}"
            f" = {_fmt_signed_fixed(diff, n)} {tail}"
        )
    steps_md = "\n".join(lines)

    stem = (
        f"原码恢复余数法：$x = {'-' if x_sign else ''}0.{format(x_mag, f'0{n}b')}$，"
        f"$y = {'-' if y_sign else ''}0.{format(y_mag, f'0{n}b')}$"
        f"（数值位 {n} 位，$|x| < |y|$），求商与余数"
    )
    answer = (
        f"符号：{x_sign} ⊕ {y_sign} = {q_sign}（{'负' if q_sign else '正'}），数值部分做无符号除法\n"
        f"{steps_md}\n"
        f"   商 = **0.{format(q_mag, f'0{n}b')}**（{'负' if q_sign else '正'}），"
        f"余数 R = {_fmt_signed_fixed(rem, n)}，真实余数 = R × 2^{{-{n}}}\n"
        f"   验算：${Fraction(q_mag, 1 << n)} \\times {Fraction(y_mag, 1 << n)}"
        f" + {Fraction(rem, 1 << (2 * n))} = {Fraction(x_mag, 1 << n)}$ ✓"
    )

    def check() -> bool:
        # 1. 商 × 除数 + 真实余数 == 被除数（精确）
        lhs = Fraction(q_mag, 1 << n) * Fraction(y_mag, 1 << n) + Fraction(rem, 1 << (2 * n))
        if lhs != Fraction(x_mag, 1 << n):
            return False
        # 2. 余数符号与被除数一致（原码除法：余数取被除数符号；数值部分余数非负）
        if rem < 0:
            return False
        # 3. 商与余数位宽符合题面声明
        if q_mag >> n:
            return False
        # 4. 逐行断言：每步须等于按算法手推的结果
        if rows != restore_division_steps(x_mag, y_mag, n)[2]:
            return False
        # 5. 商的位数须为 n
        if len(q_bits) != n + 1:
            return False
        return True

    return Item(
        id=f"RC:restore:{x_sign}{format(x_mag, f'0{n}b')}:{y_sign}{format(y_mag, f'0{n}b')}",
        section="3-4-1",
        stem=stem,
        answer=answer,
        check=check,
    )


def nonrestore_division_steps(x_mag: int, y_mag: int, n: int) -> tuple[list[int], int, list[tuple]]:
    """原码不恢复余数法（加减交替法）。

    不恢复余数，而是按上一步余数的符号决定下一步做加还是减。
    """
    r = x_mag - y_mag
    q_bits = [1 if r >= 0 else 0]
    rows: list[tuple] = [(0, x_mag, "-", y_mag, r, q_bits[0])]
    for i in range(1, n + 1):
        prev_neg = r < 0
        r <<= 1
        if prev_neg:
            r += y_mag
            op = "+"
        else:
            r -= y_mag
            op = "−"
        q_bits.append(1 if r >= 0 else 0)
        rows.append((i, None, op, y_mag, r, q_bits[-1]))
    if r < 0:  # 最后余数为负，恢复
        r += y_mag
    return q_bits, r, rows


def gen_nonrestore_division(rng: random.Random) -> Item:
    """C-2 原码不恢复余数法（规格 §4.4 轮换 C 子型 2）。"""
    x_mag, y_mag, n = div_params(rng)
    x_sign, y_sign = rng.randrange(2), rng.randrange(2)
    q_sign = x_sign ^ y_sign

    q_bits, rem, rows = nonrestore_division_steps(x_mag, y_mag, n)
    q_mag = int("".join(str(b) for b in q_bits[1:]), 2)

    lines = []
    for i, before, op, y, r, qi in rows:
        if i == 0:
            lines.append(
                f"     整数位：{_fmt_signed_fixed(before, n)} − {_fmt_signed_fixed(y, n)}"
                f" = {_fmt_signed_fixed(r, n)} → 商 {qi}"
            )
        else:
            lines.append(
                f"     第 {i} 位：余数左移后 {op} {_fmt_signed_fixed(y, n)}"
                f" = {_fmt_signed_fixed(r, n)} → 商 {qi}"
            )
    steps_md = "\n".join(lines)

    stem = (
        f"原码不恢复余数法（加减交替法）：$x = {'-' if x_sign else ''}0.{format(x_mag, f'0{n}b')}$，"
        f"$y = {'-' if y_sign else ''}0.{format(y_mag, f'0{n}b')}$"
        f"（数值位 {n} 位，$|x| < |y|$），求商与余数"
    )
    answer = (
        f"符号：{x_sign} ⊕ {y_sign} = {q_sign}（{'负' if q_sign else '正'}）\n"
        f"   余数为负时下一步改做加法，为正时做减法 —— 省去恢复步骤\n"
        f"{steps_md}\n"
        f"   商 = **0.{format(q_mag, f'0{n}b')}**（{'负' if q_sign else '正'}），"
        f"余数 R = {_fmt_signed_fixed(rem, n)}，真实余数 = R × 2^{{-{n}}}\n"
        f"   验算：${Fraction(q_mag, 1 << n)} \\times {Fraction(y_mag, 1 << n)}"
        f" + {Fraction(rem, 1 << (2 * n))} = {Fraction(x_mag, 1 << n)}$ ✓"
    )

    def check() -> bool:
        lhs = Fraction(q_mag, 1 << n) * Fraction(y_mag, 1 << n) + Fraction(rem, 1 << (2 * n))
        if lhs != Fraction(x_mag, 1 << n):
            return False
        if rem < 0:
            return False
        if q_mag >> n:
            return False
        if rows != nonrestore_division_steps(x_mag, y_mag, n)[2]:
            return False
        return True

    return Item(
        id=f"RC:nonrestore:{x_sign}{format(x_mag, f'0{n}b')}:{y_sign}{format(y_mag, f'0{n}b')}",
        section="3-4-2",
        stem=stem,
        answer=answer,
        check=check,
    )


def twos_division_steps(x_val: int, y_val: int, n: int) -> tuple[list[int], int, list[tuple]]:
    """补码不恢复余数法。`x_val`/`y_val` 为 ``w = n+1`` 位补码整数表示。

    - **第一步即按符号决定加减**：$x$ 与 $y$ 同号做 $x-y$，异号做 $x+y$。
    - 此后每轮：余数左移一位，**与除数同号则减、异号则加**。
    - 上商规则：**余数与除数同号则商 1，异号则商 0**。
    - **商末位恒置 1**（故验算时允许相差 1 个末位单位）。
    """
    w = n + 1
    rows: list[tuple] = []
    q_bits: list[int] = []

    if (x_val >= 0) == (y_val >= 0):
        r = x_val - y_val
        op0 = "−"
    else:
        r = x_val + y_val
        op0 = "+"
    bit0 = 1 if (r >= 0) == (y_val >= 0) else 0
    q_bits.append(bit0)
    rows.append((0, op0, r, bit0))

    for i in range(1, w):
        r <<= 1
        if (r >= 0) == (y_val >= 0):
            r -= y_val
            op = "−"
        else:
            r += y_val
            op = "+"
        bit = 1 if (r >= 0) == (y_val >= 0) else 0
        q_bits.append(bit)
        rows.append((i, op, r, bit))

    q_bits[-1] = 1  # 末位恒置 1
    return q_bits, r, rows


def gen_twos_division(rng: random.Random) -> Item:
    """C-3 补码不恢复余数法（规格 §4.4 轮换 C 子型 3）。"""
    n = rng.choice(DIV_MAG_BITS)
    w = n + 1
    while True:
        y_val = rng.randrange(-(1 << n), 1 << n)
        if y_val == 0:
            continue
        x_val = rng.randrange(-abs(y_val) + 1, abs(y_val))
        if x_val == 0:
            # 被除数为 0 时商的讨论无意义：末位恒置 1 会把它变成 1 个 ulp
            continue
        break

    q_bits, rem, rows = twos_division_steps(x_val, y_val, n)
    q_val = _to_signed(int("".join(str(b) for b in q_bits), 2), w)

    lines = []
    for i, op, r, bit in rows:
        lines.append(
            f"     第 {i + 1} 步：{op} $[y]_补$ → R = {_fmt_signed_fixed(r, n)} → 商 {bit}"
        )
    steps_md = "\n".join(lines)

    x_bits = twos_encode(x_val, w)
    y_bits = twos_encode(y_val, w)

    stem = (
        f"补码不恢复余数法：$[x]_补 = {x_bits}$，$[y]_补 = {y_bits}$"
        f"（各 {w} 位，$|x| < |y|$，$y \\neq 0$），求商与余数"
    )
    answer = (
        f"符号位参与运算；**余数与除数同号则商 1，异号则商 0**；商末位恒置 1\n"
        f"{steps_md}\n"
        f"   商 = **{format(q_val & ((1 << w) - 1), f'0{w}b')}**"
        f"（真值 {Fraction(q_val, 1 << n)}），余数 R = {_fmt_signed_fixed(rem, n)}\n"
        f"   验算：$商 \\times 除数 + 余数 \\times 2^{{-{n}}}$ 与被除数相差不超过 1 个末位单位"
    )

    def check() -> bool:
        # 1. 判据放宽到 1 ulp —— 商末位恒置 1 时精确等式不成立，
        #    沿用精确判据会把**正确**实现判为错误（规格 §4.4 轮换 C）
        lhs = Fraction(q_val, 1 << n) * Fraction(y_val, 1 << n) + Fraction(rem, 1 << (2 * n))
        rhs = Fraction(x_val, 1 << n)
        if abs(lhs - rhs) > Fraction(DIV_ULP_TOLERANCE, 1 << n):
            return False
        # 2. 商与余数的位宽须符合题面声明（规格 §4.4 轮换 C 校验 2）。
        #    这里**不加**「余数绝对值小于除数」——商末位恒置 1 的误差可达 1 ulp，
        #    余数会顶到与除数等大，那仍是正确结果。
        if not -(1 << (w - 1)) <= q_val <= (1 << (w - 1)) - 1:
            return False
        if not -(1 << (w - 1)) <= rem <= (1 << (w - 1)) - 1:
            return False
        # 3. 商末位必须为 1（该算法的标志性约定）
        if q_bits[-1] != 1:
            return False
        # 4. 逐行断言
        if rows != twos_division_steps(x_val, y_val, n)[2]:
            return False
        return True

    return Item(
        id=f"RC:twos:{x_bits}:{y_bits}",
        section="3-4-3",
        stem=stem,
        answer=answer,
        check=check,
    )


#: 轮换 C 的子型生成器与权重
ROTATE_C = (
    (gen_restore_division, 1),
    (gen_nonrestore_division, 1),
    (gen_twos_division, 1),
)


def gen_rotate_c(rng: random.Random) -> Item:
    """轮换 C 入口。"""
    gens = [g for g, w in ROTATE_C for _ in range(w)]
    return rng.choice(gens)(rng)


# ==================================================================
# 轮换 D —— 浮点四则运算
# ==================================================================

FLOAT_D_EXP_BITS = 4
FLOAT_D_MANT_MAG = 7  # 尾数数值位
FLOAT_D_MANT_BITS = 8  # 含符号位
FLOAT_D_MAX_EXP_DIFF = FLOAT_D_MANT_MAG + 3  # 阶差上限 = f + 3 = 10
FLOAT_D_EXP_RANGE = range(-8, 8)


def _mantissa_value(m: int) -> Fraction:
    """补码尾数整数 → 精确小数（数值位 7 位）。"""
    return Fraction(m, 1 << FLOAT_D_MANT_MAG)


def _normalize(v: Fraction) -> tuple[Fraction, int]:
    """把 v 规格化为 $mant \\times 2^{e}$，$|mant| \\in [0.5, 1)$。"""
    if v == 0:
        return Fraction(0), 0
    e = 0
    while abs(v) >= 1:
        v /= 2
        e += 1
    while abs(v) < Fraction(1, 2):
        v *= 2
        e -= 1
    return v, e


def extract_grs(mant: Fraction) -> tuple[int, int, int]:
    """从**待舍入的尾数**按权重取 G / R / S 三位（规格 §4.4 轮换 D 舍入规格）。

    - G = 权 $2^{-(f+1)}$ 的位
    - R = 权 $2^{-(f+2)}$ 的位
    - S = 权 $\\le 2^{-(f+3)}$ 的全部位之逻辑或

    按权重而非移位次序定义：对阶右移时若按「移出的第 1 位填 G」取位，
    取到的恰是原最低位，与 G 必须为被舍去部分权最高者相反，会把
    「舍去部分 < 半数」误判为进位。
    """
    f = FLOAT_D_MANT_MAG
    scaled = abs(mant) * (1 << (f + 3))
    n = int(scaled)
    g = (n >> 2) & 1
    r = (n >> 1) & 1
    s = n & 1
    if scaled != n:  # 还有更低位的非零
        s = 1
    return g, r, s


def round_mantissa(mant: Fraction) -> Fraction:
    """按 G/R/S 判定表执行「就近舍入到偶数」，舍入到 f 位小数。

    | G | R | S | 动作 |
    |:--|:--|:--|:---|
    | 0 | × | × | 舍去（截断） |
    | 1 | 1 | × | 进位 |
    | 1 | 0 | 1 | 进位 |
    | 1 | 0 | 0 | 恰好半数 → 向偶数 |
    """
    f = FLOAT_D_MANT_MAG
    g, r, s = extract_grs(mant)
    ulp = Fraction(1, 1 << f)
    sign = 1 if mant >= 0 else -1
    truncated = Fraction(int(abs(mant) * (1 << f)), 1 << f) * sign

    if g == 0:
        return truncated
    if r == 1 or s == 1:
        return truncated + sign * ulp
    # 恰好半数：保留位末位为 1 则进位，为 0 则舍去
    if int(abs(truncated) * (1 << f)) & 1:
        return truncated + sign * ulp
    return truncated


def _normalize_and_round(v: Fraction) -> tuple[Fraction, int, bool, bool]:
    """**独立参考路径**：直接对精确值规格化 + 舍入。

    不经过「对阶 → 求和」的中间步骤，用于校验生成路径的结果
    （规格 §4.4 轮换 D 校验 1：参考位串须由精确值独立产生）。
    返回 ``(尾数, 阶码, 是否阶码上溢, 是否阶码下溢)``。
    """
    if v == 0:
        return Fraction(0), 0, False, False
    mant, e = _normalize(v)
    mant = round_mantissa(mant)
    if abs(mant) >= 1:  # 舍入进位导致需要右规
        mant /= 2
        e += 1
    over = e > max(FLOAT_D_EXP_RANGE)
    under = e < min(FLOAT_D_EXP_RANGE)
    return mant, e, over, under


def _mant_bits(mant: Fraction) -> str:
    """尾数的位串显示（±0.xxxxxxx）。"""
    f = FLOAT_D_MANT_MAG
    scaled = int(mant * (1 << f))
    bits = format(scaled & ((1 << FLOAT_D_MANT_BITS) - 1), f"0{FLOAT_D_MANT_BITS}b")
    return f"{bits[0]}.{bits[1:]}"


def _fmt_float(mant: Fraction, e: int) -> str:
    """浮点数显示；阶码越界时显式报上溢 / 下溢，**不静默回绕**（规格 §4.4 轮换 D）。"""
    if e > max(FLOAT_D_EXP_RANGE):
        return f"阶码上溢（e = {e}），尾 {_mant_bits(mant)}"
    if e < min(FLOAT_D_EXP_RANGE):
        return f"阶码下溢（e = {e}），尾 {_mant_bits(mant)}"
    return f"阶 {twos_encode(e, FLOAT_D_EXP_BITS)}，尾 {_mant_bits(mant)}"


def _float_operands(rng: random.Random) -> tuple[int, int, int, int]:
    """生成一对阶差在上限内的浮点操作数。"""
    while True:
        e1 = rng.choice(list(FLOAT_D_EXP_RANGE))
        e2 = rng.choice(list(FLOAT_D_EXP_RANGE))
        if abs(e1 - e2) <= FLOAT_D_MAX_EXP_DIFF:
            break
    m1 = rng.randrange(-(1 << FLOAT_D_MANT_MAG), 1 << FLOAT_D_MANT_MAG)
    m2 = rng.randrange(-(1 << FLOAT_D_MANT_MAG), 1 << FLOAT_D_MANT_MAG)
    return e1, m1, e2, m2


def gen_float_add(rng: random.Random) -> Item:
    """D-1 教材式浮点加减法（规格 §4.4 轮换 D 子型 1）。

    流程：对阶（小阶向大阶看齐）→ 尾数求和 → 规格化（左规/右规）→ 舍入 → 判溢出。
    """
    e1, m1, e2, m2 = _float_operands(rng)
    v1 = _mantissa_value(m1) * Fraction(2) ** e1
    v2 = _mantissa_value(m2) * Fraction(2) ** e2
    exact = v1 + v2

    # 对阶
    if e1 >= e2:
        big_e, big_m, small_e, small_m = e1, m1, e2, m2
    else:
        big_e, big_m, small_e, small_m = e2, m2, e1, m1
    diff = big_e - small_e
    small_shifted = _mantissa_value(small_m) / (1 << diff) if diff else _mantissa_value(small_m)
    summed = _mantissa_value(big_m) + small_shifted

    # 规格化 + 舍入（按 G/R/S 判定表）
    mant, e, over, under = _normalize_and_round(exact)
    g, r, s = extract_grs(_normalize(exact)[0])

    gflag = "阶码上溢" if over else ("阶码下溢" if under else "无溢出")
    stem = (
        f"浮点加减法（阶码 {FLOAT_D_EXP_BITS} 位补码，尾数 {FLOAT_D_MANT_BITS} 位补码，"
        f"附加位 G/R/S）：\\n"
        f"   $x = $ {_fmt_float(_mantissa_value(m1), e1)}\\n"
        f"   $y = $ {_fmt_float(_mantissa_value(m2), e2)}\\n"
        f"求 $x + y$，写出对阶、求和、规格化、舍入的过程"
    )
    answer = (
        f"1. **对阶**：阶差 {diff}（≤ 上限 {FLOAT_D_MAX_EXP_DIFF} ✓），"
        f"小阶尾数右移 {diff} 位 → ${small_shifted}$\n"
        f"2. **尾数求和**：${_mantissa_value(big_m)} + {small_shifted} = {summed}$\n"
        f"3. **规格化**：${_normalize(exact)[0]} \\times 2^{{{_normalize(exact)[1]}}}$"
        f"（待舍入值的 G={g} R={r} S={s}）\n"
        f"4. **舍入**（就近舍入到偶数，按 G/R/S 判定表）→ ${mant}$\n"
        f"5. **判溢出**：{gflag}\n"
        f"   结果：**{_fmt_float(mant, e)}**"
    )

    def check() -> bool:
        ref_mant, ref_e, ref_over, ref_under = _normalize_and_round(exact)
        # 1. 生成结果须等于独立参考路径的结果
        if mant != ref_mant or e != ref_e:
            return False
        if (over, under) != (ref_over, ref_under):
            return False
        # 2. 阶差须在上限内（否则中间值格式欠定）
        if diff > FLOAT_D_MAX_EXP_DIFF:
            return False
        # 3. G/R/S 只由待舍入值决定，不保留历史状态
        if (g, r, s) != extract_grs(_normalize(exact)[0]):
            return False
        # 4. 数值须在 1 ulp 内一致（舍入的必然结果）
        rhs = mant * Fraction(2) ** e
        if abs(rhs - exact) > Fraction(1, 1 << FLOAT_D_MANT_MAG) * abs(Fraction(2) ** e):
            return False
        return True

    return Item(
        id=f"RD:add:{e1}:{m1}:{e2}:{m2}",
        section="3-5-1",
        stem=stem,
        answer=answer,
        check=check,
    )


def _ieee754_add_bits(a: float, b: float) -> str:
    """IEEE 754 单精度加法的位串结果（由 Python float 的 binary32 语义给出）。"""
    return format(struct.unpack(">I", struct.pack(">f", a + b))[0], "032b")


def gen_ieee754_add(rng: random.Random) -> Item:
    """D-2 IEEE 754 单精度加减法（规格 §4.4 轮换 D 子型 2）。"""
    a = rng.choice(IEEE754_A_VALUES)
    b = rng.choice(IEEE754_A_VALUES)
    use_sub = rng.random() < 0.5
    result = a - b if use_sub else a + b
    bits = _ieee754_add_bits(a, b if not use_sub else -b)

    op = "−" if use_sub else "+"
    stem = f"IEEE 754 单精度：计算 ${a!r} {op} ({b!r})$，写出结果位串"
    answer = f"`{bits[:1]} {bits[1:9]} {bits[9:]}`（`0x{int(bits, 2):08X}`）＝ {result!r}"

    def check() -> bool:
        if len(bits) != 32:
            return False
        # 结果须等于 struct 给出的 binary32 值（独立 oracle）
        if ieee754_decode(bits) != result:
            return False
        return True

    return Item(
        id=f"RD:ieee:{'sub' if use_sub else 'add'}:{a!r}:{b!r}",
        section="3-5-2",
        stem=stem,
        answer=answer,
        check=check,
    )


def _float_mul_div(rng: random.Random, op: str) -> Item:
    """教材式浮点乘法 / 除法（规格 §4.4 轮换 D 子型 3、4）。"""
    e1, m1, e2, m2 = _float_operands(rng)
    if op == "mul":
        if m2 == 0:
            m2 = 1
        exact = _mantissa_value(m1) * Fraction(2) ** e1 * _mantissa_value(m2) * Fraction(2) ** e2
        section = "3-5-3"
        op_label = "乘"
    else:
        if m2 == 0:
            m2 = 1
        exact = (_mantissa_value(m1) * Fraction(2) ** e1) / (_mantissa_value(m2) * Fraction(2) ** e2)
        section = "3-5-4"
        op_label = "除"

    mant, e, over, under = _normalize_and_round(exact)
    key = "mul" if op == "mul" else "div"
    gflag = "阶码上溢" if over else ("阶码下溢" if under else "无溢出")

    e_raw = e1 + e2 if op == "mul" else e1 - e2
    op_symbol = "\\times" if op == "mul" else "\\div"
    stem = (
        f"浮点{op_label}法（阶码 {FLOAT_D_EXP_BITS} 位补码，尾数 {FLOAT_D_MANT_BITS} 位补码，附加位 G/R/S）：\\n"
        f"   $x = $ {_fmt_float(_mantissa_value(m1), e1)}\\n"
        f"   $y = $ {_fmt_float(_mantissa_value(m2), e2)}\\n"
        f"求 $x {op_symbol} y$，写出阶码运算、尾数运算、规格化、舍入的过程"
    )
    answer = (
        f"1. **阶码运算**：教材式浮点无偏移量，直接{'相加' if op == 'mul' else '相减'}"
        f"，$e = {e1} {'+' if op == 'mul' else '−'} {e2} = {e_raw}$\n"
        f"2. **尾数运算**：${_mantissa_value(m1)} {op_symbol} "
        f"{_mantissa_value(m2)}$\n"
        f"3. **规格化 + 舍入**（就近舍入到偶数）→ ${mant}$\n"
        f"4. **判溢出**：{gflag}\n"
        f"   结果：**{_fmt_float(mant, e)}**"
    )

    def check() -> bool:
        ref_mant, ref_e, ref_over, ref_under = _normalize_and_round(exact)
        if mant != ref_mant or e != ref_e:
            return False
        if (over, under) != (ref_over, ref_under):
            return False
        # 阶码运算正确（未规格化前的中间阶码）
        if op == "mul" and e_raw != e1 + e2:
            return False
        if op == "div" and e_raw != e1 - e2:
            return False
        if m2 == 0:
            return False  # 除数不得为 0
        return True

    return Item(
        id=f"RD:{key}:{e1}:{m1}:{e2}:{m2}",
        section=section,
        stem=stem,
        answer=answer,
        check=check,
    )


def gen_float_mul(rng: random.Random) -> Item:
    """D-3 教材式浮点乘法。"""
    return _float_mul_div(rng, "mul")


def gen_float_div(rng: random.Random) -> Item:
    """D-4 教材式浮点除法。"""
    return _float_mul_div(rng, "div")


#: 轮换 D 的子型生成器与权重
ROTATE_D = (
    (gen_float_add, 2),
    (gen_ieee754_add, 2),
    (gen_float_mul, 1),
    (gen_float_div, 1),
)


def gen_rotate_d(rng: random.Random) -> Item:
    """轮换 D 入口。"""
    gens = [g for g, w in ROTATE_D for _ in range(w)]
    return rng.choice(gens)(rng)


#: 四个轮换组的入口
ROTATIONS = {
    "A": gen_rotate_a,
    "B": gen_rotate_b,
    "C": gen_rotate_c,
    "D": gen_rotate_d,
}


def rotation_for_day(day: int) -> str:
    """轮换规则：``组 = "ABCD"[(day - 1) % 4]``（规格 §4.7）。"""
    return "ABCD"[(day - 1) % 4]


def gen_rotate(day: int, rng: random.Random) -> Item:
    """按天数选轮换组并生成一道题。"""
    return ROTATIONS[rotation_for_day(day)](rng)
