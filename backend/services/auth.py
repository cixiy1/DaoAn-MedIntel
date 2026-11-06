"""应用安全层：JWT 签发/校验 + 令牌限流。

不引第三方库（PyJWT / passlib 都不装）：树莓派上少一个依赖就少一处踩坑，
而 HS256 本身只有十几行——base64url 编码头部与载荷，HMAC-SHA256 签名。

安全边界（写清楚，免得高估）：
  - 只做签名与过期校验，不做密钥轮转，不存黑名单（登出靠删客户端 token）；
  - 口令校验用 PBKDF2-HMAC-SHA256，迭代次数低于生产建议值，因为树莓派
    单核跑 60 万次要 0.4 秒，登录体验过差；这里用 12 万次并注明；
  - 限流是单进程内存窗口，多进程部署要换 Redis。
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import threading
import time
from dataclasses import dataclass, field
from typing import Optional

PBKDF2_ROUNDS = 120_000


# ---------------------------------------------------------------------------
# base64url
# ---------------------------------------------------------------------------
def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64d(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + pad)


# ---------------------------------------------------------------------------
# 口令
# ---------------------------------------------------------------------------
def hash_password(password: str, salt: Optional[str] = None) -> str:
    """返回 `pbkdf2_sha256$轮数$盐$摘要`，单字段可入库。"""
    salt = salt or _b64e(os.urandom(12))
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("ascii"), PBKDF2_ROUNDS)
    return f"pbkdf2_sha256${PBKDF2_ROUNDS}${salt}${_b64e(digest)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, rounds, salt, expected = stored.split("$")
    except ValueError:
        return False
    if algo != "pbkdf2_sha256":
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("ascii"), int(rounds))
    return hmac.compare_digest(_b64e(digest), expected)


# ---------------------------------------------------------------------------
# JWT（HS256）
# ---------------------------------------------------------------------------
class TokenError(Exception):
    """签名不对、格式不对、过期。消息直接给前端看，所以措辞要具体。"""


def sign_token(claims: dict, secret: str, ttl_seconds: int = 8 * 3600) -> str:
    now = int(time.time())
    body = {**claims, "iat": now, "exp": now + ttl_seconds}
    header = {"alg": "HS256", "typ": "JWT"}
    head = _b64e(json.dumps(header, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    payload = _b64e(json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    signing_input = f"{head}.{payload}".encode("ascii")
    sig = _b64e(hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest())
    return f"{head}.{payload}.{sig}"


def verify_token(token: str, secret: str, leeway: int = 30) -> dict:
    parts = token.split(".")
    if len(parts) != 3:
        raise TokenError("token 格式不正确")
    head, payload, sig = parts
    expected = _b64e(
        hmac.new(secret.encode("utf-8"), f"{head}.{payload}".encode("ascii"), hashlib.sha256).digest()
    )
    if not hmac.compare_digest(sig, expected):
        raise TokenError("token 签名校验失败")
    try:
        claims = json.loads(_b64d(payload))
    except (ValueError, json.JSONDecodeError) as exc:
        raise TokenError("token 载荷无法解析") from exc
    if not isinstance(claims, dict):
        raise TokenError("token 载荷格式不正确")
    exp = claims.get("exp")
    if not isinstance(exp, (int, float)):
        raise TokenError("token 缺少过期时间")
    if time.time() > exp + leeway:
        raise TokenError("token 已过期，请重新登录")
    return claims


def token_from_header(value: str) -> str:
    """兼容 `Bearer xxx` 与裸 token 两种写法。"""
    value = (value or "").strip()
    if value.lower().startswith("bearer "):
        return value[7:].strip()
    return value


# ---------------------------------------------------------------------------
# 限流：滑动窗口
# ---------------------------------------------------------------------------
@dataclass
class RateDecision:
    allowed: bool
    remaining: int
    retry_after: int = 0


class RateLimiter:
    """按 key 计数的滑动窗口。

    key 由调用方拼（通常 "ip:路径"）。窗口内超过 limit 就拒绝，
    返回 retry_after 让前端知道等多久，不搞静默丢弃。
    """

    def __init__(self, limit: int = 60, window_seconds: int = 60) -> None:
        self.limit = max(1, limit)
        self.window = max(1, window_seconds)
        self._hits: dict[str, list[float]] = {}
        self._lock = threading.Lock()
        self._last_gc = time.time()

    def check(self, key: str, cost: int = 1) -> RateDecision:
        now = time.time()
        with self._lock:
            self._gc(now)
            bucket = self._hits.setdefault(key, [])
            cutoff = now - self.window
            while bucket and bucket[0] < cutoff:
                bucket.pop(0)
            if len(bucket) + cost > self.limit:
                wait = int(bucket[0] + self.window - now) + 1 if bucket else self.window
                return RateDecision(False, 0, wait)
            bucket.extend([now] * cost)
            return RateDecision(True, self.limit - len(bucket))

    def reset(self, key: str | None = None) -> None:
        with self._lock:
            if key is None:
                self._hits.clear()
            else:
                self._hits.pop(key, None)

    def _gc(self, now: float) -> None:
        """别让长尾 key 把内存吃满：每 60 秒清一次过窗的桶。"""
        if now - self._last_gc < 60:
            return
        cutoff = now - self.window
        for key in [k for k, v in self._hits.items() if not v or v[-1] < cutoff]:
            self._hits.pop(key, None)
        self._last_gc = now


# ---------------------------------------------------------------------------
# 策略
# ---------------------------------------------------------------------------
@dataclass
class AuthPolicy:
    """鉴权开关集中在配置里。演示态关闭、比赛/上线态打开，代码不用改。"""

    required: bool = False
    secret: str = "daoan-dev-secret-change-me"
    ttl_seconds: int = 8 * 3600
    public_paths: tuple[str, ...] = field(
        default_factory=lambda: ("/api/health", "/api/auth/login", "/api/auth/config")
    )

    @property
    def using_default_secret(self) -> bool:
        return self.secret == "daoan-dev-secret-change-me"

    def is_public(self, path: str) -> bool:
        return any(path == p or path.startswith(p + "/") for p in self.public_paths)


def client_ip(request) -> str:
    """取真实来源 IP。只信任反代的 X-Forwarded-For，直连时用它没意义。"""
    fwd = request.headers.get("x-forwarded-for", "")
    if fwd:
        return fwd.split(",")[0].strip()
    return getattr(getattr(request, "client", None), "host", "") or "unknown"


def user_agent(request) -> str:
    return (request.headers.get("user-agent", "") or "")[:160]
