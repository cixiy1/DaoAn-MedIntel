"""病害类别表。

模型输出的是英文类名（Roboflow / COCO 那套写法，带空格、大小写不统一），
这里把它们收敛成现场能用的中文说法，并给出「这是什么性质的病、先做什么」。

只做名称与文案映射，不做任何判断——判据在 segmenter 与 pipeline 里。
"""
from __future__ import annotations

import re

# 归一化类名 → (中文名, 类别性质, 建议动作)
# 键是去掉空格、下划线、连字符并转小写后的形式，避免 "Rice Blast" / "rice_blast" 两种写法对不上
DISEASES: dict[str, tuple[str, str, str]] = {
    "blast": (
        "稻瘟病",
        "真菌性",
        "先看病斑形状：梭形、中央灰白、边缘褐色多为叶瘟。控制氮肥、保持田间通风，"
        "发病中心及时处理，药剂选择咨询当地植保站当季方案。",
    ),
    "riceblast": (
        "稻瘟病",
        "真菌性",
        "先看病斑形状：梭形、中央灰白、边缘褐色多为叶瘟。控制氮肥、保持田间通风，"
        "发病中心及时处理，药剂选择咨询当地植保站当季方案。",
    ),
    "leafblight": (
        "白叶枯病",
        "细菌性",
        "多从叶尖、叶缘开始，呈黄白色条斑并向下扩展。雨水与灌溉水易传播，"
        "发现后避免带水串灌，病叶不要留在田间。",
    ),
    "bacterialleafblight": (
        "白叶枯病",
        "细菌性",
        "多从叶尖、叶缘开始，呈黄白色条斑并向下扩展。雨水与灌溉水易传播，"
        "发现后避免带水串灌，病叶不要留在田间。",
    ),
    "graindiscoloration": (
        "谷粒变色",
        "穗部",
        "多为穗期感染或虫害伤口继发，影响结实与品质。重点看抽穗扬花期天气，"
        "以及田间飞虱、蝽类发生情况。",
    ),
    "pesticideresidue": (
        "药害/残留",
        "非侵染性",
        "斑块分布与喷雾走向一致、边界较整齐，多为施药不当。先确认最近用药种类与浓度，"
        "可清水喷淋缓解，暂不要再叠加药剂。",
    ),
    "organictoxicity": (
        "生理性毒害",
        "非侵染性",
        "常与土壤还原性强、硫化氢等有毒物质积累有关，根系发黑、叶片发黄。"
        "先排水晒田、改善通气，再考虑补肥。",
    ),
    "brownspot": ("胡麻斑病", "真菌性", "小型褐色斑点，多与缺钾、土壤瘠薄有关，优先查养分状况。"),
    "sheathblight": ("纹枯病", "真菌性", "主要危害叶鞘，需查看茎基部；叶片正面看不清时不要据此下结论。"),
    "tungro": (
        "东格鲁病",
        "病毒性",
        "由褐飞虱传播的病毒病，病株明显矮缩、叶色转橙黄、分蘖减少。"
        "关键在治虫防病：控制褐飞虱种群，发现病株及时拔除并带出田外。",
    ),
}

# 训练出来的权重直接输出中文类名，这里按中文名再建一张索引，
# 免得模型吐「稻瘟病」时查不到性质与建议。
_BY_ZH: dict[str, tuple[str, str, str]] = {v[0]: v for v in DISEASES.values()}

# 严重度分级：病斑掩膜占画面（近似叶片）比例
SEVERITY_BANDS: tuple[tuple[float, str], ...] = (
    (0.03, "轻"),
    (0.10, "中"),
    (1.01, "重"),
)

# 非病害画面（COCO 占位权重会给出这些类，避免把 "person" 当成病）
NON_DISEASE = {"person", "car", "bird", "cat", "dog", "bottle", "cup", "book", "cell phone", "potted plant"}


def _key(name: str) -> str:
    return re.sub(r"[^a-z]", "", (name or "").lower())


# 类名 → (中文名, 性质, 建议)。查不到的类原样返回英文名，不硬编一个中文名出来
def describe(name: str) -> tuple[str, str, str]:
    hit = _BY_ZH.get((name or "").strip())
    if hit:
        return hit
    return DISEASES.get(_key(name), (name or "未知", "", ""))


# 掩膜占比 → 轻/中/重
def severity(area_ratio: float) -> str:
    for limit, label in SEVERITY_BANDS:
        if area_ratio < limit:
            return label
    return "重"


# 判断这个类名是不是「根本不是病」
def is_noise(name: str) -> bool:
    return (name or "").strip().lower() in NON_DISEASE


# 给客户端做图例用：类别表（中文名 + 固定配色下标）
def catalog() -> list[dict]:
    seen: dict[str, dict] = {}
    for cn, kind, _ in DISEASES.values():
        if cn in seen:
            continue
        seen[cn] = {"name": cn, "kind": kind}
    return list(seen.values())
