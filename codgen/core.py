"""408 计组每日刷题生成器 —— 码制原语与回代校验基础设施。

统一约定见 claude-context/specs/2026-09-11-408-cod-daily-drill-design.md §3。

三条铁律（规格 §4.1）：
  1. 算法出答案 —— 用整数 / Fraction 精确运算，禁止硬编码结果
  2. 回代即校验 —— 每个 Item 携带 check() 闭包
  3. 校验失败不输出 —— check() 返回 False 时抛 GenerationError 中断

所有码制原语按位宽参数化（规格 §5 步骤 2），默认 8 位。
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path
from typing import Callable, Iterable

# ---------------- 全局约定（规格 §3） ----------------

DEFAULT_WIDTH = 8
"""定点数默认位宽：1 符号位 + 7 数值位（规格 §3.1）。"""

FLOAT_EXP_BITS = 4
"""教材式浮点：阶码 4 位补码（规格 §3.2）。"""

FLOAT_MANT_MAG_BITS = 7
"""教材式浮点：尾数 7 位数值位（另有 1 个符号位）。"""

FLOAT_GUARD_BITS = 3
"""轮换 D 附加位：保护位 G、舍入位 R、粘位 S（规格 §4.4）。"""

IEEE754_SINGLE = {"sign": 1, "exp": 8, "mant": 23, "bias": 127}
IEEE754_DOUBLE = {"sign": 1, "exp": 11, "mant": 52, "bias": 1023}


class GenerationError(Exception):
    """回代校验失败。规格 §4.1 铁律 3 规定此时不得输出题目。"""


@dataclass
class Item:
    """一道题（规格 §4.3）。"""

    id: str
    """去重键，格式 `<模块前缀>:<参数签名>`。"""

    section: str
    """小节编号，如 "2-3-1"。"""

    stem: str
    """题干（Markdown）。"""

    answer: str
    """答案正文，含关键步骤（Markdown）。"""

    check: Callable[[], bool] = field(repr=False)
    """回代校验闭包，必须返回 True 才允许进入题卷。"""

    repeat: bool = False
    """True 表示题池耗尽后的复习题。"""


# ---------------- 位串工具 ----------------


def _flip_sign(bits: str) -> str:
    """符号位取反。移码 = 补码符号位取反（规格 §3.1）。"""
    return ("0" if bits[0] == "1" else "1") + bits[1:]


def _bit_not(bits: str) -> str:
    return "".join("0" if c == "1" else "1" for c in bits)


def _doubled(bits: str) -> str:
    """单符号位扩展为双符号位（复制符号位，规格 §4.4 轮换 A）。"""
    return bits[0] + bits


# ---------------- 补码 ----------------


def twos_encode(value: int, width: int = DEFAULT_WIDTH) -> str:
    """真值 → width 位补码位串。

    值域 $[-2^{w-1}, 2^{w-1}-1]$。越界抛 ValueError —— 属参数错误，
    与"回代校验失败"（GenerationError）区分。
    """
    lo, hi = -(1 << (width - 1)), (1 << (width - 1)) - 1
    if not lo <= value <= hi:
        raise ValueError(f"{value} 超出 {width} 位补码值域 [{lo}, {hi}]")
    return format(value & ((1 << width) - 1), f"0{width}b")


def twos_decode(bits: str) -> int:
    """width 位补码位串 → 真值。"""
    n = len(bits)
    v = int(bits, 2)
    return v - (1 << n) if bits[0] == "1" else v


def twos_in_range(value: int, width: int = DEFAULT_WIDTH) -> bool:
    return -(1 << (width - 1)) <= value <= (1 << (width - 1)) - 1


# ---------------- 原码 ----------------


def sign_magnitude_encode(value: int, width: int = DEFAULT_WIDTH) -> str | None:
    """真值 → width 位原码；超出原码值域返回 None（表示"该码无此值"）。

    注：原码 −0 编码（`1000...0`）不参与出题（规格 §3.1），
    value == 0 一律给 +0。
    """
    mag_bits = width - 1
    limit = (1 << mag_bits) - 1
    if not -limit <= value <= limit:
        return None
    if value == 0:
        return "0" * width
    return ("1" if value < 0 else "0") + format(abs(value), f"0{mag_bits}b")


def sign_magnitude_decode(bits: str) -> int:
    """width 位原码位串 → 真值（`1000...0` 解出 −0，即 0）。"""
    mag = int(bits[1:], 2)
    return -mag if bits[0] == "1" else mag


# ---------------- 反码 ----------------


def ones_encode(value: int, width: int = DEFAULT_WIDTH) -> str | None:
    """真值 → width 位反码。负数：符号位不动、数值位取反。"""
    sm = sign_magnitude_encode(value, width)
    if sm is None or sm[0] == "0":
        return sm
    return "1" + _bit_not(sm[1:])


def ones_decode(bits: str) -> int:
    """width 位反码位串 → 真值。"""
    if bits[0] == "0":
        return int(bits, 2)
    return -int(_bit_not(bits[1:]), 2)


# ---------------- 移码 ----------------


def biased_encode(value: int, width: int = DEFAULT_WIDTH) -> str:
    """真值 → width 位移码。定义：`移码 = 补码符号位取反`（规格 §3.1）。"""
    return _flip_sign(twos_encode(value, width))


def biased_decode(bits: str) -> int:
    """width 位移码位串 → 真值。"""
    return twos_decode(_flip_sign(bits))


# ---------------- 变形补码（双符号位） ----------------


def deformed_add(x: int, y: int, width: int = DEFAULT_WIDTH) -> tuple[str, str]:
    """变形补码求 x + y。返回 (结果 width+1 位串, 溢出判定)。

    溢出判据（规格 §4.4 轮换 A）：结果双符号位
    $S_1S_2 = 01$ → 正溢出；$10$ → 负溢出；$00$ / $11$ → 无溢出。
    """
    da, db = _doubled(twos_encode(x, width)), _doubled(twos_encode(y, width))
    mask = (1 << (width + 1)) - 1
    res = format((int(da, 2) + int(db, 2)) & mask, f"0{width + 1}b")
    return res, _overflow_of(res[:2])


def deformed_sub(x: int, y: int, width: int = DEFAULT_WIDTH) -> tuple[str, str]:
    """变形补码求 x − y，按 $[x-y]_补 = [x]_补 + [-y]_补$（规格 §4.4）。

    注意：**不能在原字长上直接算 $-y$** —— 当 $y = -2^{w-1}$ 时 $-y$ 越出补码值域
    （补码的不对称点）。正确做法是在变形补码（双符号位）的位串上整体取反加一，
    让加法器只按位模式工作。
    """
    da = _doubled(twos_encode(x, width))
    dy = _doubled(twos_encode(y, width))
    mask = (1 << (width + 1)) - 1
    neg_dy = format((~int(dy, 2) + 1) & mask, f"0{width + 1}b")
    res = format((int(da, 2) + int(neg_dy, 2)) & mask, f"0{width + 1}b")
    return res, _overflow_of(res[:2])


def deformed_decode(bits: str) -> int:
    """变形补码结果位串 → 真值（仅"无溢出"时语义有效）。"""
    return twos_decode(bits)


def _overflow_of(double_sign: str) -> str:
    return {"01": "正溢出", "10": "负溢出"}.get(double_sign, "无溢出")


def carry_xor_overflow(x: int, y: int, width: int = DEFAULT_WIDTH) -> bool:
    """进位异或法：最高数值位进位 ⊕ 符号位进位 == 1 即溢出。

    作为变形补码判据的交叉验证（规格 §4.4 轮换 A 校验 6）。
    """
    mask = (1 << width) - 1
    a, b = x & mask, y & mask
    low_mask = (1 << (width - 1)) - 1
    carry_into_sign = ((a & low_mask) + (b & low_mask)) >> (width - 1)
    sign_bits = ((a >> (width - 1)) & 1) + ((b >> (width - 1)) & 1) + carry_into_sign
    carry_out_sign = sign_bits >> 1
    return bool(carry_into_sign ^ carry_out_sign)


# ---------------- 移位运算（规格 §4.4 轮换 A 规则表） ----------------


def logical_shift(bits: str, direction: str) -> str:
    """逻辑移位：无符号整体移位，空位一律补 0。direction ∈ {"L", "R"}。"""
    if direction == "L":
        return bits[1:] + "0"
    if direction == "R":
        return "0" + bits[:-1]
    raise ValueError(f"方向须为 'L' 或 'R'，收到 {direction!r}")


def arithmetic_shift(bits: str, code: str, direction: str) -> str:
    """算术移位：符号位不动，空位按码制与方向补入。

    补位规则（7 行表，规格 §4.4 轮换 A）：

    | 码制 / 符号 | 方向 | 补入 |
    |:---|:---|:---|
    | 正数（原/反/补同形） | 左、右 | 0 |
    | 负数原码 | 左、右 | 0 |
    | 负数反码 | 左、右 | 1 |
    | 负数补码 | 左 | 0 |
    | 负数补码 | 右 | 1 |
    """
    if code not in ("原", "反", "补"):
        raise ValueError(f"码制须为 '原'/'反'/'补'，收到 {code!r}")
    if direction not in ("L", "R"):
        raise ValueError(f"方向须为 'L' 或 'R'，收到 {direction!r}")

    sign, mag = bits[0], bits[1:]
    if sign == "0":
        fill = "0"
    elif code == "原":
        fill = "0"
    elif code == "反":
        fill = "1"
    else:  # 补码
        fill = "0" if direction == "L" else "1"

    if direction == "L":
        return sign + mag[1:] + fill
    return sign + fill + mag[:-1]


def circular_shift(bits: str, direction: str) -> str:
    """循环移位：移出位补入另一端，符号位参与移位。"""
    if direction == "L":
        return bits[1:] + bits[0]
    if direction == "R":
        return bits[-1] + bits[:-1]
    raise ValueError(f"方向须为 'L' 或 'R'，收到 {direction!r}")


# ---------------- Fraction 工具 ----------------


def frac(numerator: int, denominator: int = 1) -> Fraction:
    """构造精确分数，避免浮点误差。"""
    return Fraction(numerator, denominator)


def fixed_point_value(bits: str, code: str = "补") -> Fraction:
    """定点小数位串 → 精确分数。

    `bits` 形如 `"0.1011"` / `"1.0010"`，小数点可省略。数值位位数取小数位数。

    - 补码：$值 = \\text{twos\\_decode}(去点) / 2^{m}$
    - 原码 / 反码同理，各自调对应的 decode。

    这是规格 §4.4 轮换 D 校验 1 所用的 "精确参考值" 的构造入口。
    """
    raw = bits.replace(".", "")
    decimals = len(raw) - 1
    if code == "补":
        v = twos_decode(raw)
    elif code == "原":
        v = sign_magnitude_decode(raw)
    elif code == "反":
        v = ones_decode(raw)
    else:
        raise ValueError(f"码制须为 '原'/'反'/'补'，收到 {code!r}")
    return Fraction(v, 1 << decimals)


# ---------------- 去重状态持久化（规格 §4.9） ----------------

STATE_SCHEMA = 1
DEFAULT_STATE_PATH = "progress.json"


class Progress:
    """`progress.json` 的载入 / 原子写 / 损坏恢复 / 去重集合。

    结构（规格 §4.9）::

        {"schema": 1, "day": 7, "seen": ["M3:-51", ...]}

    - `seen` 在 JSON 中存为 list（JSON 无 set），写回时 ``sorted()`` 保证 diff 稳定。
    - **原子写**：先写 ``.tmp`` 再 ``os.replace``，避免写入中断导致文件损坏。
    - **损坏恢复**：解析失败即备份为 ``.bak``、以空状态重建并向 stderr 告警。
    - ``enabled=False``（对应 CLI 的 ``--no-state``）：既不载入也不写回，
      用于严格复现某天的原题。
    """

    def __init__(self, path: str | Path = DEFAULT_STATE_PATH, *, enabled: bool = True):
        self.path = Path(path)
        self.enabled = enabled
        self.day = 0
        self.seen: set[str] = set()
        if self.enabled:
            self._load()

    # -- 载入 --

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("顶层结构不是对象")
            if data.get("schema") != STATE_SCHEMA:
                raise ValueError(f"schema 版本不匹配：{data.get('schema')!r}")
            self.day = int(data.get("day", 0))
            self.seen = {str(x) for x in data.get("seen", [])}
        except Exception as exc:  # noqa: BLE001 —— 任何异常都按损坏处理
            self._recover(exc)

    def _recover(self, exc: Exception) -> None:
        backup = self.path.with_name(self.path.name + ".bak")
        try:
            os.replace(self.path, backup)
            note = f"已备份为 {backup.name}"
        except OSError:
            note = "备份失败"
        print(
            f"[警告] {self.path} 无法解析（{exc}），{note}，以空状态重建。",
            file=sys.stderr,
        )
        self.day = 0
        self.seen = set()

    # -- 写回 --

    def save(self) -> None:
        if not self.enabled:
            return
        payload = {"schema": STATE_SCHEMA, "day": self.day, "seen": sorted(self.seen)}
        text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(text, encoding="utf-8", newline="\n")
        os.replace(tmp, self.path)

    # -- 去重 --

    def contains(self, item_id: str) -> bool:
        return item_id in self.seen

    def add(self, item_ids: Iterable[str]) -> None:
        self.seen.update(item_ids)

    def __len__(self) -> int:
        return len(self.seen)
