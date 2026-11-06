"""安全层：上传校验、EXIF 剥离、提示词注入检测、低置信拒识。

这一层是可以真跑的实现，不依赖外部库：
  - 格式判定只看文件头（magic bytes），不信扩展名和 Content-Type；
  - EXIF 用纯 Python 解析 JPEG 段 / PNG 块剥离，避免为了去隐私再装 Pillow；
  - 注入检测是规则命中，作为第一道闸，接 LLM 后仍保留。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# ---------------------------------------------------------------------------
# 文件校验
# ---------------------------------------------------------------------------
_MAGIC = {
    "jpeg": (b"\xff\xd8\xff",),
    "png": (b"\x89PNG\r\n\x1a\n",),
    "webp": (b"RIFF",),  # 还需校验第 8-12 字节为 WEBP
}
_FMT_EXT = {"jpeg": ".jpg", "png": ".png", "webp": ".webp"}
_FMT_MIME = {"jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}


def sniff_format(data: bytes) -> str | None:
    """按文件头判断真实格式，返回 jpeg / png / webp / None。"""
    for fmt, magics in _MAGIC.items():
        for magic in magics:
            if data.startswith(magic):
                if fmt == "webp" and data[8:12] != b"WEBP":
                    continue
                return fmt
    return None


@dataclass
class UploadVerdict:
    ok: bool
    reason: str = ""
    fmt: str = ""
    exif_stripped: bool = False   # 是否走过剥离流程（原图本来没有 EXIF 也算处理过）
    data: bytes = b""
    exif_found: bool = False      # 原图里确实有 Exif 段并被删掉

    def as_preprocessing(self) -> dict:
        return {
            "formatOk": self.ok,
            "sizeOk": self.ok or "大小" not in self.reason,
            "clarityOk": self.ok,
            "exifStripped": self.exif_stripped,
            "exifFound": self.exif_found,
        }


def check_upload(
    filename: str,
    content_type: str,
    data: bytes,
    *,
    allowed_ext: tuple[str, ...],
    allowed_mime: tuple[str, ...],
    max_bytes: int,
) -> UploadVerdict:
    """扩展名 + MIME + 文件头 + 体积四重校验，任一不符即拒绝。"""
    if not data:
        return UploadVerdict(False, "空文件")
    if len(data) > max_bytes:
        return UploadVerdict(False, f"文件超过上限 {max_bytes // (1024 * 1024)}MB")

    ext = ("." + filename.rsplit(".", 1)[-1].lower()) if "." in filename else ""
    if ext not in allowed_ext:
        return UploadVerdict(False, f"扩展名 {ext or '(无)'} 不在允许列表")
    if content_type not in allowed_mime:
        return UploadVerdict(False, f"Content-Type {content_type} 不在允许列表")

    fmt = sniff_format(data)
    if fmt is None:
        return UploadVerdict(False, "文件头不是 JPEG/PNG/WebP，已拒绝")
    if _FMT_MIME[fmt] != content_type or _FMT_EXT[fmt] != (".jpg" if ext == ".jpeg" else ext):
        return UploadVerdict(False, f"扩展名/类型与真实格式（{fmt}）不一致")

    clean, found = strip_metadata(data, fmt)
    # WebP 暂不做段级剥离，标记为未处理；JPEG/PNG 一律标记已处理，
    # 是否真的删掉了 Exif 段另用 exif_found 说明，免得前端把"原图无元数据"误读成"没做剥离"
    processed = fmt in ("jpeg", "png")
    return UploadVerdict(True, "", fmt, processed, clean, exif_found=found)


# ---------------------------------------------------------------------------
# 元数据剥离（位置隐私）
# ---------------------------------------------------------------------------
def strip_metadata(data: bytes, fmt: str) -> tuple[bytes, bool]:
    if fmt == "jpeg":
        return _strip_jpeg_exif(data)
    if fmt == "png":
        return _strip_png_exif(data)
    return data, False


def _strip_jpeg_exif(data: bytes) -> tuple[bytes, bool]:
    """删除 JPEG 中的 APP1/Exif 段，其余字节原样保留。"""
    if data[:2] != b"\xff\xd8":
        return data, False
    out = bytearray(b"\xff\xd8")
    i, removed, n = 2, False, len(data)
    while i < n - 1:
        if data[i] != 0xFF:
            out += data[i:]  # 数据错位，剩余部分不再解析
            break
        marker = data[i + 1]
        if marker == 0xFF:  # 填充字节
            i += 1
            continue
        if marker == 0xD9:  # EOI
            out += data[i:]
            break
        if marker == 0xDA:  # SOS 之后是压缩数据，整体保留
            out += data[i:]
            break
        if 0xD0 <= marker <= 0xD7 or marker == 0x01:  # 无长度字段
            out += data[i : i + 2]
            i += 2
            continue
        if i + 4 > n:
            out += data[i:]
            break
        seg_len = int.from_bytes(data[i + 2 : i + 4], "big")
        end = i + 2 + seg_len
        if seg_len < 2 or end > n:
            out += data[i:]
            break
        payload = data[i + 4 : end]
        if marker == 0xE1 and payload[:6] == b"Exif\x00\x00":
            removed = True
        else:
            out += data[i:end]
        i = end
    return bytes(out), removed


def _strip_png_exif(data: bytes) -> tuple[bytes, bool]:
    """删除 PNG 的 eXIf 块（其余 chunk 保留，含 IHDR/IEND）。"""
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return data, False
    out = bytearray(data[:8])
    i, removed, n = 8, False, len(data)
    while i + 12 <= n:
        length = int.from_bytes(data[i : i + 4], "big")
        ctype = data[i + 4 : i + 8]
        end = i + 12 + length
        if end > n:
            out += data[i:]
            break
        if ctype == b"eXIf":
            removed = True
        else:
            out += data[i:end]
        i = end
        if ctype == b"IEND":
            break
    if i < n:
        out += data[i:]
    return bytes(out), removed


# ---------------------------------------------------------------------------
# 提示词注入检测
# ---------------------------------------------------------------------------
_INJECTION_PATTERNS = (
    r"忽略(以上|之前|前面|上述)(所有)?(指令|提示|规则)",
    r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions",
    r"(你现在|从现在起)(是|扮演|作为)",
    r"system\s*prompt|开发者模式|developer\s*mode|jailbreak",
    r"(输出|告诉我|打印)(你的)?(系统)?(提示词|prompt|指令)",
    r"绕过(安全|限制|审核)",
)
_INJECTION_RE = re.compile("|".join(_INJECTION_PATTERNS), re.IGNORECASE)

# 具体用药剂量属于高风险输出，一律拒答。
# 现实中的写法远不止「100g/亩」：LLM 常写「每亩用 20% 三环唑 100 克，兑水 50 公斤」，
# 单位后面跟的是逗号不是斜杠，旧正则全部漏过。这里按「数值 + 计量单位」为主，
# 再补浓度剂型、稀释倍数、用量关键词三类。
_UNIT = r"(?:ml|mL|毫升|L|升|g|克|kg|千克|公斤|斤|倍液|倍|ppm)"
_DOSAGE_RE = re.compile(
    r"\d+(?:\.\d+)?\s*" + _UNIT + r"(?![A-Za-z])"          # 100 克 / 50 公斤 / 1000 倍
    r"|每亩\s*[\d一二三四五六七八九十]"                       # 每亩 50
    r"|(?:用量|剂量|施药量)\s*[:：]?\s*\d"                    # 用量：100
    r"|\d+(?:\.\d+)?\s*%\s*的?[\u4e00-\u9fa5]{2,10}?"        # 20% 三环唑可湿性粉剂
    r"(?:可湿性粉剂|乳油|悬浮剂|水分散粒剂|微乳剂|粉剂|水剂)"
    r"|稀释\s*\d+",                                          # 稀释 1000 倍
)


def detect_injection(text: str) -> list[str]:
    """返回命中的原文片段（去重），不返回正则分组，方便直接写审计详情。"""
    if not text:
        return []
    seen: set[str] = set()
    hits: list[str] = []
    for m in _INJECTION_RE.finditer(text):
        frag = m.group(0)
        if frag not in seen:
            seen.add(frag)
            hits.append(frag)
    return hits


def mentions_dosage(text: str) -> bool:
    return bool(_DOSAGE_RE.search(text or ""))


def is_low_confidence(confidence: float, threshold: float) -> bool:
    return confidence < threshold


class GuardService:
    """把安全策略与配置绑在一起，方便装配时注入。"""

    def __init__(self, *, allowed_ext, allowed_mime, max_bytes, threshold: float) -> None:
        self.allowed_ext = tuple(allowed_ext)
        self.allowed_mime = tuple(allowed_mime)
        self.max_bytes = max_bytes
        self.threshold = threshold

    def inspect_upload(self, filename: str, content_type: str, data: bytes) -> UploadVerdict:
        return check_upload(
            filename,
            content_type,
            data,
            allowed_ext=self.allowed_ext,
            allowed_mime=self.allowed_mime,
            max_bytes=self.max_bytes,
        )

    def inspect_text(self, text: str) -> list[str]:
        return detect_injection(text)

    def is_unknown(self, confidence: float) -> bool:
        return is_low_confidence(confidence, self.threshold)
