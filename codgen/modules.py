"""②③④⑤⑥ 固定模块生成器（规格 §4.4）。

统一契约：``gen(rng) -> Item``，Item 携带 ``check()`` 闭包做回代校验。
校验失败时返回 False，由上层抛 GenerationError 中断（规格 §4.1 铁律 3）。
"""

from __future__ import annotations

import random
from fractions import Fraction

from .core import (
    IEEE754_SINGLE,
    DEFAULT_WIDTH,
    GenerationError,
    Item,
    biased_decode,
    biased_encode,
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
