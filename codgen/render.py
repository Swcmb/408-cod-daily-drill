"""Markdown 渲染（规格 §4.11）。

题目与答案由**同一个 Item 列表**渲染，仅取字段不同 ——
这天然保证两份文档的题号严格一一对应（规格 §5 步骤 9 的验证方式）。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .core import Item

#: 每日固定模块与默认配额（规格 §4.10）
DAILY_MODULES: tuple[tuple[str, str, int], ...] = (
    ("M1", "① 数据表示基本概念", 5),
    ("M2", "② 进位计数制与 C 语言类型转换", 5),
    ("M3", "③ 真值 → 原/反/补/移码", 4),
    ("M4", "④ 原反补移码互转", 4),
    ("M5", "⑤ 浮点数表示形式、范围与 IEEE 754", 4),
    ("M6", "⑥ 浮点数规格化", 4),
)

#: 轮换组配额
ROTATE_QUOTA = 4

#: 轮换组标题
ROTATE_TITLES = {
    "A": "轮换 A：移位运算 + 补码加减 + 溢出判断",
    "B": "轮换 B：定点数乘法",
    "C": "轮换 C：定点数除法",
    "D": "轮换 D：浮点四则运算",
}


@dataclass
class DaySection:
    """一天中的一个小节。"""

    key: str
    title: str
    items: list[Item] = field(default_factory=list)


def _header(day: int, rotation: str, total: int, repeat_count: int) -> str:
    lines = [
        f"# 第 {day} 天 · 408 计组每日刷题",
        "",
        f"> 覆盖：2-1 ~ 3-5 ｜ 题量：{total} ｜ 轮换组：{rotation}"
        f"（{ROTATE_TITLES[rotation].split('：', 1)[1]}）",
        "> 建议用时：45 分钟",
    ]
    if repeat_count:
        lines.append(f"> ⚠ 本套含 {repeat_count} 道复习题（该模块题库已耗尽）")
    lines.append("")
    return "\n".join(lines)


def render_day(
    day: int,
    rotation: str,
    sections: list[DaySection],
    *,
    include_answers: bool,
) -> str:
    """渲染一份文档。`include_answers=False` 出题目，`True` 出答案。

    题号在**每个模块内从 1 开始**（规格 §4.11），两份文档完全一致。
    """
    total = sum(len(s.items) for s in sections)
    repeat_count = sum(1 for s in sections for it in s.items if it.repeat)
    parts = [] if include_answers else [_header(day, rotation, total, repeat_count)]
    if include_answers:
        parts = [f"# 第 {day} 天 · 答案", ""]

    for sec in sections:
        if not sec.items:
            continue
        parts.append(f"## {sec.title}（{len(sec.items)} 题）")
        parts.append("")
        for idx, item in enumerate(sec.items, 1):
            mark = " `[复习]`" if item.repeat else ""
            body = item.answer if include_answers else item.stem
            parts.append(f"{idx}. {body}{mark}")
            parts.append("")

    return "\n".join(parts).rstrip() + "\n"


def render_index(entries: list[tuple[int, str, int]]) -> str:
    """`papers/README.md` 索引（规格 §4.11）。"""
    lines = [
        "# 题卷索引",
        "",
        "| 天数 | 轮换组 | 题量 | 目录 |",
        "|:---|:---|:---|:---|",
    ]
    for day, rotation, total in entries:
        lines.append(
            f"| {day} | {rotation} | {total} | [day{day:03d}](day{day:03d}/) |"
        )
    lines.append("")
    return "\n".join(lines)
