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


def test_answer_index_spread():
    """正确项不应集中在同一字母 —— 否则学生可以靠位置猜。"""
    assert len({q.answer_index for q in BANK}) == 4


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
