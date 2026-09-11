"""① 数据表示基本概念（选择题）—— 题库、抽题与结构校验。

来源小节：2-1、2-3-6、2-4-1（规格 §1.1、§4.4 ①）。

**正确性属 human gate**（规格 §4.12 L5）：本文件是纯字面量题库，用户可直接增删改。
自动化只负责两件事：

1. **结构校验** —— 每题须有 4 个选项、``answer_index ∈ 0..3``、``explain`` 非空、
   ``section`` 在许可集合内。
2. **覆盖度校验** —— §10.1 的每个考点标签至少 2 道题。

题面措辞为原创，仅知识点对齐 408 大纲，不摘抄教材原文（规格 §2.2）。
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from .core import Item, GenerationError

#: 允许出现的来源小节（规格 §1.1）
SECTION_WHITELIST = frozenset({"2-1", "2-3-6", "2-4-1"})

#: 考点标签（规格 §10.1），每个至少 2 道题
REQUIRED_TAGS = (
    "machine-truth",
    "fixed-point",
    "float-struct",
    "code-range",
    "zero-unique",
    "code-convert",
    "normalize-purpose",
    "ieee-offset",
    "ieee-special",
    "overflow-detect",
    "shift-diff",
    "divisor-method",
    "c-type-width",
)

MIN_PER_TAG = 2


@dataclass(frozen=True)
class ConceptQuestion:
    """一道概念选择题。"""

    qid: str
    tag: str
    section: str
    stem: str
    options: tuple[str, str, str, str]
    answer_index: int
    explain: str

    def check(self) -> bool:
        """结构校验（规格 §4.4 ① 校验 1）。"""
        return (
            len(self.options) == 4
            and all(isinstance(o, str) and o.strip() for o in self.options)
            and self.answer_index in (0, 1, 2, 3)
            and bool(self.stem.strip())
            and bool(self.explain.strip())
            and self.section in SECTION_WHITELIST
            and self.tag in REQUIRED_TAGS
        )


BANK: tuple[ConceptQuestion, ...] = (
    # ---------------- machine-truth：机器数与真值 ----------------
    ConceptQuestion(
        qid="Q001",
        tag="machine-truth",
        section="2-1",
        stem="下列关于机器数与真值的说法，正确的是（  ）",
        options=(
            "机器数就是真值，二者只是称呼不同",
            "真值带正负号，机器数把符号数字化后存入机器",
            "原码、反码、补码三者能表示的真值范围完全相同",
            "移码不能用来表示负数",
        ),
        answer_index=1,
        explain="真值是带正负号的数学值，机器数把符号位一起编码进字长。"
        "A 项混淆二者；C 项原码与补码范围不同（8 位下 −127~+127 对 −128~+127）；"
        "D 项移码可表示负数，且其符号位为 1 时表示正数。",
    ),
    ConceptQuestion(
        qid="Q002",
        tag="machine-truth",
        section="2-1",
        stem="用 8 位二进制表示真值 −23，其机器数（补码）是（  ）",
        options=("10010111", "11101000", "11101001", "01101001"),
        answer_index=2,
        explain="−23 的原码为 10010111，反码 11101000，反码加 1 得补码 11101001。"
        "A 项是原码，B 项是反码，D 项是移码。",
    ),
    # ---------------- fixed-point：定点数定义与特点 ----------------
    ConceptQuestion(
        qid="Q003",
        tag="fixed-point",
        section="2-1",
        stem="计算机中的定点数是指（  ）",
        options=(
            "小数点固定在最高数值位之前",
            "小数点位置固定不变，约定在某个位置",
            "只能表示整数，不能表示小数",
            "小数点位置随数值大小浮动",
        ),
        answer_index=1,
        explain="定点数的小数点位置由约定固定，可约定在数的最低位之后（定点整数）"
        "或符号位之后（定点小数）。A 项以偏概全；C 项定点小数同样是定点数；"
        "D 项描述的是浮点数。",
    ),
    ConceptQuestion(
        qid="Q004",
        tag="fixed-point",
        section="2-1",
        stem="关于定点数与浮点数，下列说法正确的是（  ）",
        options=(
            "定点数表示范围大，浮点数表示范围小",
            "浮点数由阶码和尾数组成，阶码位数决定表示范围",
            "浮点数的尾数越长，表示范围越大",
            "定点数比浮点数更适合表示量级差异极大的数据",
        ),
        answer_index=1,
        explain="浮点数 = 阶码 + 尾数，阶码决定范围、尾数决定精度。"
        "A 项说反；C 项尾数长度影响精度而非范围；D 项浮点数才适合表示量级差异大的数据。",
    ),
    # ---------------- float-struct：阶码与尾数的分工 ----------------
    ConceptQuestion(
        qid="Q005",
        tag="float-struct",
        section="2-4-1",
        stem="在浮点数的表示中，尾数的位数主要决定（  ）",
        options=("表示范围", "有效数字位数，即精度", "阶码的偏移量", "溢出判断方式"),
        answer_index=1,
        explain="尾数位数越多，可保留的有效数字越多，精度越高；表示范围由阶码位数决定。",
    ),
    ConceptQuestion(
        qid="Q006",
        tag="float-struct",
        section="2-4-1",
        stem="浮点数 $(N = M \\times r^{E})$ 中，$E$ 的作用是（  ）",
        options=(
            "决定数值的符号",
            "决定小数点的实际位置，从而决定数值范围",
            "决定数值的有效位数",
            "决定是否发生舍入",
        ),
        answer_index=1,
        explain="阶码 $E$ 与基数 $r$ 共同决定小数点的位置，进而决定数的量级与表示范围；"
        "尾数 $M$ 决定精度。",
    ),
    # ---------------- code-range：各码表示范围 ----------------
    ConceptQuestion(
        qid="Q007",
        tag="code-range",
        section="2-3-6",
        stem="8 位原码能表示的真值范围是（  ）",
        options=("−128 ~ +127", "−127 ~ +127", "−128 ~ +128", "0 ~ 255"),
        answer_index=1,
        explain="原码的 10000000 是 −0，与 +0 重复，故 8 位原码只能表示 −127~+127。"
        "−128 只有补码能表示。",
    ),
    ConceptQuestion(
        qid="Q008",
        tag="code-range",
        section="2-3-6",
        stem="8 位补码能表示的真值范围是（  ）",
        options=("−127 ~ +127", "−128 ~ +127", "−128 ~ +128", "0 ~ 255"),
        answer_index=1,
        explain="补码的 0 表示唯一，多出的 10000000 用来表示 −128，"
        "故范围为 −128~+127，比原码多表示一个最小负数。",
    ),
    # ---------------- zero-unique：0 的表示唯一性 ----------------
    ConceptQuestion(
        qid="Q009",
        tag="zero-unique",
        section="2-3-6",
        stem="下列编码中，0 的表示唯一的是（  ）",
        options=("原码", "反码", "补码", "原码和反码"),
        answer_index=2,
        explain="原码与反码都有 +0 和 −0 两种编码；补码与移码中 0 的表示唯一。",
    ),
    ConceptQuestion(
        qid="Q010",
        tag="zero-unique",
        section="2-3-6",
        stem="8 位补码中，10000000 表示的真值是（  ）",
        options=("−0", "−128", "−127", "+128"),
        answer_index=1,
        explain="补码的 0 表示唯一（00000000），10000000 不属于 −0，"
        "按补码规则解出 −128。该值在原码与反码中不存在。",
    ),
    # ---------------- code-convert：码制转换规律 ----------------
    ConceptQuestion(
        qid="Q011",
        tag="code-convert",
        section="2-3-6",
        stem="已知某负数的原码，求其补码的正确做法是（  ）",
        options=(
            "符号位取反，数值位不变",
            "符号位不变，数值位按位取反后末位加 1",
            "符号位不变，数值位按位取反",
            "整体按位取反后末位加 1",
        ),
        answer_index=1,
        explain="负数补码 = 反码 + 1：符号位保持 1，数值位取反再加 1。"
        "C 项得到的是反码；A、D 项破坏了符号位。",
    ),
    ConceptQuestion(
        qid="Q012",
        tag="code-convert",
        section="2-3-6",
        stem="移码与补码的关系是（  ）",
        options=(
            "二者完全相同",
            "移码 = 补码的符号位取反，数值位不变",
            "移码 = 补码加 1",
            "移码 = 原码的符号位取反",
        ),
        answer_index=1,
        explain="同一真值下，移码与补码仅符号位相反。这也使移码保持了数值大小顺序，"
        "便于浮点数阶码的比较。",
    ),
    # ---------------- normalize-purpose：规格化的目的 ----------------
    ConceptQuestion(
        qid="Q013",
        tag="normalize-purpose",
        section="2-4-1",
        stem="浮点数规格化的主要目的是（  ）",
        options=(
            "扩大浮点数的表示范围",
            "使尾数达到规定的形式，保证表示精度唯一",
            "防止阶码溢出",
            "简化阶码的加減运算",
        ),
        answer_index=1,
        explain="规格化规定尾数必须形如 0.1xxx（正）或 1.0xxx（负），"
        "使同一数值的表示唯一，并保证尾数有效位不被浪费。",
    ),
    ConceptQuestion(
        qid="Q014",
        tag="normalize-purpose",
        section="2-4-1",
        stem="采用补码表示的浮点数，尾数为负时规格化的判定条件是（  ）",
        options=("尾数形如 0.1xxxx", "尾数形如 1.0xxxx", "尾数形如 1.1xxxx", "尾数首位为 0"),
        answer_index=1,
        explain="补码尾数规格化：正数为 0.1xxxx，负数为 1.0xxxx。"
        "C 项的 1.1xxxx 是原码负数的规格化形式，不适用于补码。",
    ),
    # ---------------- ieee-offset：IEEE 754 偏移量 ----------------
    ConceptQuestion(
        qid="Q015",
        tag="ieee-offset",
        section="2-4-1",
        stem="IEEE 754 单精度浮点数的阶码为 8 位，其偏移量是（  ）",
        options=("128", "127", "1023", "1024"),
        answer_index=1,
        explain="单精度阶码 8 位，偏移量 $2^{8-1}-1 = 127$；"
        "双精度阶码 11 位，偏移量为 1023。",
    ),
    ConceptQuestion(
        qid="Q016",
        tag="ieee-offset",
        section="2-4-1",
        stem="关于 IEEE 754 单精度格式，下列描述正确的是（  ）",
        options=(
            "1 位符号 + 8 位阶码 + 23 位尾数，尾数含隐含的 1",
            "1 位符号 + 8 位阶码 + 23 位尾数，尾数不含隐含位",
            "1 位符号 + 7 位阶码 + 24 位尾数，偏移量 128",
            "1 位符号 + 11 位阶码 + 52 位尾数，偏移量 1023",
        ),
        answer_index=0,
        explain="单精度为 1+8+23，规格化数的尾数隐含最高位 1，故实际有效位为 24 位。"
        "D 项描述的是双精度。",
    ),
    # ---------------- ieee-special：特殊值 ----------------
    ConceptQuestion(
        qid="Q017",
        tag="ieee-special",
        section="2-4-1",
        stem="IEEE 754 单精度浮点数中，阶码全为 1 且尾数不全为 0，表示（  ）",
        options=("规格化数", "非规格化数", "无穷大", "NaN（非数）"),
        answer_index=3,
        explain="阶码全 1：尾数全 0 表示 ±∞，尾数非 0 表示 NaN。"
        "阶码全 0 且尾数非 0 才是非规格化数。",
    ),
    ConceptQuestion(
        qid="Q018",
        tag="ieee-special",
        section="2-4-1",
        stem="IEEE 754 中，阶码全为 0 且尾数不全为 0 的数是（  ）",
        options=(
            "规格化数，尾数隐含 1",
            "非规格化数，尾数不含隐含位，用于表示接近 0 的数",
            "无穷大",
            "一定是 NaN",
        ),
        answer_index=1,
        explain="阶码全 0 表示非规格化数，此时尾数不再隐含 1，"
        "使 0 附近也能被稠密表示，避免下溢时直接跳到 0。",
    ),
    # ---------------- overflow-detect：溢出检测 ----------------
    ConceptQuestion(
        qid="Q019",
        tag="overflow-detect",
        section="2-3-6",
        stem="用变形补码（双符号位）判断溢出时，结果符号位为 10 表示（  ）",
        options=("正溢出", "负溢出", "无溢出", "无法判断"),
        answer_index=1,
        explain="双符号位 S₁S₂：01 为正溢出，10 为负溢出，00 与 11 表示无溢出。"
        "S₁ 始终是真正的符号位。",
    ),
    ConceptQuestion(
        qid="Q020",
        tag="overflow-detect",
        section="2-3-6",
        stem="用「最高数值位进位与符号位进位异或」判断补码加减溢出，"
        "结果为 1 时表示（  ）",
        options=(
            "溢出",
            "无溢出",
            "结果为正数",
            "结果为负数",
        ),
        answer_index=0,
        explain="两个进位相异表示溢出，相同表示无溢出。"
        "该法只判是否溢出，不判溢出方向，方向仍需看双符号位。",
    ),
    # ---------------- shift-diff：移位区别 ----------------
    ConceptQuestion(
        qid="Q021",
        tag="shift-diff",
        section="2-3-6",
        stem="算术移位与逻辑移位最主要的区别是（  ）",
        options=(
            "移位方向不同",
            "符号位是否参与移位、以及空位的补入规则不同",
            "只有算术移位能左移",
            "只有逻辑移位能右移",
        ),
        answer_index=1,
        explain="逻辑移位把整个机器数（含符号位）一起移、空位一律补 0；"
        "算术移位符号位不动、空位按码制补入。二者都能左移和右移。",
    ),
    ConceptQuestion(
        qid="Q022",
        tag="shift-diff",
        section="2-3-6",
        stem="负数补码算术右移时，数值位空出的位置应补（  ）",
        options=(
            "补 0",
            "补 1",
            "补符号位的值",
            "补与移出位相同的值",
        ),
        answer_index=1,
        explain="负数补码算术右移补 1，左移补 0。这样右移等价于向 −∞ 取整的除以 2，"
        "保持数值语义。负数反码则左右移都补 1。",
    ),
    # ---------------- divisor-method：除法方法 ----------------
    ConceptQuestion(
        qid="Q023",
        tag="divisor-method",
        section="2-3-6",
        stem="原码恢复余数除法中，当部分余数减去除数得到负值时，下一步应（  ）",
        options=(
            "直接左移部分余数继续运算",
            "先把除数加回，恢复出原来的余数，再左移继续",
            "把商的该位记为 1",
            "立即结束运算",
        ),
        answer_index=1,
        explain="恢复余数法得名于此：余数为负说明该位上商 0，"
        "须把除数加回恢复原余数，再左移进入下一轮。",
    ),
    ConceptQuestion(
        qid="Q024",
        tag="divisor-method",
        section="2-3-6",
        stem="与原码恢复余数法相比，不恢复余数法（加减交替法）的特点是（  ）",
        options=(
            "不需要判断余数正负",
            "余数为负时不再恢复，而是下一轮改为加除数，按余数符号决定加或减",
            "只能用于整数除法",
            "商一定比恢复余数法少一位",
        ),
        answer_index=1,
        explain="不恢复余数法省去恢复步骤：余数为负时下一轮改做加法，"
        "为正时做减法，故又称加减交替法，平均速度更快。",
    ),
    # ---------------- c-type-width：C 语言类型宽度 ----------------
    ConceptQuestion(
        qid="Q025",
        tag="c-type-width",
        section="2-1",
        stem="在常见的 32 位/64 位平台上，C 语言的 int 与 char 分别占（  ）字节",
        options=(
            "1 和 1",
            "4 和 1",
            "4 和 2",
            "2 和 1",
        ),
        answer_index=1,
        explain="int 为 4 字节，char 恒为 1 字节。short 为 2 字节，"
        "double 为 8 字节。char 的宽度在所有平台上固定为 1 字节。",
    ),
    ConceptQuestion(
        qid="Q026",
        tag="c-type-width",
        section="2-1",
        stem="C 语言中执行 `(char)200` 后，其值最可能是（  ）",
        options=(
            "200",
            "−56",
            "56",
            "−200",
        ),
        answer_index=1,
        explain="char 为 1 字节有符号，200 超出其值域 [−128, 127]，"
        "按位截断：200 − 256 = −56。若为 unsigned char 则得 200。",
    ),
)


def gen(rng: random.Random, used: set[str] | None = None) -> Item:
    """抽一道概念选择题（规格 §4.4 ①）。

    `used` 为已出题的 qid 集合，用于在题库内做去重。
    """
    used = used or set()
    pool = [q for q in BANK if q.qid not in used] or list(BANK)
    q = rng.choice(pool)

    letters = "ABCD"
    options_md = "\n".join(
        f"   {letters[i]}. {opt}" for i, opt in enumerate(q.options)
    )
    stem_md = f"{q.stem}\n{options_md}"

    answer_md = (
        f"**{letters[q.answer_index]}**（{q.options[q.answer_index]}）\n"
        f"   解析：{q.explain}"
    )

    def check() -> bool:
        return q.check()

    return Item(
        id=f"M1:{q.qid}",
        section=q.section,
        stem=stem_md,
        answer=answer_md,
        check=check,
    )


def validate_bank() -> None:
    """题库结构与覆盖度校验（规格 §4.4 ① 校验 1、2）。校验失败抛 GenerationError。"""
    for q in BANK:
        if not q.check():
            raise GenerationError(f"概念题 {q.qid} 结构不合法")

    qids = [q.qid for q in BANK]
    if len(qids) != len(set(qids)):
        dupes = sorted({x for x in qids if qids.count(x) > 1})
        raise GenerationError(f"概念题 qid 重复：{dupes}")

    counts: dict[str, int] = {}
    for q in BANK:
        counts[q.tag] = counts.get(q.tag, 0) + 1
    missing = [t for t in REQUIRED_TAGS if counts.get(t, 0) < MIN_PER_TAG]
    if missing:
        raise GenerationError(
            f"以下考点标签题量不足 {MIN_PER_TAG} 道：{missing}"
        )
