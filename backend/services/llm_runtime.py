"""文本模型运行期装配：设置页改完就生效，不用重启服务。

一个进程只持有一个 Runtime，`container.llm` 指的就是它。内部 `_impl` 是可换的
ChainLLM / NullLLM，换的时候只换引用，正在跑的请求继续用旧对象跑完，
不会出现「流式吐到一半对象被换掉」。
"""
from __future__ import annotations

import asyncio
import logging
import time

import httpx

from .llm import ChainLLM, LLMReply, LLMUnavailable, NullLLM, Review, build_llm
from .llm_profile import LLMProfile, ProfileStore, from_settings, mask_key, validate

log = logging.getLogger(__name__)


def _humanize(exc: Exception) -> str:
    """把底层异常翻成设置页能用的一句话。"""
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        if code in (401, 403):
            return f"Key 被拒绝（HTTP {code}），检查是否填错或已过期"
        if code == 404:
            return "接口地址或模型名不存在（HTTP 404）"
        if code == 429:
            return "触发限流（HTTP 429），稍后再试或换模型"
        if code >= 500:
            return f"服务方异常（HTTP {code}）"
        return f"请求被拒（HTTP {code}）"
    if isinstance(exc, httpx.TimeoutException):
        return "连接超时，检查网络或加大超时时间"
    if isinstance(exc, httpx.ConnectError):
        return "连不上接口地址，检查 Base URL 与本机网络"
    name = type(exc).__name__
    return f"{name}: {exc}"[:160]


class LLMRuntime:
    """代理到当前模型实现，附带热更新与连通性自检。"""

    name = "runtime"

    def __init__(self, settings) -> None:
        self._settings = settings
        self._store = ProfileStore(settings.data_dir)
        self._env_profile = from_settings(settings)
        self._file_profile: LLMProfile | None = self._store.load()
        self._impl: ChainLLM | NullLLM = NullLLM()
        self._source = "none"
        self._error = ""
        self._build()

    # -- 装配 --------------------------------------------------------------
    def _active(self) -> tuple[LLMProfile | None, str]:
        if self._file_profile is not None:
            return self._file_profile, "settings"
        if self._env_profile.llm_api_key and self._env_profile.llm_model:
            return self._env_profile, "env"
        return None, "none"

    def _build(self) -> None:
        profile, source = self._active()
        if profile is None:
            self._impl = NullLLM()
            self._source = "none"
            log.info("未配置文本模型，问答走本地知识库模板")
            return
        self._impl = build_llm(profile)
        self._source = source if self._impl.enabled else "none"

    # -- 对外属性 ----------------------------------------------------------
    @property
    def enabled(self) -> bool:
        return self._impl.enabled

    @property
    def review_enabled(self) -> bool:
        return self._impl.review_enabled

    @property
    def review_band(self) -> tuple[float, float]:
        return self._impl.review_band

    @property
    def source(self) -> str:
        return self._source

    def describe(self) -> dict:
        profile, _ = self._active()
        info = self._impl.describe()
        info.update(
            {
                "source": self._source,
                "saved": self._file_profile is not None,
                "provider": profile.llm_provider if profile else "",
                "baseUrl": profile.llm_base_url if profile else "",
                "model": (profile.llm_model if profile else ""),
                "keyHint": mask_key(profile.llm_api_key) if profile else "",
                "backupProvider": profile.llm_backup_provider if profile else "",
                "backupBaseUrl": profile.llm_backup_base_url if profile else "",
                "backupModel": profile.llm_backup_model if profile else "",
                "hasBackupKey": bool(profile and profile.llm_backup_api_key),
                "timeout": profile.llm_timeout if profile else 0,
                "lastError": self._error,
            }
        )
        return info

    # -- 调用代理 ----------------------------------------------------------
    async def complete(self, system: str, user: str, max_tokens: int = 400) -> LLMReply:
        return await self._impl.complete(system, user, max_tokens)

    async def stream(self, system: str, user: str, max_tokens: int = 600):
        async for delta in self._impl.stream(system, user, max_tokens):
            yield delta

    async def review(self, image: bytes, category: str, confidence: float) -> Review:
        return await self._impl.review(image, category, confidence)

    # -- 设置页操作 --------------------------------------------------------
    def apply(self, patch: dict) -> dict:
        """合并提交内容 → 校验 → 试装配 → 落盘。任何一步失败都不动现有配置。"""
        base = self._file_profile or self._env_profile or LLMProfile()
        candidate = base.merged(patch)
        problem = validate(candidate)
        if problem:
            raise ValueError(problem)

        impl = build_llm(candidate)
        if not impl.enabled:
            raise ValueError("配置不完整，未能装配模型")

        self._store.save(candidate)
        self._file_profile = candidate
        self._impl = impl
        self._source = "settings"
        self._error = ""
        log.info("文本模型已更新：%s @ %s", candidate.llm_model, candidate.llm_base_url)
        return self.describe()

    def reset(self) -> dict:
        """清掉设置页的配置，回到环境变量那套。"""
        self._store.clear()
        self._file_profile = None
        self._build()
        self._error = ""
        log.info("文本模型配置已清除，当前来源：%s", self._source)
        return self.describe()

    async def probe(self, patch: dict | None = None) -> dict:
        """真发一次请求验证连通性。

        带 `patch` 时只用它试跑，不落盘、不替换当前实现——设置页可以「先测后存」。
        """
        impl = self._impl
        profile, _ = self._active()
        if patch:
            base = self._file_profile or self._env_profile or LLMProfile()
            candidate = base.merged(patch)
            problem = validate(candidate)
            if problem:
                return {"ok": False, "message": problem}
            impl = build_llm(candidate)
            profile = candidate

        if not impl.enabled:
            return {"ok": False, "message": "当前没有可用的模型配置"}

        limit = min(35.0, (profile.llm_timeout if profile else 20.0) + 6)
        started = time.perf_counter()
        try:
            # max_tokens 不能给太小：推理型模型会先把预算烧在 reasoning 上，
            # content 拿到空串，看起来像接口坏了。80 够它想完再说两个字。
            reply = await asyncio.wait_for(
                impl.complete("你是连通性测试。只输出两个字：可用", "ping", max_tokens=80),
                timeout=limit,
            )
        except LLMUnavailable as exc:
            self._error = str(exc)[:160]
            return {"ok": False, "message": _humanize_first(exc)}
        except asyncio.TimeoutError:
            self._error = "连通性测试超时"
            return {"ok": False, "message": "连通性测试超时，检查网络或加大超时时间"}
        except Exception as exc:
            self._error = _humanize(exc)
            return {"ok": False, "message": self._error}
        self._error = ""
        return {
            "ok": True,
            "message": f"连接正常，{reply.provider} 用时 {reply.latency_ms} ms",
            "latencyMs": reply.latency_ms,
            "model": reply.provider,
            "sample": reply.text[:40],
            "ms": int((time.perf_counter() - started) * 1000),
        }


def _humanize_first(exc: LLMUnavailable) -> str:
    """降级链把所有供应商的错误拼在一起，取第一条翻成人话。"""
    text = str(exc)
    first = text.split("；")[0]
    if "HTTPStatusError" in first:
        return "模型接口返回错误，检查 Key、地址与模型名"
    if "Timeout" in first:
        return "连接超时，检查网络或加大超时时间"
    if "Connect" in first:
        return "连不上接口地址，检查 Base URL"
    return f"调用失败：{first[:120]}"
