"""认知层：本地知识库检索 + 答案组织。

现在的实现是「词面检索 + 模板生成」，接口与真实 RAG 一致：
  retrieve() 换成 FAISS 向量检索，compose() 换成 LLM 调用，上层无需改动。
知识库内容取自附件 2/3 引用的防治规程与田间观测记录，不编造剂量。
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True)
class Doc:
    title: str
    ref: str
    text: str


KB: tuple[Doc, ...] = (
    Doc(
        "《水稻稻瘟病防治技术规程》",
        "KB-001 / 2024版",
        "稻瘟病叶瘟典型症状为梭形病斑，中部灰白、边缘褐色，外围有淡黄色晕圈。"
        "发病条件为高温高湿、氮肥偏多、田间郁闭。防治以选用抗病品种、合理密植、"
        "控氮增钾为基础，发病初期可选用登记药剂，具体品种与用量按当地植保部门推荐执行。",
    ),
    Doc(
        "《水稻白叶枯病防治技术》",
        "KB-006 / 2023版",
        "白叶枯病多从叶尖、叶缘开始，呈黄白色条斑并向下扩展，湿度大时可见蜜黄色菌脓。"
        "病原随水流、风雨传播，台风暴雨后易流行。防治重点是种子处理、避免串灌漫灌、"
        "及时排水晒田，发病田块按当地植保部门指导施药。",
    ),
    Doc(
        "《水稻纹枯病防治要点》",
        "KB-009 / 2024版",
        "纹枯病主要为害叶鞘，形成云纹状病斑，严重时向上蔓延至叶片。"
        "菌核在土壤中越冬，高温高湿、偏施氮肥、种植过密时加重。"
        "防治以打捞菌核、晒田控蘖、增施钾肥为主，药剂防治按当地推荐方案执行。",
    ),
    Doc(
        "区域植保站田间观测记录",
        "KB-014 / 粤西",
        "近两年监测显示，早稻分蘖末期至孕穗期为稻瘟病高发窗口，"
        "连续阴雨 3 天以上、日均温 25-28℃ 时需加密巡田。"
        "田间调查以五点取样、每点 5 丛为宜，记录病叶率与病情指数。",
    ),
    Doc(
        "水稻生育期与施肥建议",
        "KB-021",
        "分蘖期适当控氮防徒长，孕穗期保证钾肥供应，抽穗后避免偏施氮肥造成贪青晚熟。"
        "长期淹水会加重纹枯病与白叶枯病，应结合生育期安排晒田。",
    ),
    Doc(
        "图像采集规范（系统内）",
        "KB-030",
        "拍摄叶片应顺光、背景单一、病斑清晰完整，避免逆光、抖动与过度压缩。"
        "单张照片建议只包含一到两片叶子，并尽量贴近病害部位。",
    ),
)

# 中文按二元组切分，避免依赖分词库
_STOP = set("的了是在和与或及吗呢吧怎么如何什么为要对把从到")


def _tokens(text: str) -> set[str]:
    clean = re.sub(r"[^\w\u4e00-\u9fff]", "", text or "")
    return {clean[i : i + 2] for i in range(len(clean) - 1)} - _STOP


@runtime_checkable
class KnowledgeService(Protocol):
    def retrieve(self, query: str, k: int = 3) -> list[Doc]: ...

    def compose(self, query: str, docs: list[Doc], diagnosis: dict | None = None) -> str: ...


class LexicalKnowledge:
    """词面检索 + 模板生成。真实 FAISS + LLM 接上后替换本类即可。"""

    name = "lexical"

    def __init__(self, corpus: tuple[Doc, ...] = KB) -> None:
        self._corpus = corpus
        self._index = {doc.ref: _tokens(doc.title + doc.text) for doc in corpus}

    def retrieve(self, query: str, k: int = 3) -> list[Doc]:
        q = _tokens(query)
        if not q:
            return list(self._corpus[:k])
        scored = [(len(q & self._index[d.ref]) / len(q), d) for d in self._corpus]
        scored.sort(key=lambda pair: pair[0], reverse=True)
        hits = [doc for score, doc in scored if score > 0]
        return (hits or list(self._corpus))[:k]

    def compose(self, query: str, docs: list[Doc], diagnosis: dict | None = None) -> str:
        parts: list[str] = []
        if diagnosis and diagnosis.get("category"):
            parts.append(
                f"结合诊断结果「{diagnosis['category']}」（置信度 {diagnosis.get('confidence', 0):.2f}）："
            )
        lead = f"关于「{query.strip()[:40]}」，"
        if docs:
            titles = "、".join(d.title for d in docs[:2])
            parts.append(f"{lead}依据本地知识库（{titles}）整理如下：")
            # 摘取与问题最相关的两句，避免整段堆砌
            sentences = re.split(r"(?<=[。；])", docs[0].text)
            q = _tokens(query)
            ranked = sorted(sentences, key=lambda s: len(q & _tokens(s)), reverse=True)
            picked = [s.strip() for s in ranked[:2] if s.strip()]
            parts.extend(picked)
        else:
            parts.append(f"{lead}本地知识库暂无直接对应的条目。")

        parts.append(
            "田间判断还需结合品种、生育期、近期天气与施肥情况。"
            "药剂品种与用量以当地植保部门当季推荐为准，本系统不给出具体用量。"
        )
        return "".join(parts)


def build_knowledge() -> KnowledgeService:
    return LexicalKnowledge()
