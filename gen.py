"""408 计组每日刷题生成器 —— CLI 入口（规格 §4.10）。

用法::

    python gen.py --day 5
    python gen.py --days 1-7
    python gen.py --next
    python gen.py --day 5 --count 60
    python gen.py --day 5 --seed 42
    python gen.py --day 5 --allow-repeat
    python gen.py --day 5 --no-state
    python gen.py --day 5 --dry-run
"""

from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path

from codgen.concept import gen as gen_concept
from codgen.core import GenerationError, Item, Progress
from codgen.modules import (
    gen_c_type,
    gen_code_convert,
    gen_float_range,
    gen_ieee754,
    gen_normalize,
    gen_radix,
    gen_truth_to_codes,
)
from codgen.render import (
    DAILY_MODULES,
    ROTATE_QUOTA,
    ROTATE_TITLES,
    DaySection,
    render_day,
    render_index,
)
from codgen.rotate import gen_rotate, rotation_for_day

MAX_RETRY = 50
DEFAULT_COUNT = 30
DEFAULT_OUT = "papers"


# ---------------- 模块分派 ----------------

def _gen_m2(rng: random.Random, used: set[str]) -> Item:
    """模块 ② 由 ②a 进制转换与 ②b C 语言类型转换混合出题。"""
    if rng.random() < 0.6:
        return gen_radix(rng)
    return gen_c_type(rng)


def _gen_m5(rng: random.Random, used: set[str]) -> Item:
    """模块 ⑤ 由 ⑤a 表示范围与 ⑤b IEEE 754 混合出题。"""
    if rng.random() < 0.5:
        return gen_float_range(rng)
    return gen_ieee754(rng)


def _wrap(gen_fn):
    """把只接受 ``rng`` 的生成器适配成统一的 ``(rng, used)`` 签名。"""
    return lambda rng, used: gen_fn(rng)


MODULE_GENS = {
    "M1": gen_concept,  # 概念题需要 used 做题库内去重
    "M2": _gen_m2,
    "M3": _wrap(gen_truth_to_codes),
    "M4": _wrap(gen_code_convert),
    "M5": _gen_m5,
    "M6": _wrap(gen_normalize),
}


# ---------------- 题量分配 ----------------

def allocate(count: int) -> list[int]:
    """按模块权重分配题量（规格 §4.10）。

    **先保证每个模块至少 1 题**，再按权重比例分配剩余，最后把取整余数
    依权重从大到小依次补 1。
    """
    n = len(DAILY_MODULES) + 1
    if count < n:
        raise ValueError(f"题量至少为 {n}（每模块至少 1 题），收到 {count}")

    weights = [w for _, _, w in DAILY_MODULES] + [ROTATE_QUOTA]
    total_w = sum(weights)
    rest = count - n

    quotas = [1 + rest * w // total_w for w in weights]
    remainder = count - sum(quotas)
    order = sorted(range(n), key=lambda i: (-weights[i], i))
    for i in range(remainder):
        quotas[order[i % n]] += 1
    return quotas


# ---------------- 去重与校验 ----------------

def generate_item(gen_fn, rng: random.Random, progress: Progress,
                  allow_repeat: bool, used: set[str]) -> Item:
    """生成一道题：**每一条路径都过 check()**（规格 §4.1 铁律 2、3）。

    去重重抽上限 ``MAX_RETRY``；耗尽后产出复习题 —— 但**兜底分支同样校验**。
    """
    for _ in range(MAX_RETRY):
        item = gen_fn(rng, used)
        if not item.check():
            raise GenerationError(item.id)
        if allow_repeat or not progress.contains(item.id):
            progress.seen.add(item.id)  # --allow-repeat 时同样写入 seen
            used.add(item.id)
            return item

    item = gen_fn(rng, used)
    if not item.check():  # 兜底分支不得跳过校验
        raise GenerationError(item.id)
    item.repeat = True
    progress.seen.add(item.id)
    used.add(item.id)
    return item


def build_day(day: int, count: int, seed: int, progress: Progress,
              allow_repeat: bool) -> tuple[str, str, int]:
    """生成一天的题卷。返回 ``(题目 md, 答案 md, 题量)``。"""
    rng = random.Random(seed)
    rotation = rotation_for_day(day)
    quotas = allocate(count)

    sections: list[DaySection] = []
    used: set[str] = set()

    for (key, title, _w), quota in zip(DAILY_MODULES, quotas[:-1]):
        sec = DaySection(key=key, title=title)
        for _ in range(quota):
            sec.items.append(
                generate_item(MODULE_GENS[key], rng, progress, allow_repeat, used)
            )
        sections.append(sec)

    rot_sec = DaySection(key="R", title=ROTATE_TITLES[rotation])
    for _ in range(quotas[-1]):
        rot_sec.items.append(
            generate_item(
                lambda r, _u: gen_rotate(day, r), rng, progress, allow_repeat, used
            )
        )
    sections.append(rot_sec)

    quiz = render_day(day, rotation, sections, include_answers=False)
    answer = render_day(day, rotation, sections, include_answers=True)
    return quiz, answer, sum(len(s.items) for s in sections)


# ---------------- 参数解析 ----------------

def parse_days(text: str) -> tuple[int, int]:
    if "-" not in text:
        raise argparse.ArgumentTypeError(f"--days 须形如 1-7，收到 {text!r}")
    left, right = text.split("-", 1)
    try:
        a, b = int(left), int(right)
    except ValueError:
        raise argparse.ArgumentTypeError(f"--days 须形如 1-7，收到 {text!r}") from None
    if a > b:
        raise argparse.ArgumentTypeError(f"--days 起止倒置：{text}")
    if a <= 0:
        raise argparse.ArgumentTypeError("--days 的天数须为正整数")
    return a, b


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="gen.py", description="408 计组每日刷题生成器"
    )
    p.add_argument("--day", type=int, help="生成第 N 天")
    p.add_argument("--days", type=parse_days, help="批量生成，形如 1-7")
    p.add_argument("--next", action="store_true", help="生成 progress.json 中的下一天")
    p.add_argument("--count", type=int, default=DEFAULT_COUNT, help=f"总题量，默认 {DEFAULT_COUNT}")
    p.add_argument("--seed", type=int, help="覆盖随机种子（默认 seed = day）")
    p.add_argument("--allow-repeat", action="store_true", help="忽略去重冲突（仍写入 seen）")
    p.add_argument("--no-state", action="store_true", help="忽略 seen 且不写回，用于严格复现")
    p.add_argument("--dry-run", action="store_true", help="只生成与校验，不写文件")
    p.add_argument("--out", default=DEFAULT_OUT, help=f"输出目录，默认 {DEFAULT_OUT}")
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    # ---- 参数校验（规格 §4.10 参数边界表）----
    if args.no_state and args.allow_repeat:
        parser.error("--no-state 与 --allow-repeat 语义冲突，不可同时使用")
    if args.count < len(DAILY_MODULES) + 1:
        parser.error(f"--count 至少为 {len(DAILY_MODULES) + 1}（每模块至少 1 题）")

    out_dir = Path(args.out)
    progress = Progress(out_dir.parent / "progress.json", enabled=not args.no_state)

    if args.days is not None:
        day_list = list(range(args.days[0], args.days[1] + 1))
    elif args.next:
        day_list = [progress.day + 1]
    elif args.day is not None:
        if args.day <= 0:
            parser.error("--day 须为正整数")
        day_list = [args.day]
    else:
        parser.error("须指定 --day / --days / --next 之一")

    index_entries: list[tuple[int, str, int]] = []
    failures: list[str] = []

    for offset, day in enumerate(day_list):
        seed = args.seed + offset if args.seed is not None else day
        try:
            quiz, answer, total = build_day(
                day, args.count, seed, progress, args.allow_repeat
            )
        except GenerationError as exc:
            failures.append(f"第 {day} 天：回代校验失败于 {exc}")
            print(f"[错误] 第 {day} 天回代校验失败：{exc}", file=sys.stderr)
            return 1
        except ValueError as exc:
            failures.append(f"第 {day} 天：参数错误 {exc}")
            print(f"[错误] 第 {day} 天参数错误：{exc}", file=sys.stderr)
            return 1

        rotation = rotation_for_day(day)
        if args.dry_run:
            print(f"[dry-run] 第 {day} 天：{total} 题，轮换组 {rotation}，校验通过")
            continue

        day_dir = out_dir / f"day{day:03d}"
        day_dir.mkdir(parents=True, exist_ok=True)
        # 显式 UTF-8 + LF：Windows 默认代码页会让中文在 GitHub 上乱码（规格 §3.4）
        (day_dir / "题目.md").write_text(quiz, encoding="utf-8", newline="\n")
        (day_dir / "答案.md").write_text(answer, encoding="utf-8", newline="\n")
        index_entries.append((day, rotation, total))
        progress.day = max(progress.day, day)
        print(f"已生成 papers/day{day:03d}/（{total} 题，轮换组 {rotation}）")

    if not args.dry_run:
        progress.save()
        _write_index(out_dir, index_entries)

    return 0


def _write_index(out_dir: Path, entries: list[tuple[int, str, int]]) -> None:
    if not entries:
        return
    index_path = out_dir / "README.md"
    existing: list[tuple[int, str, int]] = []
    if index_path.exists():
        for line in index_path.read_text(encoding="utf-8").splitlines():
            parts = [c.strip() for c in line.strip("|").split("|")]
            if len(parts) >= 3 and parts[0].isdigit():
                existing.append((int(parts[0]), parts[1], int(parts[2])))
    merged = {d: (d, r, t) for d, r, t in existing}
    for d, r, t in entries:
        merged[d] = (d, r, t)
    index_path.write_text(
        render_index([merged[k] for k in sorted(merged)]),
        encoding="utf-8",
        newline="\n",
    )


if __name__ == "__main__":
    raise SystemExit(main())
