"""① 概念题库的结构与覆盖度校验（规格 §4.4 ①、§5 步骤 5）。

注意：题库的**知识正确性**属 human gate（规格 §4.12 L5），不在此自动校验范围 ——
本文件只验结构合法性与考点覆盖度。
"""

from __future__ import annotations

import random

from codgen.concept import (
    BANK,
    MIN_PER_TAG,
    REQUIRED_TAGS,
    SECTION_WHITELIST,
    gen,
    validate_bank,
)


def test_bank_passes_validation():
    validate_bank()


def test_every_question_structurally_valid():
    for q in BANK:
        assert q.check(), q.qid


def test_sections_in_whitelist():
    for q in BANK:
        assert q.section in SECTION_WHITELIST, q.qid


def test_qids_unique():
    qids = [q.qid for q in BANK]
    assert len(qids) == len(set(qids))


def test_tag_coverage():
    counts: dict[str, int] = {}
    for q in BANK:
        counts[q.tag] = counts.get(q.tag, 0) + 1
    for tag in REQUIRED_TAGS:
        assert counts.get(tag, 0) >= MIN_PER_TAG, tag


def test_answer_index_spread_in_bank():
    """题库字面量的正确项不应集中在同一字母（防呆；生成时还会再打乱）。"""
    assert len({q.answer_index for q in BANK}) == 4


def test_generated_answer_positions_are_spread():
    """生成时打乱选项后，正确答案位置须接近均匀 —— 否则学生可靠位置猜。

    这是本模块唯一能自动拦住「答案位置规律」的判据：
    题库字面量的正确项分布是偏斜的，只有打乱的正确性无法靠人工抽查发现。
    """
    rng = random.Random(20260911)
    counts = [0, 0, 0, 0]
    for _ in range(400):
        item = gen(rng)
        letter = item.answer.split("**")[1]
        counts["ABCD".index(letter)] += 1
    assert all(c > 40 for c in counts), counts


def test_gen_returns_valid_item():
    rng = random.Random(1)
    item = gen(rng)
    assert item.id.startswith("M1:")
    assert item.stem and item.answer
    assert item.repeat is False
    assert item.check() is True


def test_gen_respects_used():
    rng = random.Random(1)
    target = BANK[0]
    used = {q.qid for q in BANK} - {target.qid}
    item = gen(rng, used)
    assert item.id == f"M1:{target.qid}"


def test_gen_falls_back_when_exhausted():
    """题库耗尽时回退到全池，不抛异常。"""
    rng = random.Random(2)
    used = {q.qid for q in BANK}
    assert gen(rng, used).check() is True


def test_stem_contains_all_four_options():
    rng = random.Random(3)
    item = gen(rng)
    for letter in "ABCD":
        assert f"{letter}. " in item.stem
