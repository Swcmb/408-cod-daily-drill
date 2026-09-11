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
    # ================ 批 2：Q027 ~ Q051 ================
    ConceptQuestion(
        qid="Q027",
        tag="machine-truth",
        section="2-1",
        stem="机器数的字长指的是（  ）",
        options=(
            "机器数中数值位的位数",
            "机器数占用的二进制总位数，含符号位",
            "小数点后的位数",
            "存储该数所用的字节数的两倍",
        ),
        answer_index=1,
        explain="字长是机器数占用的总位数，包含符号位。例如 8 位定点数即 1 符号位加 7 数值位。",
    ),
    ConceptQuestion(
        qid="Q028",
        tag="machine-truth",
        section="2-1",
        stem="同一个真值 −1，在 8 位补码与 8 位原码下的机器数分别是（  ）",
        options=(
            "11111111 与 10000001",
            "10000001 与 11111111",
            "11111111 与 10000000",
            "01111111 与 10000001",
        ),
        answer_index=0,
        explain="−1 的原码为符号位 1 加数值位 0000001，即 10000001；"
        "反码 11111110，补码再加 1 得 11111111。",
    ),
    ConceptQuestion(
        qid="Q029",
        tag="fixed-point",
        section="2-1",
        stem="若约定小数点在符号位之后、数值位之前，则该机器数表示的是（  ）",
        options=("定点整数", "定点小数", "浮点数", "无符号数"),
        answer_index=1,
        explain="小数点约定在符号位与数值位之间，数值部分全部是小数位，这就是定点小数；"
        "若约定在最低位之后则为定点整数。",
    ),
    ConceptQuestion(
        qid="Q030",
        tag="fixed-point",
        section="2-1",
        stem="下列数据中，不适合用定点数表示的是（  ）",
        options=(
            "计数器中的整数个数值",
            "同时包含 $10^{-20}$ 与 $10^{20}$ 量级的物理量",
            "定点小数形式的比例系数",
            "内存地址",
        ),
        answer_index=1,
        explain="定点数小数点位置固定，无法兼顾极小与极大两个量级；"
        "这类数据需要浮点数，用阶码动态改变小数点位置。",
    ),
    ConceptQuestion(
        qid="Q031",
        tag="float-struct",
        section="2-4-1",
        stem="若浮点数的阶码位数增加、尾数位数减少，则（  ）",
        options=(
            "表示范围扩大，精度下降",
            "表示范围缩小，精度提高",
            "表示范围与精度同时提高",
            "两者都不受影响",
        ),
        answer_index=0,
        explain="阶码管范围、尾数管精度，二者此消彼长。总字长不变时，"
        "阶码加长则范围变大而尾数变短、精度下降。",
    ),
    ConceptQuestion(
        qid="Q032",
        tag="float-struct",
        section="2-4-1",
        stem="浮点数的溢出通常由（  ）引起",
        options=(
            "尾数运算结果超出尾数表示范围",
            "阶码运算结果超出阶码可表示的范围",
            "尾数规格化次数过多",
            "符号位取反",
        ),
        answer_index=1,
        explain="阶码决定数值范围，因此上溢与下溢都以阶码是否越界为判据。"
        "尾数超出只表现为精度损失或需要右规，不叫溢出。",
    ),
    ConceptQuestion(
        qid="Q033",
        tag="code-range",
        section="2-3-6",
        stem="8 位反码能表示的真值范围是（  ）",
        options=("−128 ~ +127", "−127 ~ +127", "−127 ~ +128", "0 ~ 255"),
        answer_index=1,
        explain="反码与原码一样有 +0（00000000）与 −0（11111111）两种零，"
        "故范围为 −127~+127，不能表示 −128。",
    ),
    ConceptQuestion(
        qid="Q034",
        tag="code-range",
        section="2-3-6",
        stem="在 8 位字长下，下列真值中只能用补码表示、原码与反码都无法表示的是（  ）",
        options=("+127", "−127", "−128", "−0"),
        answer_index=2,
        explain="−128 需要 8 位全部承载信息（10000000），而原码与反码要把最高位留给符号，"
        "剩余 7 位最多表示 −127，故 −128 仅补码可表示。",
    ),
    ConceptQuestion(
        qid="Q035",
        tag="zero-unique",
        section="2-3-6",
        stem="8 位反码中，11111111 表示的真值是（  ）",
        options=("−0", "−1", "−128", "+255"),
        answer_index=0,
        explain="反码的 11111111 是 −0 的编码，与 +0 的 00000000 重复。"
        "正因如此反码比补码少表示一个数。",
    ),
    ConceptQuestion(
        qid="Q036",
        tag="zero-unique",
        section="2-3-6",
        stem="移码中 0 的编码是（  ）",
        options=("00000000", "10000000", "11111111", "既有 00000000 也有 10000000"),
        answer_index=1,
        explain="移码 = 补码符号位取反，补码的 0 是 00000000，"
        "取反符号位后得 10000000，且表示唯一。",
    ),
    ConceptQuestion(
        qid="Q037",
        tag="code-convert",
        section="2-3-6",
        stem="已知 [x]补 = 11010010，则 [x]原 是（  ）",
        options=("11101110", "10101110", "10110010", "11010001"),
        answer_index=1,
        explain="由补码求原码：符号位不变，数值位按「取反加一」还原。"
        "11010010 的数值位 1010010 取反得 0101101，加 1 得 0101110，"
        "拼上符号位即 10101110。",
    ),
    ConceptQuestion(
        qid="Q038",
        tag="code-convert",
        section="2-3-6",
        stem="一个真值的移码与补码相比，数值位（  ）",
        options=("也取反", "完全相同", "等于原码数值位", "需要加 1"),
        answer_index=1,
        explain="移码只把符号位取反，数值位与补码完全一致。"
        "这也是移码能保持大小顺序、便于比较阶码的原因。",
    ),
    ConceptQuestion(
        qid="Q039",
        tag="normalize-purpose",
        section="2-4-1",
        stem="原码表示的浮点数，其规格化尾数应满足（  ）",
        options=("形如 0.1xxxx 或 1.1xxxx", "形如 0.0xxxx 或 1.0xxxx", "首位必须为 0", "尾数必须为纯整数"),
        answer_index=0,
        explain="原码尾数规格化要求数值位最高位为 1：正数为 0.1xxxx，负数为 1.1xxxx。"
        "补码则要求 1.0xxxx（负数），两者判定不同。",
    ),
    ConceptQuestion(
        qid="Q040",
        tag="normalize-purpose",
        section="2-4-1",
        stem="浮点数运算中，尾数求和后若结果绝对值小于 0.5，通常需要（  ）",
        options=(
            "右规：尾数右移、阶码加 1",
            "左规：尾数左移、阶码减 1",
            "直接舍去低位",
            "判定为下溢并结束",
        ),
        answer_index=1,
        explain="尾数过小说明有效位未到位，应左规并相应减阶码，"
        "使尾数重新回到 0.1xxx（或 1.0xxx）的形式。",
    ),
    ConceptQuestion(
        qid="Q041",
        tag="ieee-offset",
        section="2-4-1",
        stem="IEEE 754 双精度浮点数的阶码位数与偏移量分别是（  ）",
        options=("8 位与 127", "11 位与 1023", "11 位与 1024", "8 位与 128"),
        answer_index=1,
        explain="双精度为 1+11+52，偏移量 $2^{11-1}-1 = 1023$。"
        "C 项的 1024 是 $2^{10}$，常见误记。",
    ),
    ConceptQuestion(
        qid="Q042",
        tag="ieee-offset",
        section="2-4-1",
        stem="IEEE 754 单精度数 `0 10000010 01010000000000000000000` 的真值是（  ）",
        options=("5.25", "10.5", "21.0", "1.05"),
        answer_index=1,
        explain="阶码 10000010 为 130，减去偏移量 127 得 3；"
        "尾数含隐含位为 1.0101 即 1.3125；$1.3125 \\times 2^3 = 10.5$。",
    ),
    ConceptQuestion(
        qid="Q043",
        tag="ieee-special",
        section="2-4-1",
        stem="IEEE 754 中，若要表示 +0，则（  ）",
        options=(
            "阶码全 0，尾数全 0，符号位 0",
            "阶码全 0，尾数全 0，符号位 1",
            "阶码全 1，尾数全 0",
            "阶码全 0，尾数最高位为 1",
        ),
        answer_index=0,
        explain="阶码与尾数全 0、符号位为 0 表示 +0；符号位为 1 则表示 −0。"
        "二者在数值比较中相等。",
    ),
    ConceptQuestion(
        qid="Q044",
        tag="ieee-special",
        section="2-4-1",
        stem="关于 IEEE 754 的非规格化数，下列说法正确的是（  ）",
        options=(
            "尾数隐含的整数位为 1",
            "尾数隐含的整数位为 0，配合最小阶码可表示更接近 0 的数",
            "只能表示正数",
            "其阶码字段全为 1",
        ),
        answer_index=1,
        explain="非规格化数的阶码字段全 0，隐含整数位为 0（不是 1），"
        "使可表示的绝对值从 $2^{-126}$ 平滑延伸到 0 附近。",
    ),
    ConceptQuestion(
        qid="Q045",
        tag="overflow-detect",
        section="2-3-6",
        stem="补码加减运算中，判断溢出的三种常用方法不包括（  ）",
        options=(
            "根据运算结果的符号位判断",
            "采用双符号位（变形补码）",
            "最高数值位进位与符号位进位异或",
            "比较两个操作数的绝对值大小",
        ),
        answer_index=3,
        explain="前三种都是标准溢出检测法。比较绝对值大小并不能判断补码加减是否溢出，"
        "因为溢出只取决于同号相加（或异号相减）的结果是否越界。",
    ),
    ConceptQuestion(
        qid="Q046",
        tag="overflow-detect",
        section="2-3-6",
        stem="两个补码表示的数相加，下列情况中一定不会发生溢出的是（  ）",
        options=("两正数相加", "两负数相加", "一正一负相加", "两数绝对值相等"),
        answer_index=2,
        explain="异号相加的绝对值不会超过两数中较大的绝对值，结果必在值域内。"
        "同号相加才可能越界，符号位判断法正是基于这一点。",
    ),
    ConceptQuestion(
        qid="Q047",
        tag="shift-diff",
        section="2-3-6",
        stem="8 位无符号数 10110010 逻辑左移 1 位后是（  ）",
        options=("01100100", "01011001", "11001000", "01100101"),
        answer_index=0,
        explain="逻辑左移最高位移出并丢弃，最低位补 0："
        "10110010 左移得 01100100。",
    ),
    ConceptQuestion(
        qid="Q048",
        tag="shift-diff",
        section="2-3-6",
        stem="循环移位与逻辑移位的关键差别在于（  ）",
        options=(
            "循环移位不改变数值大小",
            "循环移位把移出的位补到另一端，信息不丢失",
            "循环移位只能右移",
            "循环移位不改变符号位",
        ),
        answer_index=1,
        explain="循环移位把移出的位回填到另一端，因此各二进制位的总数不变；"
        "逻辑移位则丢弃移出位、空位补 0。",
    ),
    ConceptQuestion(
        qid="Q049",
        tag="divisor-method",
        section="2-3-6",
        stem="原码除法中，若被除数绝对值大于等于除数绝对值，则（  ）",
        options=(
            "商一定溢出，需先做溢出判断",
            "商为定点小数且必然小于 1",
            "余数一定为负",
            "结果不受影响",
        ),
        answer_index=0,
        explain="定点小数除法的商也必须落在定点小数可表示范围内，"
        "因此要求被除数绝对值小于除数绝对值；否则商会上溢，须先行判断并拒绝。",
    ),
    ConceptQuestion(
        qid="Q050",
        tag="divisor-method",
        section="2-3-6",
        stem="补码不恢复余数除法中，商的末位通常（  ）",
        options=("按规则精确求出", "恒置为 1", "恒置为 0", "取余数的符号位"),
        answer_index=1,
        explain="该算法的商末位采用「恒置 1」处理，使商的误差不超过一个末位单位，"
        "因此验算时 $商 \\times 除数 + 余数$ 与真值允许相差至多一个 ulp。",
    ),
    ConceptQuestion(
        qid="Q051",
        tag="c-type-width",
        section="2-1",
        stem="C 语言中 `(unsigned char)-1` 的值是（  ）",
        options=("-1", "0", "255", "128"),
        answer_index=2,
        explain="unsigned char 为 1 字节无符号，值域 0~255。"
        "−1 按模 $2^8$ 截断得 255。",
    ),
    # ================ 批 3：Q052 ~ Q084 ================
    ConceptQuestion(
        qid="Q052",
        tag="machine-truth",
        section="2-1",
        stem="下列关于「真值」的表述，正确的是（  ）",
        options=(
            "真值是机器中实际存储的二进制串",
            "真值是带正负号的实际数值，机器数则是它在机器中的编码",
            "真值一定是十进制数",
            "真值只能表示整数",
        ),
        answer_index=1,
        explain="真值是数学意义上的实际数值（带符号），机器数是它的机器编码。"
        "真值也可以用二进制书写，不限于十进制。",
    ),
    ConceptQuestion(
        qid="Q053",
        tag="machine-truth",
        section="2-1",
        stem="同一个真值在 8 位与 16 位补码下的机器数（  ）",
        options=(
            "完全相同",
            "位数不同，但最高位都是符号位，且按符号位扩展后对应同一真值",
            "16 位的表示范围更小",
            "8 位的能表示更大范围",
        ),
        answer_index=1,
        explain="字长不同则机器数位数不同；同一真值在两种字长下的编码按符号位扩展即可对应。"
        "16 位补码的值域更大。",
    ),
    ConceptQuestion(
        qid="Q054",
        tag="machine-truth",
        section="2-1",
        stem="已知某机器数为 11101001（8 位补码），其对应的真值是（  ）",
        options=("+233", "−23", "−24", "+23"),
        answer_index=1,
        explain="补码 11101001 符号位为 1，取反得 00010110，加 1 得 00010111 即 23，"
        "故真值为 −23。若按无符号解读才会得到 233。",
    ),
    ConceptQuestion(
        qid="Q055",
        tag="fixed-point",
        section="2-1",
        stem="8 位补码定点小数（1 符号 + 7 数值）能表示的绝对值最大的负数是（  ）",
        options=("−1", "−0.5", "−0.9921875", "−0.0078125"),
        answer_index=0,
        explain="补码定点小数 1.0000000 的值为 −1，是绝对值最大的负数。"
        "该点与原码不同 —— 原码绝对值最大为 −0.1111111。",
    ),
    ConceptQuestion(
        qid="Q056",
        tag="fixed-point",
        section="2-1",
        stem="8 位定点小数（1 符号 + 7 数值）能表示的最小正数是（  ）",
        options=("$2^{-7}$", "$2^{-8}$", "1", "0.5"),
        answer_index=0,
        explain="7 位小数位可表示的最小非零正数为 $0.0000001_2 = 2^{-7}$。",
    ),
    ConceptQuestion(
        qid="Q057",
        tag="fixed-point",
        section="2-1",
        stem="关于定点数的运算，下列说法正确的是（  ）",
        options=(
            "定点数加减不需要考虑溢出",
            "定点数加减与整数加减在硬件上基本一致，但须做溢出判断",
            "定点数乘除与整数运算完全不同",
            "定点小数不能做乘法",
        ),
        answer_index=1,
        explain="定点数本质上是约定好小数点位置的整数，运算电路与整数一致，"
        "但结果的位数与溢出判定需按约定处理。",
    ),
    ConceptQuestion(
        qid="Q058",
        tag="float-struct",
        section="2-4-1",
        stem="若某浮点数的阶码为 3 位补码，则阶码可表示的范围是（  ）",
        options=("−8 ~ +7", "−4 ~ +3", "0 ~ 7", "−3 ~ +4"),
        answer_index=1,
        explain="3 位补码的范围是 $[-2^{2},\\ 2^{2}-1]$ 即 −4~+3。"
        "阶码范围直接决定浮点数的表示范围。",
    ),
    ConceptQuestion(
        qid="Q059",
        tag="float-struct",
        section="2-4-1",
        stem="浮点数 $0.1101 \\times 2^{5}$ 与 $0.01101 \\times 2^{6}$ 的关系是（  ）",
        options=("前者更大", "后者更大", "二者数值相等", "无法比较"),
        answer_index=2,
        explain="尾数右移一位、阶码加一，小数点位置整体不变，数值相等。"
        "这正是规格化与对阶所依据的性质。",
    ),
    ConceptQuestion(
        qid="Q060",
        tag="float-struct",
        section="2-4-1",
        stem="关于浮点数的下溢，下列说法正确的是（  ）",
        options=(
            "下溢发生在阶码小于最小值时，一般按机器零处理",
            "下溢发生在阶码大于最大值时，一般按无穷大处理",
            "下溢与阶码无关",
            "下溢表示尾数为 0",
        ),
        answer_index=0,
        explain="阶码小于最小可表示值时发生下溢，一般按机器零处理；"
        "阶码超出最大值才是上溢，按溢出处理。",
    ),
    ConceptQuestion(
        qid="Q061",
        tag="code-range",
        section="2-3-6",
        stem="8 位移码能表示的真值范围是（  ）",
        options=("−127 ~ +127", "−128 ~ +127", "0 ~ 255", "−128 ~ +128"),
        answer_index=1,
        explain="移码 = 补码符号位取反，值域与补码相同，为 −128~+127。"
        "注意其符号位为 1 时表示正数。",
    ),
    ConceptQuestion(
        qid="Q062",
        tag="code-range",
        section="2-3-6",
        stem="8 位字长有 256 个编码，补码能表示 256 个真值，而原码只能表示 255 个，原因是（  ）",
        options=(
            "原码少了一位数值位",
            "原码的 10000000 与 00000000 都用在 0 上，浪费了一个编码",
            "原码不能表示正数",
            "原码的符号位不占位",
        ),
        answer_index=1,
        explain="原码中 +0 与 −0 各占一个编码却表示同一真值，"
        "因此可表示的真值数比编码数少 1。补码的零唯一，故能多表示一个 −128。",
    ),
    ConceptQuestion(
        qid="Q063",
        tag="code-range",
        section="2-3-6",
        stem="用 8 位表示时，真值 −128 的移码是（  ）",
        options=("00000000", "10000000", "01111111", "11111111"),
        answer_index=0,
        explain="−128 的补码为 10000000，符号位取反得移码 00000000。"
        "移码的编码顺序与真值大小顺序一致，故最小真值对应最小编码。",
    ),
    ConceptQuestion(
        qid="Q064",
        tag="zero-unique",
        section="2-3-6",
        stem="关于「0 的表示唯一」，下列说法正确的是（  ）",
        options=(
            "只有原码的零唯一",
            "补码与移码的零唯一，原码与反码的零不唯一",
            "四种码的零都不唯一",
            "移码的零不唯一",
        ),
        answer_index=1,
        explain="原码与反码都有 +0/−0 两种编码；补码与移码的零编码唯一。"
        "零唯一使补码的值域比原码多一个数。",
    ),
    ConceptQuestion(
        qid="Q065",
        tag="zero-unique",
        section="2-3-6",
        stem="在原码中，00000000 与 10000000 分别表示（  ）",
        options=("+0 与 −0", "0 与 −128", "+0 与 +0", "0 与 0"),
        answer_index=0,
        explain="原码的符号位独立表示正负，数值位全 0 时符号位取 0 或 1 分别得 +0 与 −0，"
        "二者数值相等但编码不同。",
    ),
    ConceptQuestion(
        qid="Q066",
        tag="code-convert",
        section="2-3-6",
        stem="已知 [x]补 = 10000000（8 位），则 x 的原码与反码（  ）",
        options=(
            "分别为 10000000 与 11111111",
            "都不存在",
            "分别为 00000000 与 00000000",
            "分别为 11111111 与 10000000",
        ),
        answer_index=1,
        explain="该补码表示 −128，而 8 位原码与反码的值域只到 −127，"
        "因此 −128 在这两种码下无法表示。",
    ),
    ConceptQuestion(
        qid="Q067",
        tag="code-convert",
        section="2-3-6",
        stem="已知 [x]移 = 00101110，则 x 的真值是（  ）",
        options=("+46", "−82", "+82", "−46"),
        answer_index=1,
        explain="移码符号位取反得补码 10101110，其真值为 −82"
        "（10101110 取反得 01010001，加 1 得 01010010 即 82）。",
    ),
    ConceptQuestion(
        qid="Q068",
        tag="code-convert",
        section="2-3-6",
        stem="对同一个负真值，其原码与补码的数值位（  ）",
        options=(
            "完全相同",
            "一般不同：补码数值位 = 原码数值位取反后加 1",
            "完全相同但符号位不同",
            "互为反码",
        ),
        answer_index=1,
        explain="负数补码由原码数值位取反加 1 得到（符号位保持 1），"
        "因此两者数值位一般不同，只有原码数值位全 0 时才一致。",
    ),
    ConceptQuestion(
        qid="Q069",
        tag="normalize-purpose",
        section="2-4-1",
        stem="浮点数 $0.0011 \\times 2^{3}$ 规格化后应是（  ）（尾数为正）",
        options=(
            "$0.1100 \\times 2^{1}$",
            "$0.1100 \\times 2^{5}$",
            "$0.0110 \\times 2^{2}$",
            "$0.1000 \\times 2^{3}$",
        ),
        answer_index=0,
        explain="尾数左规两位使首位变为 1，阶码相应减 2：$3-2=1$。"
        "验算 $0.0011_2 \\times 8 = 1.5 = 0.1100_2 \\times 2$。",
    ),
    ConceptQuestion(
        qid="Q070",
        tag="normalize-purpose",
        section="2-4-1",
        stem="规格化时「左规」与「右规」的分工是（  ）",
        options=(
            "左规用于尾数过大，右规用于尾数过小",
            "左规用于尾数过小（左移、减阶），右规用于尾数过大（右移、加阶）",
            "二者可以互换使用",
            "右规只用于定点数",
        ),
        answer_index=1,
        explain="尾数绝对值过小时左移并减阶码；尾数溢出到符号位（双符号位为 01/10）时"
        "右移并加阶码。两者方向相反，不可互换。",
    ),
    ConceptQuestion(
        qid="Q071",
        tag="normalize-purpose",
        section="2-4-1",
        stem="下列关于规格化的说法，错误的是（  ）",
        options=(
            "规格化能保证浮点数表示的唯一性",
            "规格化能提高尾数有效数字的利用率",
            "规格化会改变浮点数的数值",
            "补码规格化尾数为负时应形如 1.0xxxx",
        ),
        answer_index=2,
        explain="规格化只改变尾数与阶码的组合形式，数值本身不变 —— "
        "左规与右规都同时调整阶码以保持数值守恒。这正是校验时必须验数值守恒的原因。",
    ),
    ConceptQuestion(
        qid="Q072",
        tag="ieee-offset",
        section="2-4-1",
        stem="IEEE 754 单精度数中，阶码字段 10000010 对应的实际阶码值是（  ）",
        options=("130", "3", "2", "−3"),
        answer_index=1,
        explain="阶码字段 10000010 为 130，减去偏移量 127 得实际阶码 3。",
    ),
    ConceptQuestion(
        qid="Q073",
        tag="ieee-offset",
        section="2-4-1",
        stem="IEEE 754 采用偏移量表示阶码，其好处是（  ）",
        options=(
            "提高尾数精度",
            "使阶码字段可按无符号整数直接比较大小",
            "扩大表示范围",
            "避免出现非规格化数",
        ),
        answer_index=1,
        explain="加偏移量后阶码全为非负，浮点数的整体大小顺序与按位比较无符号整数的结果一致，"
        "便于硬件直接比较浮点数大小。",
    ),
    ConceptQuestion(
        qid="Q074",
        tag="ieee-offset",
        section="2-4-1",
        stem="IEEE 754 单精度中，规格化数的阶码字段取值范围是（  ）",
        options=("0 ~ 255", "1 ~ 254", "0 ~ 254", "1 ~ 255"),
        answer_index=1,
        explain="阶码字段全 0 保留给非规格化数与零，全 1 保留给 ∞ 与 NaN，"
        "故规格化数只用 1~254，对应实际阶码 −126~+127。",
    ),
    ConceptQuestion(
        qid="Q075",
        tag="ieee-special",
        section="2-4-1",
        stem="IEEE 754 中，$+\\infty$ 与 $-\\infty$ 的编码区别在于（  ）",
        options=("阶码不同", "尾数不同", "仅符号位不同", "完全相同"),
        answer_index=2,
        explain="两者的阶码字段均为全 1、尾数均为全 0，只有符号位不同。",
    ),
    ConceptQuestion(
        qid="Q076",
        tag="ieee-special",
        section="2-4-1",
        stem="关于 NaN，下列说法正确的是（  ）",
        options=(
            "NaN 等于 0",
            "NaN 与任何值（包括它自己）比较都不相等",
            "NaN 的阶码字段全为 0",
            "NaN 可以参与排序",
        ),
        answer_index=1,
        explain="NaN 由非法运算（如 0/0、∞−∞）产生，其比较语义是「与任何值都不相等」，"
        "包括与自身比较。其阶码字段为全 1、尾数非 0。",
    ),
    ConceptQuestion(
        qid="Q077",
        tag="ieee-special",
        section="2-4-1",
        stem="IEEE 754 单精度能表示的最小正规格化数是（  ）",
        options=("$2^{-126}$", "$2^{-127}$", "$2^{-149}$", "$2^{-128}$"),
        answer_index=0,
        explain="阶码字段最小为 1，对应实际阶码 −126，尾数为 1.0，"
        "故最小正规格化数为 $2^{-126}$。$2^{-149}$ 是非规格化数能达到的最小正值。",
    ),
    ConceptQuestion(
        qid="Q078",
        tag="overflow-detect",
        section="2-3-6",
        stem="变形补码中，若运算结果的两位符号位为 11，表示（  ）",
        options=("正溢出", "负溢出", "无溢出且结果为负", "无溢出且结果为正"),
        answer_index=2,
        explain="两位符号位相同表示无溢出：00 结果为正，11 结果为负。"
        "01 与 10 才是溢出。",
    ),
    ConceptQuestion(
        qid="Q079",
        tag="overflow-detect",
        section="2-3-6",
        stem="8 位补码加法中，$+127 + (+1)$ 会（  ）",
        options=(
            "正溢出，机器中保留的低 8 位为 10000000",
            "负溢出",
            "无溢出，结果为 +128",
            "结果恰好为 0",
        ),
        answer_index=0,
        explain="两正数相加得到负的结果，属正溢出。8 位补码值域上限为 +127，"
        "128 已越界，机器中保留低 8 位得 10000000，按补码解读为 −128。",
    ),
    ConceptQuestion(
        qid="Q080",
        tag="overflow-detect",
        section="2-3-6",
        stem="采用双符号位（变形补码）进行加减运算，除了判断溢出，还有一个好处是（  ）",
        options=(
            "可以省去进位判断",
            "最高符号位始终代表真正的符号，便于判断结果正负",
            "可以自动完成规格化",
            "可以省略尾数运算",
        ),
        answer_index=1,
        explain="双符号位中最高位始终是正确的符号位，即使发生溢出也能看出真实符号方向，"
        "第二个符号位则用于指示溢出。",
    ),
    ConceptQuestion(
        qid="Q081",
        tag="shift-diff",
        section="2-3-6",
        stem="8 位循环右移 `10110010` 一位的结果是（  ）",
        options=("01011001", "11011001", "10101100", "01100100"),
        answer_index=0,
        explain="循环右移把最低位 0 移到最高位：`10110010` → `01011001`。"
        "B 项是算术右移的结果，会改变 1 的个数。",
    ),
    ConceptQuestion(
        qid="Q082",
        tag="shift-diff",
        section="2-3-6",
        stem="负数原码算术左移与算术右移时，数值位的空位（  ）",
        options=("左移补 0，右移补 1", "一律补 0", "一律补 1", "左移补 1，右移补 0"),
        answer_index=1,
        explain="原码的数值位表示绝对值，空位一律补 0，使左移等价于 ×2、右移等价于 ÷2。"
        "「一律补 1」属于反码（左右均补 1）；补码则左移补 0、右移补 1。",
    ),
    ConceptQuestion(
        qid="Q083",
        tag="divisor-method",
        section="2-3-6",
        stem="原码一位除法中，商与余数的符号分别是（  ）",
        options=(
            "商的符号由两操作数符号异或决定，余数符号与被除数相同",
            "商与余数的符号都与被除数相同",
            "商与余数的符号都由除数决定",
            "商的符号恒为正",
        ),
        answer_index=0,
        explain="原码除法中符号位单独处理：商的符号 = 被除数符号 ⊕ 除数符号；"
        "余数的符号取与被除数相同，以便验算时余数的量纲正确。",
    ),
    ConceptQuestion(
        qid="Q084",
        tag="divisor-method",
        section="2-3-6",
        stem="检验定点除法结果是否正确，常用的验算关系是（  ）",
        options=(
            "商 + 余数 = 被除数",
            "商 × 除数 + 余数 = 被除数（补码不恢复余数法允许相差一个末位单位）",
            "商 × 被除数 = 除数",
            "余数 × 除数 = 商",
        ),
        answer_index=1,
        explain="除法验算通式为 $商 \\times 除数 + 余数 = 被除数$。"
        "补码不恢复余数法的商末位恒置 1，故允许与精确值相差至多一个 ulp。",
    ),
    # ================ 批 4：Q085 ~ Q117 ================
    ConceptQuestion(
        qid="Q085",
        tag="machine-truth",
        section="2-1",
        stem="在计算机中，符号位通常位于机器数的（  ）",
        options=(
            "最低位",
            "最高位",
            "中间任意位置",
            "不占位，单独存储",
        ),
        answer_index=1,
        explain="符号位固定放在最高位，数值位紧随其后。这也是按位比较补码大小"
        "能得到正确大小关系的前提之一。",
    ),
    ConceptQuestion(
        qid="Q086",
        tag="machine-truth",
        section="2-1",
        stem="关于机器数的符号位，下列说法正确的是（  ）",
        options=(
            "符号位只用来区分正负，不参与任何运算",
            "在补码加减运算中符号位与数值位一起参与运算",
            "符号位在移位运算中始终参与移位",
            "符号位在浮点数的尾数中不存在",
        ),
        answer_index=1,
        explain="补码把符号位纳入运算，这正是补码加减可以用同一套加法电路的原因。"
        "算术移位时符号位固定不动；浮点尾数同样有符号位。",
    ),
    ConceptQuestion(
        qid="Q087",
        tag="machine-truth",
        section="2-1",
        stem="下列数据表示中，属于「机器数」的是（  ）",
        options=(
            "数学上的数值 −23",
            "内存中存储的 8 位串 11101001（按补码约定）",
            "纸面上写的 −10111",
            "题目中的真值 −23",
        ),
        answer_index=1,
        explain="机器数是真值在机器中的编码形式。其余三项都是真值的书面表示，"
        "尚未按机器约定编码。",
    ),
    ConceptQuestion(
        qid="Q088",
        tag="fixed-point",
        section="2-1",
        stem="关于定点数与整数，下列说法正确的是（  ）",
        options=(
            "定点数就是整数",
            "定点整数的小数点约定在最低位之后，取值仍是整数",
            "定点小数不能参与加减运算",
            "定点数的位数越多，表示范围越小",
        ),
        answer_index=1,
        explain="定点整数是小数点约定在最低位之后的定点数，其运算与整数一致。"
        "位数越多，可表示的范围越大。",
    ),
    ConceptQuestion(
        qid="Q089",
        tag="fixed-point",
        section="2-1",
        stem="若 8 位定点小数（1 符号 + 7 数值）的补码为 10100000，其真值是（  ）",
        options=("−0.25", "−0.75", "−0.375", "+0.25"),
        answer_index=1,
        explain="补码 1.0100000 取反得 0.1011111，加 1 得 0.1100000 即 0.75，"
        "故真值为 −0.75。",
    ),
    ConceptQuestion(
        qid="Q090",
        tag="float-struct",
        section="2-4-1",
        stem="浮点数的表示范围由（  ）决定",
        options=(
            "尾数的位数",
            "阶码的位数与基数",
            "符号位的位数",
            "尾数与阶码的位数之和",
        ),
        answer_index=1,
        explain="阶码的位数与基数共同决定可表示的量级跨度，即表示范围；"
        "尾数位数决定精度。",
    ),
    ConceptQuestion(
        qid="Q091",
        tag="float-struct",
        section="2-4-1",
        stem="某浮点数字长固定，若把基数由 2 改为 4，则（  ）",
        options=(
            "表示范围减小",
            "同样阶码位数下可表示的范围增大，但尾数中可能出现前导零",
            "精度提高且范围不变",
            "与基数无关",
        ),
        answer_index=1,
        explain="基数越大，阶码每变化 1 所跨越的量级越大，范围随之扩大；"
        "代价是尾数的最高位可能为 0，需要额外规定规格化形式。",
    ),
    ConceptQuestion(
        qid="Q092",
        tag="float-struct",
        section="2-4-1",
        stem="浮点数 $0.1011 \\times 2^{-3}$ 中，若尾数与阶码都用补码表示，"
        "则阶码为 4 位时的编码是（  ）",
        options=("0011", "1101", "1011", "1100"),
        answer_index=1,
        explain="−3 的 4 位补码为 1101（取 3 的补码 0011 再取反加一）。",
    ),
    ConceptQuestion(
        qid="Q093",
        tag="code-range",
        section="2-3-6",
        stem="下列编码中，能表示的真值个数最多的是（  ）（同为 8 位）",
        options=("原码", "反码", "补码", "三者一样多"),
        answer_index=2,
        explain="8 位下原码与反码各能表示 255 个真值（零重复），"
        "补码能表示 256 个（多一个 −128）。移码与补码一样多。",
    ),
    ConceptQuestion(
        qid="Q094",
        tag="code-range",
        section="2-3-6",
        stem="用 8 位表示真值 +127 与 −127，下列编码中二者都能表示的是（  ）",
        options=(
            "仅补码",
            "原码、反码、补码都可以",
            "仅原码",
            "仅移码",
        ),
        answer_index=1,
        explain="±127 落在所有四种码的值域内（原码与反码为 −127~+127，补码与移码更宽），"
        "因此四种码都能表示。",
    ),
    ConceptQuestion(
        qid="Q095",
        tag="zero-unique",
        section="2-3-6",
        stem="零的表示唯一对补码的一个直接好处是（  ）",
        options=(
            "使补码不需要符号位",
            "省下的一个编码可用于表示最小负数，扩大了值域",
            "使补码不能表示正数",
            "使补码的运算不需要进位",
        ),
        answer_index=1,
        explain="原码与反码各有一个编码被 −0 浪费，补码零唯一，"
        "于是多出的 10000000 用来表示 −128，值域比原码多一个数。",
    ),
    ConceptQuestion(
        qid="Q096",
        tag="zero-unique",
        section="2-3-6",
        stem="在 8 位补码中，与 00000000 表示同一数值的编码是（  ）",
        options=(
            "10000000，因为它是 −0",
            "不存在其他编码",
            "11111111",
            "01111111",
        ),
        answer_index=1,
        explain="补码的零表示唯一，10000000 表示的是 −128 而非 −0，"
        "因此没有第二个编码表示零。",
    ),
    ConceptQuestion(
        qid="Q097",
        tag="zero-unique",
        section="2-3-6",
        stem="若某机器中同时存在 +0 与 −0 两种编码，则该机器采用的编码方式可能是（  ）",
        options=("补码", "移码", "原码或反码", "无符号数"),
        answer_index=2,
        explain="只有原码与反码存在 ±0 两种编码；补码与移码的零编码唯一。",
    ),
    ConceptQuestion(
        qid="Q098",
        tag="code-convert",
        section="2-3-6",
        stem="已知原码 11100110，则其补码是（  ）",
        options=("10011001", "10011010", "11100110", "00011010"),
        answer_index=1,
        explain="原码 11100110 的真值为 −102。数值位 1100110 取反得 0011001，"
        "加 1 得 0011010，拼上符号位为 10011010。",
    ),
    ConceptQuestion(
        qid="Q099",
        tag="code-convert",
        section="2-3-6",
        stem="已知反码 11001101，则其真值是（  ）",
        options=("−50", "−51", "−49", "+50"),
        answer_index=0,
        explain="反码 11001101 为负，数值位 1001101 取反得 0110010 即 50，"
        "故真值为 −50。",
    ),
    ConceptQuestion(
        qid="Q100",
        tag="code-convert",
        section="2-3-6",
        stem="同一真值 +49 的补码与移码分别是（  ）",
        options=(
            "00110001 与 10110001",
            "10110001 与 00110001",
            "00110001 与 00110001",
            "10110001 与 10110001",
        ),
        answer_index=0,
        explain="+49 为 00110001（补码），移码把符号位取反得 10110001。"
        "注意正数的移码符号位是 1。",
    ),
    ConceptQuestion(
        qid="Q101",
        tag="normalize-purpose",
        section="2-4-1",
        stem="若浮点数尾数的补码为 1.1001，要使其规格化应当（  ）",
        options=(
            "右移一位并加阶",
            "左移一位并减阶",
            "不需要处理，已规格化",
            "直接置零",
        ),
        answer_index=1,
        explain="补码负数规格化要求形如 1.0xxxx，而 1.1001 的数值位最高位是 1，"
        "需左移一位得 1.0010，阶码相应减 1。",
    ),
    ConceptQuestion(
        qid="Q102",
        tag="normalize-purpose",
        section="2-4-1",
        stem="下列关于规格化与溢出关系的说法，正确的是（  ）",
        options=(
            "规格化可以消除阶码溢出",
            "规格化时调整阶码可能引起阶码上溢或下溢，需要检测",
            "规格化与阶码无关",
            "规格化后一定不会溢出",
        ),
        answer_index=1,
        explain="左规减阶可能引发阶码下溢，右规加阶可能引发阶码上溢，"
        "因此规格化过程必须同步检测阶码是否越界。",
    ),
    ConceptQuestion(
        qid="Q103",
        tag="ieee-offset",
        section="2-4-1",
        stem="IEEE 754 单精度数 `1 01111110 10000000000000000000000` 的真值是（  ）",
        options=("−0.75", "−1.5", "0.75", "−0.375"),
        answer_index=0,
        explain="符号位 1 为负；阶码 01111110 为 126，减 127 得 −1；"
        "尾数含隐含位为 1.1 即 1.5；$1.5 \\times 2^{-1} = 0.75$，加符号得 −0.75。",
    ),
    ConceptQuestion(
        qid="Q104",
        tag="ieee-offset",
        section="2-4-1",
        stem="将真值 10.5 表示为 IEEE 754 单精度，其阶码字段是（  ）",
        options=("10000010", "01111110", "10000011", "01000010"),
        answer_index=0,
        explain="$10.5 = 1.0101_2 \\times 2^{3}$，实际阶码 3，"
        "加上偏移量 127 得 130，即 10000010。",
    ),
    ConceptQuestion(
        qid="Q105",
        tag="ieee-offset",
        section="2-4-1",
        stem="IEEE 754 双精度相比单精度，主要优势是（  ）",
        options=(
            "表示范围更大且精度更高",
            "只提高了精度，范围不变",
            "只扩大了范围，精度不变",
            "运算速度更快",
        ),
        answer_index=0,
        explain="双精度阶码 11 位（偏移 1023）使范围更大，尾数 52 位使精度更高，"
        "代价是占用 64 位存储。",
    ),
    ConceptQuestion(
        qid="Q106",
        tag="ieee-special",
        section="2-4-1",
        stem="IEEE 754 中，$+0$ 与 $-0$ 的关系是（  ）",
        options=(
            "在数值比较中相等，但编码不同",
            "编码相同",
            "−0 不存在",
            "二者在比较中不相等",
        ),
        answer_index=0,
        explain="两者的阶码与尾数都全 0，仅符号位不同；在数值比较中 $+0 = -0$。"
        "这与 NaN 的「与任何值都不相等」形成对照。",
    ),
    ConceptQuestion(
        qid="Q107",
        tag="ieee-special",
        section="2-4-1",
        stem="执行 $1.0/0.0$ 与 $0.0/0.0$ 在 IEEE 754 下分别得到（  ）",
        options=(
            "∞ 与 NaN",
            "NaN 与 ∞",
            "都是 ∞",
            "都是 NaN",
        ),
        answer_index=0,
        explain="非零数除以零得到带符号的无穷大；零除以零是未定义形式，得到 NaN。"
        "这正是 IEEE 754 引入这两种特殊编码的典型动机。",
    ),
    ConceptQuestion(
        qid="Q108",
        tag="ieee-special",
        section="2-4-1",
        stem="关于 IEEE 754 非规格化数的作用，下列说法正确的是（  ）",
        options=(
            "扩大可用阶码范围",
            "使最小规格化数与零之间平滑过渡，减少下溢时的精度突降",
            "提高运算速度",
            "替代 NaN 的作用",
        ),
        answer_index=1,
        explain="若无非规格化数，$2^{-126}$ 以下的数只能突然变为 0，"
        "丢失大量精度；非规格化数让这一区间也能被逐步表示。",
    ),
    ConceptQuestion(
        qid="Q109",
        tag="overflow-detect",
        section="2-3-6",
        stem="补码减法 $x - y$ 在硬件中通常实现为（  ）",
        options=(
            "专门的减法电路",
            "$[x]_补 + [-y]_补$，即对 $y$ 连同符号位取反加一后相加",
            "先转原码再相减",
            "无法用加法实现",
        ),
        answer_index=1,
        explain="补码把减法统一为加法：$[x-y]_补 = [x]_补 + [-y]_补$，"
        "其中 $[-y]_补$ 由 $[y]_补$ 连同符号位取反加一得到。",
    ),
    ConceptQuestion(
        qid="Q110",
        tag="overflow-detect",
        section="2-3-6",
        stem="在 8 位补码下，$(-128) + (-1)$ 的结果是（  ）",
        options=(
            "正溢出",
            "负溢出",
            "无溢出，结果为 −129",
            "结果恰好为 0",
        ),
        answer_index=1,
        explain="两负数相加得正，属负溢出。8 位补码下限为 −128，"
        "−129 已越界，故为负溢出。",
    ),
    ConceptQuestion(
        qid="Q111",
        tag="shift-diff",
        section="2-3-6",
        stem="对补码表示的数做算术右移一位，其数学效果是（  ）",
        options=(
            "乘以 2",
            "除以 2 并向 −∞ 取整",
            "除以 2 并向 0 取整",
            "保持不变",
        ),
        answer_index=1,
        explain="负数补码右移补 1，使结果等于向 −∞ 取整的除以 2。"
        "例如补码 11111111（−1）右移仍得 −1，而向 0 取整会得到 0。",
    ),
    ConceptQuestion(
        qid="Q112",
        tag="shift-diff",
        section="2-3-6",
        stem="若两个数位串的 1 的个数相同，则它们之间可能通过（  ）相互转换",
        options=(
            "逻辑移位",
            "循环移位",
            "算术移位",
            "任何移位都不行",
        ),
        answer_index=1,
        explain="循环移位只是把位做环形重排，1 的个数不变；"
        "逻辑移位与算术移位都会丢弃移出位或补入新位，通常改变 1 的个数。",
    ),
    ConceptQuestion(
        qid="Q113",
        tag="shift-diff",
        section="2-3-6",
        stem="8 位补码 `11111111` 算术左移一位的结果是（  ）",
        options=("11111110", "11111111", "01111111", "00000000"),
        answer_index=0,
        explain="符号位不动，数值位左移、空位补 0：`11111111` → `11111110`。"
        "原值 −1 左移后得 −2，符合乘 2 的语义。",
    ),
    ConceptQuestion(
        qid="Q114",
        tag="divisor-method",
        section="2-3-6",
        stem="定点小数除法需要先判断「被除数绝对值小于除数绝对值」，"
        "其目的是（  ）",
        options=(
            "保证余数为正",
            "防止商溢出（商必须仍是定点小数）",
            "减少运算步数",
            "保证除数不为零",
        ),
        answer_index=1,
        explain="定点小数的商必须落在 (−1, 1) 内，否则无法用定点小数表示，"
        "故需先判断以免商上溢。除数非零是另一条独立的约束。",
    ),
    ConceptQuestion(
        qid="Q115",
        tag="divisor-method",
        section="2-3-6",
        stem="用补码不恢复余数法得到的商与真值相比（  ）",
        options=(
            "完全相同",
            "误差不超过一个末位单位（因商末位恒置 1）",
            "误差可能达到半个商",
            "符号一定相反",
        ),
        answer_index=1,
        explain="商的末位恒置 1 使结果与精确商最多相差一个末位单位，"
        "因此验算时要允许这一误差，不能直接用等式判定。",
    ),
    ConceptQuestion(
        qid="Q116",
        tag="c-type-width",
        section="2-1",
        stem="C 语言中，`int` 与 `unsigned int` 相互转换时（  ）",
        options=(
            "数值一定不变",
            "按位保留，按目标类型的规则重新解读这串比特",
            "会直接报错",
            "总是变成 0",
        ),
        answer_index=1,
        explain="C 的类型转换不改变比特串，只改变解读方式。"
        "例如 int 的 −1 转成 unsigned int 会得到 4294967295。",
    ),
    ConceptQuestion(
        qid="Q117",
        tag="c-type-width",
        section="2-1",
        stem="C 语言中把 `double` 赋给 `int` 时（  ）",
        options=(
            "自动四舍五入",
            "向零截断取整，丢弃小数部分",
            "向 −∞ 取整",
            "保留小数部分",
        ),
        answer_index=1,
        explain="浮点到整型的转换是向零截断：3.9 得 3，−3.9 得 −3。"
        "这与算术右移的向 −∞ 取整不同。",
    ),
)


def gen(rng: random.Random, used: set[str] | None = None) -> Item:
    """抽一道概念选择题（规格 §4.4 ①）。

    `used` 为已出题的 qid 集合，用于在题库内做去重。

    **选项顺序在生成时打乱**：题库字面量里的 ``answer_index`` 保持原序不变，
    以便人工复核时按原序对照；但每次出题的正确答案位置随机，
    避免学生靠选项位置猜答案（题库字面量的正确项分布天然偏斜）。
    """
    used = used or set()
    pool = [q for q in BANK if q.qid not in used] or list(BANK)
    q = rng.choice(pool)

    order = list(range(4))
    rng.shuffle(order)
    shuffled = tuple(q.options[i] for i in order)
    answer_index = order.index(q.answer_index)

    letters = "ABCD"
    options_md = "\n".join(
        f"   {letters[i]}. {opt}" for i, opt in enumerate(shuffled)
    )
    stem_md = f"{q.stem}\n{options_md}"

    answer_md = (
        f"**{letters[answer_index]}**（{shuffled[answer_index]}）\n"
        f"   解析：{q.explain}"
    )

    def check() -> bool:
        # 打乱后仍须结构合法，且标注的正确项确实是原题的正确项
        return q.check() and shuffled[answer_index] == q.options[q.answer_index]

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
