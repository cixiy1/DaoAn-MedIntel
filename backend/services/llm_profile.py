"""设置页提交的文本模型配置：落盘、脱敏、校验。

配置只有一个来源优先级：`data/llm.json`（设置页写入）优先，没写就回落环境变量。
文件权限固定 0600，目录由 systemd 的服务用户持有，同机其他用户读不到。

不在这里判断模型是否可用——那是 LLMRuntime 的事。这个模块只管「存」与「读」。
"""
from __future__ import annotations

import json
import logging
import os
import re
import tempfile
from dataclasses import asdict, dataclass, fields
from urllib.parse import urlparse

log = logging.getLogger(__name__)

FILENAME = "llm.json"

# 设置页预设。值只用于填空，用户改完照原样提交，不做二次解析。
PRESETS = {
    "qwen": {
        "label": "通义千问",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "model": "qwen-plus",
    },
    "deepseek": {
        "label": "DeepSeek",
        "base_url": "https://api.deepseek.com/v1",
        "model": "deepseek-flash",
    },
    "moonshot": {
        "label": "Kimi",
        "base_url": "https://api.moonshot.cn/v1",
        "model": "moonshot-v1-8k",
    },
    "custom": {
        "label": "自定义（OpenAI 兼容）",
        "base_url": "",
        "model": "",
    },
}


@dataclass
class LLMProfile:
    """字段名与 Settings 保持一致，装配时直接喂给 build_llm()。

    备份模型与视觉复核留空即不启用，不在这里做「填一半就报错」的校验：
    主模型能跑就够了，备链路是加分项。
    """

    llm_provider: str = "qwen"
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""
    llm_backup_provider: str = ""
    llm_backup_base_url: str = ""
    llm_backup_api_key: str = ""
    llm_backup_model: str = ""
    llm_timeout: float = 30.0
    vlm_base_url: str = ""
    vlm_api_key: str = ""
    vlm_model: str = ""
    review_low: float = 0.40
    review_high: float = 0.60

    def masked(self) -> dict:
        """给接口用的视图：key 只露尾四位，其余照实回。"""
        return {
            "provider": self.llm_provider,
            "baseUrl": self.llm_base_url,
            "model": self.llm_model,
            "keyHint": mask_key(self.llm_api_key),
            "hasKey": bool(self.llm_api_key),
            "backupProvider": self.llm_backup_provider,
            "backupBaseUrl": self.llm_backup_base_url,
            "backupModel": self.llm_backup_model,
            "backupKeyHint": mask_key(self.llm_backup_api_key),
            "hasBackupKey": bool(self.llm_backup_api_key),
            "timeout": self.llm_timeout,
            "vlmModel": self.vlm_model,
            "hasVlmKey": bool(self.vlm_api_key),
        }

    def merged(self, patch: dict) -> "LLMProfile":
        """用设置页提交的字段覆盖自己；key 传空串表示「不改」而不是「清空」。"""
        data = asdict(self)
        alias = {
            "provider": "llm_provider",
            "baseUrl": "llm_base_url",
            "apiKey": "llm_api_key",
            "model": "llm_model",
            "backupProvider": "llm_backup_provider",
            "backupBaseUrl": "llm_backup_base_url",
            "backupApiKey": "llm_backup_api_key",
            "backupModel": "llm_backup_model",
            "timeout": "llm_timeout",
            "vlmBaseUrl": "vlm_base_url",
            "vlmApiKey": "vlm_api_key",
            "vlmModel": "vlm_model",
        }
        keep_if_empty = {"llm_api_key", "llm_backup_api_key", "vlm_api_key"}
        for key, name in alias.items():
            if key not in patch or name not in data:
                continue
            raw = patch[key]
            if isinstance(raw, str):
                raw = raw.strip()
            if name in keep_if_empty and not raw:
                continue
            data[name] = raw
        if "timeout" in patch:
            try:
                data["llm_timeout"] = max(3.0, min(120.0, float(patch["timeout"])))
            except (TypeError, ValueError):
                pass
        return LLMProfile(**data)


def mask_key(key: str) -> str:
    """只露尾四位。短 key 直接全遮，免得尾四位就等于全文。"""
    if not key:
        return ""
    if len(key) <= 8:
        return "****"
    return f"****{key[-4:]}"


def from_settings(settings) -> LLMProfile:
    """环境变量那套配置包成同一种结构，供 Runtime 统一处理。"""
    names = [f.name for f in fields(LLMProfile)]
    data = {n: getattr(settings, n) for n in names if hasattr(settings, n)}
    return LLMProfile(**data)


def validate(profile: LLMProfile) -> str:
    """返回空串表示通过，否则是给用户看的中文原因。"""
    if not profile.llm_model:
        return "模型名不能为空"
    if not profile.llm_api_key:
        return "API Key 不能为空"
    url = profile.llm_base_url or ""
    if not url:
        return "接口地址不能为空"
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return "接口地址要以 http:// 或 https:// 开头"
    if not re.fullmatch(r"[A-Za-z0-9._\-/]{1,120}", profile.llm_model):
        return "模型名只能包含字母、数字、点、横线与斜杠"
    return ""


class ProfileStore:
    """data/llm.json 的读写。写入用临时文件 + rename，避免断电留下半截 JSON。"""

    def __init__(self, data_dir: str) -> None:
        self.path = os.path.join(data_dir, FILENAME)

    def exists(self) -> bool:
        return os.path.isfile(self.path)

    def load(self) -> LLMProfile | None:
        if not self.exists():
            return None
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
        except (OSError, json.JSONDecodeError) as exc:
            log.warning("读取 %s 失败，忽略：%s", self.path, exc)
            return None
        if not isinstance(raw, dict):
            return None
        known = {f.name for f in fields(LLMProfile)}
        return LLMProfile(**{k: v for k, v in raw.items() if k in known})

    def save(self, profile: LLMProfile) -> None:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(self.path), prefix=".llm-", suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(asdict(profile), fh, ensure_ascii=False, indent=2)
            os.chmod(tmp, 0o600)
            os.replace(tmp, self.path)
        except Exception:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    def clear(self) -> bool:
        try:
            os.unlink(self.path)
            return True
        except FileNotFoundError:
            return False
