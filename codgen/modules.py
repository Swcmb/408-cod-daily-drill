"""②③④⑤⑥ 固定模块生成器（规格 §4.4）。

统一契约：``gen(rng) -> Item``，Item 携带 ``check()`` 闭包做回代校验。
校验失败时返回 False，由上层抛 GenerationError 中断（规格 §4.1 铁律 3）。
"""

from __future__ import annotations

import random
import struct
from fractions import Fraction

from .core import (
    IEEE754_SINGLE,
    DEFAULT_WIDTH,
    GenerationError,
    Item,
    biased_decode,
    biased_encode,
    fixed_point_value,
    frac,
    ones_decode,
    ones_encode,
    sign_magnitude_decode,
    sign_magnitude_encode,
    twos_decode,
    twos_encode,
)

# ==================================================================
# ② 进位计数制转换 + C 语言数据类型转换
# ==================================================================

RADIXES = (2, 8, 10, 16)
RADIX_VALUE_MAX = 255  # 规格 §4.4 ②a：各源进制一律取 0~255

_RADIX_CHARSET = {
    2: set("01"),
    8: set("01234567"),
    10: set("0123456789"),
    16: set("0123456789ABCDEF"),
}


def format_radix(value: int, radix: int) -> str:
    """按进制格式化整数（16 进制用大写，十进制约分位）。"""
    if radix == 10:
        return str(value)
    if radix == 2:
        return format(value, "b")
    if radix == 8:
        return format(value, "o")
    if radix == 16:
        return format(value, "X")
    raise ValueError(f"不支持的进制：{radix}")


def gen_radix(rng: random.Random) -> Item:
    """②a 进制互转（规格 §4.4 ②a）。"""
    src, dst = rng.sample(RADIXES, 2)
    value = rng.randrange(0, RADIX_VALUE_MAX + 1)
    src_text = format_radix(value, src)
    dst_text = format_radix(value, dst)

    stem = f"$({src_text})_{{{src}}} = (\\quad)_{{{dst}}}$"
    answer = f"$({dst_text})_{{{dst}}}$"

    def check() -> bool:
        # 1. 输出按目标进制解析回整数须等于原值
        try:
            if int(dst_text, dst) != value:
                return False
        except ValueError:
            return False
        # 2. 字符集合法 —— 防"问二进制答八进制"这类答非所问
        if not set(dst_text) <= _RADIX_CHARSET[dst]:
            return False
        # 3. 无前导零（值 0 本身除外）
        if len(dst_text) > 1 and dst_text[0] == "0":
            return False
        return True

    return Item(
        id=f"M2a:{src}->{dst}:{value}",
        section="2-2",
        stem=stem,
        answer=answer,
        check=check,
    )


#: C 语言类型表：(类型名, 字节数, 是否有符号)
C_TYPES = (
    ("char", 1, True),
    ("unsigned char", 1, False),
    ("short", 2, True),
    ("unsigned short", 2, False),
    ("int", 4, True),
    ("unsigned int", 4, False),
)


def c_convert(value: int, bits: int, signed: bool) -> int:
    """C 语言整型转换的确定性规则（规格 §4.4 ②b）。

    转无符号 $n$ 位：``v = x & (2**n - 1)``；
    转有符号 $n$ 位：先按位截断，再按二进制补码重新解读。
    """
    masked = value & ((1 << bits) - 1)
    if signed and masked >= (1 << (bits - 1)):
        masked -= 1 << bits
    return masked


C_TYPE_MAX = 100000


def gen_c_type(rng: random.Random) -> Item:
    """②b C 语言数据类型转换（规格 §4.4 ②b）。"""
    type_name, size, signed = rng.choice(C_TYPES)
    bits = size * 8
    value = rng.randrange(-C_TYPE_MAX, C_TYPE_MAX + 1)
    result = c_convert(value, bits, signed)

    stem = f"C 语言中，表达式 `({type_name}){value}` 的值是（写成十进制整数）"
    answer = f"{result}\n   {type_name} 为 {size} 字节；`{value} & 0x{(1 << bits) - 1:X} = {value & ((1 << bits) - 1)}`"

    def check() -> bool:
        return c_convert(value, bits, signed) == result

    return Item(
        id=f"M2b:{type_name}<-{value}",
        section="2-5",
        stem=stem,
        answer=answer,
        check=check,
    )


# ==================================================================
# ③ 真值 → 原 / 反 / 补 / 移码
# ==================================================================

#: 必出的边界真值（规格 §4.7：边界值强制）
BOUNDARY_TRUTHS = (-128, -127, -1, 0, 1, 127)
BOUNDARY_WEIGHT = 0.35


def gen_truth_to_codes(rng: random.Random) -> Item:
    """③ 真值 → 四码（规格 §4.4 ③）。"""
    if rng.random() < BOUNDARY_WEIGHT:
        value = rng.choice(BOUNDARY_TRUTHS)
    else:
        value = rng.randrange(-128, 128)

    sm = sign_magnitude_encode(value)
    oc = ones_encode(value)
    tc = twos_encode(value)
    bc = biased_encode(value)

    stem = f"写出真值 {value} 的 8 位原码、反码、补码、移码"

    def fmt(x: str | None) -> str:
        return x if x is not None else "不存在"

    answer = (
        f"原码：`{fmt(sm)}`　反码：`{fmt(oc)}`\n"
        f"   补码：`{fmt(tc)}`　移码：`{fmt(bc)}`\n"
        f"   移码 = 补码符号位取反"
    )

    def check() -> bool:
        # 1~3. 三种码各自 decode 回真值（不存在时断言确为 None）
        if sm is None:
            if -127 <= value <= 127:
                return False
        elif sign_magnitude_decode(sm) != value:
            return False
        if oc is None:
            if -127 <= value <= 127:
                return False
        elif ones_decode(oc) != value:
            return False
        if twos_decode(tc) != value:
            return False
        # 4. 移码 = 补码符号位取反
        expected_bc = ("0" if tc[0] == "1" else "1") + tc[1:]
        if bc != expected_bc:
            return False
        # 5. 位宽正确
        return all(len(b) == DEFAULT_WIDTH for b in (tc, bc) if b is not None)

    return Item(
        id=f"M3:{value}",
        section="2-3-1",
        stem=stem,
        answer=answer,
        check=check,
    )


# ==================================================================
# ④ 原反补移码互转（给一种码，求其余三种 + 真值）
# ==================================================================

CODE_KINDS = ("原", "反", "补", "移")


def decode_by_kind(bits: str, kind: str) -> int:
    if kind == "原":
        return sign_magnitude_decode(bits)
    if kind == "反":
        return ones_decode(bits)
    if kind == "补":
        return twos_decode(bits)
    if kind == "移":
        return biased_decode(bits)
    raise ValueError(f"未知码制：{kind}")


def encode_by_kind(value: int, kind: str) -> str | None:
    if kind == "原":
        return sign_magnitude_encode(value)
    if kind == "反":
        return ones_encode(value)
    if kind == "补":
        return twos_encode(value)
    if kind == "移":
        return biased_encode(value)
    raise ValueError(f"未知码制：{kind}")


def is_negative_zero(bits: str, kind: str) -> bool:
    """识别 −0 编码 —— 原码 `1000...0`、反码 `1111...1`（规格 §4.4 ④ 输入池约束）。"""
    if kind == "原":
        return bits == "1" + "0" * (len(bits) - 1)
    if kind == "反":
        return bits == "1" * len(bits)
    return False


def gen_code_convert(rng: random.Random) -> Item:
    """④ 码互转（规格 §4.4 ④）。"""
    while True:
        kind = rng.choice(CODE_KINDS)
        bits = format(rng.randrange(256), "08b")
        if is_negative_zero(bits, kind):
            continue  # 排除 −0 编码，避免真值歧义
        value = decode_by_kind(bits, kind)
        if encode_by_kind(value, kind) != bits:
            continue  # 排除非规范编码（如原码中不必要的编码）
        break

    codes = {k: encode_by_kind(value, k) for k in CODE_KINDS}
    order = [k for k in CODE_KINDS if k != kind] + [kind]

    def fmt(k: str) -> str:
        return codes[k] if codes[k] is not None else "不存在"

    stem = f"已知某数的{kind}码为 `{bits}`，求其真值以及另外三种码"
    answer = "\n   ".join(
        [f"真值：{value}"]
        + [f"{k}码：`{fmt(k)}`" for k in order]
    )

    def check() -> bool:
        # 1. 四种码各自 decode 须得同一真值
        for k in CODE_KINDS:
            b = codes[k]
            if b is None:
                continue
            if decode_by_kind(b, k) != value:
                return False
        # 2. 输入码 decode 回原输入串的规范形式
        if decode_by_kind(bits, kind) != value:
            return False
        # 3. 符号一致性：真值为负时，补码符号位为 1
        tc = codes["补"]
        if tc is None or (twos_decode(tc) != value):
            return False
        return True

    return Item(
        id=f"M4:{kind}:{bits}",
        section="2-3-5",
        stem=stem,
        answer=answer,
        check=check,
    )


# ==================================================================
# ⑤a 浮点数表示范围（教材式：阶码 m 位补码，尾数 n 位补码含符号位）
# ==================================================================

FLOAT_RANGE_M = (2, 3, 4, 5, 6)
FLOAT_RANGE_N = (3, 4, 5, 6)

#: (case 键, 中文标签)
FLOAT_RANGE_CASES = (
    ("max_pos", "最大正数"),
    ("min_pos", "最小正数"),
    ("max_neg", "最大负数"),
    ("min_neg", "最小负数"),
)

_EXTREME_EXP = {
    "max_pos": "max",
    "min_pos": "min",
    "max_neg": "min",
    "min_neg": "max",
}


def float_range_exp(m: int, case: str) -> int:
    """该 case 所取的阶码值：最大 $2^{m-1}-1$ 或最小 $-2^{m-1}$。"""
    exp_max = (1 << (m - 1)) - 1
    exp_min = -(1 << (m - 1))
    return exp_max if _EXTREME_EXP[case] == "max" else exp_min


def float_range_mantissa(n: int, case: str) -> str:
    """该 case 所取的尾数位串（n 位含符号位），见规格 §4.4 ⑤a 的位串表。"""
    if case == "max_pos":
        return "0" + "1" * (n - 1)  # 0.11…1
    if case == "min_pos":
        return "0" + "1" + "0" * (n - 2)  # 0.10…0
    if case == "max_neg":
        return "1" + "0" + "1" * (n - 2)  # 1.01…1
    if case == "min_neg":
        return "1" + "0" * (n - 1)  # 1.00…0
    raise ValueError(f"未知 case：{case}")


def float_range_closed_form(m: int, n: int, case: str) -> Fraction:
    """规格 §4.4 ⑤a 的四个闭式 —— 尾数**一律补码**，四项在同一约定下推导。

    关键点：补码规格化负尾数形如 `1.0xx…x`，其最接近 0 者为 `1.01…1`，
    即 $-(2^{-1}+2^{-(n-1)})$；**最大负数不是 $-2^{-1}$** ——
    后者对应补码 `1.10…0`，数值位最高位为 1，属非规格化形式。
    """
    exp_max = (1 << (m - 1)) - 1
    exp_min = -(1 << (m - 1))
    two = Fraction(2)
    if case == "max_pos":
        return (1 - Fraction(1, 1 << (n - 1))) * two**exp_max
    if case == "min_pos":
        return two ** (exp_min - 1)
    if case == "max_neg":
        return -(Fraction(1, 2) + Fraction(1, 1 << (n - 1))) * two**exp_min
    if case == "min_neg":
        return -(two**exp_max)
    raise ValueError(f"未知 case：{case}")


def _decode_extreme(m: int, n: int, case: str) -> Fraction:
    """由极端位串独立解码出数值 —— 校验路径**不经过闭式**（规格 §4.4 ⑤a 校验 1）。"""
    mant = float_range_mantissa(n, case)
    exp = float_range_exp(m, case)
    return fixed_point_value(mant, "补") * Fraction(2) ** exp


def _closed_form_text(m: int, n: int, case: str) -> str:
    exp_max = (1 << (m - 1)) - 1
    exp_min = -(1 << (m - 1))
    if case == "max_pos":
        return f"$(1 - 2^{{-{n - 1}}}) \\times 2^{{{exp_max}}}$"
    if case == "min_pos":
        return f"$2^{{{exp_min - 1}}}$"
    if case == "max_neg":
        return f"$-(2^{{-1}} + 2^{{-{n - 1}}}) \\times 2^{{{exp_min}}}$"
    if case == "min_neg":
        return f"$-2^{{{exp_max}}}$"
    raise ValueError(f"未知 case：{case}")


def gen_float_range(rng: random.Random) -> Item:
    """⑤a 浮点数表示范围（规格 §4.4 ⑤a）。"""
    m = rng.choice(FLOAT_RANGE_M)
    n = rng.choice(FLOAT_RANGE_N)
    case, label = rng.choice(FLOAT_RANGE_CASES)

    mant = float_range_mantissa(n, case)
    exp = float_range_exp(m, case)
    exp_bits = twos_encode(exp, m)
    closed = float_range_closed_form(m, n, case)
    closed_text = _closed_form_text(m, n, case)

    stem = (
        f"浮点数格式：阶码 {m} 位（补码），尾数 {n} 位（补码，含符号位），基数 2。"
        f"求该格式能表示的{label}"
    )
    answer = (
        f"{label} = {closed_text} = ${closed}$（十进制近似 {float(closed):.6g}）\n"
        f"   阶码取 {'最大' if _EXTREME_EXP[case] == 'max' else '最小'} 值 {exp} → `{exp_bits}`\n"
        f"   尾数 → `{mant}`（{mant[0]}.{mant[1:]}）"
    )

    def check() -> bool:
        # 1. 外部锚定：由极端位串解码，断言等于闭式 —— 校验路径不经过闭式
        if _decode_extreme(m, n, case) != closed:
            return False
        # 2. 阶码位串确为该 m 位补码的极值
        if twos_decode(exp_bits) != exp:
            return False
        if exp not in ((1 << (m - 1)) - 1, -(1 << (m - 1))):
            return False
        # 3. 尾数位串确为规格化形式：正 0.1xx，负 1.0xx
        if len(mant) != n:
            return False
        if mant[0] == "0" and mant[1] != "1":
            return False
        if mant[0] == "1" and mant[1] != "0":
            return False
        return True

    return Item(
        id=f"M5a:m{m}n{n}:{case}",
        section="2-4-1",
        stem=stem,
        answer=answer,
        check=check,
    )


# ==================================================================
# ⑥ 浮点数规格化（阶码 4 位补码，尾数 ±0.xxxx）
# ==================================================================

NORM_EXP_MIN, NORM_EXP_MAX = -8, 7
NORM_MANT_DECIMALS = 4  # 数值位 4 位，另有 1 个符号位


def format_mantissa(bits: str) -> str:
    """位串 → `±0.xxxx` 形式。"""
    return f"{bits[0]}.{bits[1:]}"


def is_normalized(mant_bits: str) -> bool:
    """补码尾数规格化判定（规格 §4.5）：正数 `0.1xx`，负数 `1.0xx`。

    等价于：数值位最高位必须是符号位的反。
    """
    return mant_bits[1] == ("1" if mant_bits[0] == "0" else "0")


def left_normalize(mant_bits: str, exp: int) -> tuple[str, int, int, bool]:
    """左规：尾数左移 1、阶码减 1，直至满足规格化形式。

    返回 ``(尾数, 阶码, 左规次数, 是否阶码下溢)``。
    """
    count = 0
    uf = False
    while not is_normalized(mant_bits):
        if exp <= NORM_EXP_MIN:
            uf = True
            break
        mant_bits = mant_bits[0] + mant_bits[2:] + "0"
        exp -= 1
        count += 1
    return mant_bits, exp, count, uf


def mantissa_value(mant_bits: str) -> Fraction:
    """尾数位串的精确值（补码小数）。"""
    return fixed_point_value(mant_bits, "补")


def gen_normalize(rng: random.Random) -> Item:
    """⑥ 浮点数规格化（规格 §4.4 ⑥）。"""
    while True:
        exp = rng.randrange(NORM_EXP_MIN, NORM_EXP_MAX + 1)
        raw = rng.randrange(0, 1 << (NORM_MANT_DECIMALS + 1))
        mant = format(raw, f"0{NORM_MANT_DECIMALS + 1}b")
        if int(mant[1:], 2) == 0:
            continue  # 剔除零尾数（规格 §4.7 池口径：仅剔除 0.0000）
        break

    exp_bits = twos_encode(exp, 4)
    already = is_normalized(mant)
    new_mant, new_exp, count, underflow = left_normalize(mant, exp)
    new_exp_bits = twos_encode(new_exp, 4)

    if already:
        stem = f"阶 {exp_bits}，尾数 {format_mantissa(mant)}　判断是否已规格化"
        answer = "已规格化 ✓（数值位最高位满足补码规格化形式）"
    else:
        stem = f"阶 {exp_bits}，尾数 {format_mantissa(mant)}　判断是否规格化；若不规格化，写出规格化后的阶码与尾数"
        answer = (
            f"非规格化（数值位最高位不满足补码规格化形式）\n"
            f"   左规 {count} 次，阶码 {exp} → {new_exp}\n"
            f"   结果：**阶 {new_exp_bits}，尾 {format_mantissa(new_mant)}**\n"
            f"   验算：${mantissa_value(mant)} \\times 2^{{{exp}}}"
            f" = {mantissa_value(mant) * Fraction(2) ** exp}"
            f" = {mantissa_value(new_mant)} \\times 2^{{{new_exp}}}$"
            + ("　⚠ 阶码下溢" if underflow else "")
        )

    def check() -> bool:
        # 1. 后置条件：规格化后尾数须满足 正 0.1xx / 负 1.0xx
        #    （仅验数值守恒会漏掉方向错误 —— 尾数右移同样守恒）
        if not underflow and not is_normalized(new_mant):
            return False
        # 2. 数值守恒（精确比较）
        if mantissa_value(mant) * Fraction(2) ** exp != (
            mantissa_value(new_mant) * Fraction(2) ** new_exp
        ):
            return False
        # 3. 左规次数与阶码减量一致
        if exp - new_exp != count:
            return False
        # 4. 已规格化时不应发生移位
        if already and count != 0:
            return False
        # 5. 位宽与阶码范围
        if len(new_mant) != NORM_MANT_DECIMALS + 1:
            return False
        if not NORM_EXP_MIN <= new_exp <= NORM_EXP_MAX:
            return False
        return True

    return Item(
        id=f"M6:e{exp_bits}:m{mant}",
        section="2-4-2",
        stem=stem,
        answer=answer,
        check=check,
    )


# ==================================================================
# ⑤b IEEE 754 单精度编解码
# ==================================================================

_IEEE_SIGN, _IEEE_EXP, _IEEE_MANT, _IEEE_BIAS = (
    IEEE754_SINGLE["sign"],
    IEEE754_SINGLE["exp"],
    IEEE754_SINGLE["mant"],
    IEEE754_SINGLE["bias"],
)


def ieee754_encode(value: float) -> str:
    """真值 → 32 位单精度位串。"""
    return format(struct.unpack(">I", struct.pack(">f", value))[0], "032b")


def ieee754_decode(bits: str) -> float:
    """32 位单精度位串 → 真值。"""
    return struct.unpack(">f", struct.pack(">I", int(bits, 2)))[0]


#: A 类真值（精确可表示）：$s \\times (1 + k/8) \\times 2^{e}$，共 128 条
IEEE754_A_VALUES: tuple[float, ...] = tuple(
    s * (1 + k / 8) * 2**e for s in (1, -1) for k in range(8) for e in range(-3, 5)
)

#: B 类真值（**需舍入**）：$s \\times (1 + m/2^{27}) \\times 2^{e}$，共 64 条。
#: A 类值在 binary32 中全部精确可表示（只需 3 位有效位），
#: 只出 A 类会使「就近舍入到偶数」路径零覆盖。
IEEE754_B_SPECS: tuple[tuple[int, int, int], ...] = tuple(
    (s, m, e) for s in (1, -1) for m in (1, 2, 3, 4) for e in range(-3, 5)
)

#: 特殊值（规格 §4.4 ⑤b 判定表）
IEEE754_SPECIAL: dict[str, float] = {
    "pzero": 0.0,
    "nzero": -0.0,
    "pinf": float("inf"),
    "ninf": float("-inf"),
    "nan": float("nan"),
    "maxnorm": 3.4028234663852886e38,  # (2 - 2^-23) × 2^127
}


def _ieee_segments(bits: str) -> tuple[str, str, str]:
    return bits[:_IEEE_SIGN], bits[_IEEE_SIGN : _IEEE_SIGN + _IEEE_EXP], bits[_IEEE_SIGN + _IEEE_EXP :]


def _ieee_exact_value(bits: str) -> Fraction | None:
    """用 Fraction 独立分解位串算出精确值；特殊值返回 None。"""
    sign_s, exp_s, mant_s = _ieee_segments(bits)
    exp_f = int(exp_s, 2)
    if exp_f in (0, (1 << _IEEE_EXP) - 1):
        return None  # 非规格化数、零、∞、NaN
    frac_part = Fraction(int(mant_s, 2), 1 << _IEEE_MANT)
    magnitude = (1 + frac_part) * Fraction(2) ** (exp_f - _IEEE_BIAS)
    return -magnitude if sign_s == "1" else magnitude


def _special_check(key: str, bits: str) -> bool:
    """特殊值按位判定（规格 §4.4 ⑤b 校验 5）——
    对 NaN 不得做数值比较（CPython 会把 payload 归一到 0x7FC00000）。"""
    if len(bits) != 32:
        return False
    _, exp_s, mant_s = _ieee_segments(bits)
    all_exp = exp_s == "1" * _IEEE_EXP
    zero_exp = exp_s == "0" * _IEEE_EXP
    zero_mant = mant_s == "0" * _IEEE_MANT
    if key == "nan":
        return all_exp and not zero_mant
    if key in ("pinf", "ninf"):
        return all_exp and zero_mant
    if key in ("pzero", "nzero"):
        return zero_exp and zero_mant
    return True


def gen_ieee754(rng: random.Random) -> Item:
    """⑤b IEEE 754 单精度编解码（规格 §4.4 ⑤b）。

    正向（真值 → 位串）覆盖 A 类、B 类与特殊值；**反向题限 A 类** ——
    B 类真值无法简洁十进制表示（如 $1+2^{-27}$ 展开为 1.000000007450580596923828125），
    学生无法作答。
    """
    kind = rng.choice(("A", "A", "A", "B", "special"))

    # ---- 特殊值 ----
    if kind == "special":
        key = rng.choice(tuple(IEEE754_SPECIAL))
        bits = ieee754_encode(IEEE754_SPECIAL[key])
        sign_s, exp_s, mant_s = _ieee_segments(bits)
        stem = f"IEEE 754 单精度：写出特殊值 `{key}` 对应的 32 位位串（符号位 / 阶码 / 尾数三段）"
        answer = f"`{sign_s} {exp_s} {mant_s}`（`0x{int(bits, 2):08X}`）"

        def check_special() -> bool:
            return _special_check(key, ieee754_encode(IEEE754_SPECIAL[key]))

        return Item(
            id=f"M5b:fwd:special:{key}",
            section="2-4-3",
            stem=stem,
            answer=answer,
            check=check_special,
        )

    # ---- 常规值 ----
    if kind == "A":
        value = rng.choice(IEEE754_A_VALUES)
        direction = rng.choice(("fwd", "rev"))
    else:
        s, m, e = rng.choice(IEEE754_B_SPECS)
        value = s * (1 + m / 2**27) * 2**e
        direction = "fwd"  # B 类只做正向

    bits = ieee754_encode(value)
    sign_s, exp_s, mant_s = _ieee_segments(bits)

    if direction == "fwd":
        stem = (
            f"IEEE 754 单精度：写出真值 {value!r} 的 32 位浮点数"
            f"（符号位 / 阶码 / 尾数三段，含隐含位的处理）"
        )
        answer = f"`{sign_s} {exp_s} {mant_s}`（`0x{int(bits, 2):08X}`）"
        item_id = f"M5b:fwd:{value!r}"
    else:
        stem = f"IEEE 754 单精度：位串 `{sign_s} {exp_s} {mant_s}` 表示的真值是"
        answer = f"{ieee754_decode(bits)!r}"
        item_id = f"M5b:rev:{int(bits, 2):08X}"

    def check() -> bool:
        if len(bits) != 32:
            return False
        if direction == "fwd":
            back = ieee754_decode(bits)
            if back != value:
                # 允许 1 ulp 内的舍入（B 类必然触发舍入）
                tol = abs(value) * 2 ** (-_IEEE_MANT) if value else 0.0
                if abs(back - value) > tol:
                    return False
        else:
            if ieee754_encode(ieee754_decode(bits)) != bits:
                return False
        # Fraction 独立分解，断言阶码偏移与尾数还原正确
        exact = _ieee_exact_value(bits)
        if exact is not None and float(exact) != ieee754_decode(bits):
            return False
        return True

    return Item(id=item_id, section="2-4-3", stem=stem, answer=answer, check=check)
