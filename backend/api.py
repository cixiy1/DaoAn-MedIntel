"""接口层：把容器里的模块编排成 HTTP 接口。

契约与 `src/api/*.js` 一一对应，返回结构不变；换实现只换容器里的模块。

图像有两条入口，走的是**同一条**诊断链路：
    POST /api/diagnosis        上传照片
    POST /api/camera/diagnose  MIPI CSI-2 摄像头现场拍照后直接诊断
所以拍照进来的图同样过四重校验、EXIF 剥离、拒识阈值、审计落库，没有绕道。
"""
from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, Request, Response, UploadFile
from starlette.concurrency import run_in_threadpool

from .container import Container
from .services.auth import (
    AuthPolicy,
    RateLimiter,
    TokenError,
    client_ip,
    sign_token,
    token_from_header,
    user_agent,
    verify_token,
)
from .services.camera import CameraUnavailable
from .services.guard import mentions_dosage
from .services.llm import SYSTEM_PROMPT, LLMUnavailable

log = logging.getLogger(__name__)


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def _rid() -> str:
    return "req_" + uuid.uuid4().hex[:12]


async def _generate(c: Container, question: str, docs, diagnosis: dict | None = None) -> tuple[str, dict]:
    """优先云端生成，不可用或输出违规时回落知识库模板。

    返回 (文本, 元信息)。元信息进接口响应，前端据此显示「离线模式 / 未配置」，
    不做静默降级——评委和用户都该知道这句话是谁说的。
    """
    fallback = c.knowledge.compose(question, docs, diagnosis)
    if not getattr(c.llm, "enabled", False):
        return fallback, {"provider": "template", "degraded": True, "note": "未配置云端模型，使用本地知识库模板"}

    material = "\n\n".join(f"[{d.ref}] {d.title}\n{d.text}" for d in docs) or "（本次没有检索到匹配资料）"
    try:
        reply = await c.llm.complete(SYSTEM_PROMPT.format(material=material), question)
    except LLMUnavailable as exc:
        return fallback, {"provider": "template", "degraded": True, "note": f"云端不可用：{str(exc)[:80]}"}

    if mentions_dosage(reply.text):
        # 模型自行编出用量是这条链路最危险的情况，整段弃用，退回模板
        return fallback, {"provider": reply.provider, "degraded": True, "note": "输出含具体用量，已改用模板回答"}

    return reply.text, {
        "provider": reply.provider,
        "latencyMs": reply.latency_ms,
        "degraded": reply.degraded,
        "note": reply.note,
    }


def create_router(container: Container) -> APIRouter:
    c = container
    settings = c.settings
    policy = AuthPolicy(
        required=settings.auth_required,
        secret=settings.auth_secret,
        ttl_seconds=settings.auth_ttl,
    )
    limiter = RateLimiter(settings.rate_limit_per_min)
    login_limiter = RateLimiter(settings.login_rate_limit_per_min)

    if policy.required and policy.using_default_secret:
        log.warning(
            "AUTH_REQUIRED=1 但 AUTH_SECRET 仍是默认值，任何人都能伪造 token；上线前必须改"
        )

    # -- 鉴权与限流（挂在 router 上，所有 /api/* 都要过）-------------------
    async def guard(request: Request) -> None:
        path = request.url.path
        ip = client_ip(request)

        if path.startswith("/api/auth/login"):
            decision = login_limiter.check(f"login:{ip}")
            if not decision.allowed:
                c.store.add_audit(
                    "限流", "anonymous", "拦截", f"登录尝试过于频繁 · {path}",
                    ip=ip, ua=user_agent(request),
                )
                raise HTTPException(
                    status_code=429,
                    detail=f"登录尝试过于频繁，请 {decision.retry_after} 秒后再试",
                    headers={"Retry-After": str(decision.retry_after)},
                )
            return

        decision = limiter.check(ip)
        if not decision.allowed:
            c.store.add_audit(
                "限流", _actor(request), "拦截", f"超出 {limiter.limit}/分钟 · {path}",
                ip=ip, ua=user_agent(request),
            )
            raise HTTPException(
                status_code=429,
                detail=f"请求过于频繁，请 {decision.retry_after} 秒后再试",
                headers={"Retry-After": str(decision.retry_after)},
            )

        # token 可选解析：带了就认，没带就匿名；required 时缺 token 直接 401
        token = token_from_header(request.headers.get("authorization", ""))
        if token:
            try:
                claims = verify_token(token, policy.secret)
            except TokenError as exc:
                c.store.add_audit("鉴权", "anonymous", "拦截", str(exc), ip=ip, ua=user_agent(request))
                raise HTTPException(
                    status_code=401,
                    detail=str(exc),
                    headers={"WWW-Authenticate": "Bearer"},
                ) from exc
            request.state.user = str(claims.get("sub", ""))
            request.state.role = str(claims.get("role", "farmer"))
            request.state.claims = claims
        elif policy.required and not policy.is_public(path):
            c.store.add_audit("鉴权", "anonymous", "拦截", f"未携带 token · {path}", ip=ip, ua=user_agent(request))
            raise HTTPException(
                status_code=401,
                detail="未登录或登录已失效，请重新登录",
                headers={"WWW-Authenticate": "Bearer"},
            )

    router = APIRouter(prefix="/api", dependencies=[Depends(guard)])

    def audit(request: Request, type_: str, result: str, detail: str = "") -> None:
        c.store.add_audit(
            type_, _actor(request), result, detail,
            ip=client_ip(request), ua=user_agent(request),
        )

    # -- 共用诊断链路 ------------------------------------------------------
    async def diagnose(
        request: Request,
        *,
        filename: str,
        content_type: str,
        data: bytes,
        ctx: dict | None = None,
        source: str = "upload",
        capture: dict | None = None,
    ) -> dict:
        verdict = c.guard.inspect_upload(filename, content_type, data)
        if not verdict.ok:
            audit(request, "上传拦截", "拦截", verdict.reason)
            raise HTTPException(status_code=400, detail=verdict.reason)

        # 第二道闸：画面本身能不能用。拍糊、过曝、压根不是叶子，不该进模型
        quality = c.quality.check(verdict.data)
        if not quality.ok:
            audit(request, "质量拦截", "拦截", f"{quality.reason} · {source}")
            raise HTTPException(status_code=400, detail=quality.reason)

        vision = await c.vision.predict(verdict.data)
        unknown = c.guard.is_unknown(vision.confidence) or vision.category == "未知/需复核"
        category = "未知/需复核" if unknown else vision.category

        # 灰区：本地拿不准但仍有倾向，交云端 VLM 复核一次（只在这一段触发，控成本）
        review: dict | None = None
        low, high = c.llm.review_band
        if not unknown and c.llm.review_enabled and low <= vision.confidence < high:
            r = await c.llm.review(verdict.data, vision.category, vision.confidence)
            review = {
                "provider": r.provider,
                "agreed": r.agreed,
                "category": r.category,
                "reason": r.reason,
                "degraded": r.degraded,
            }
            if r.agreed is False and r.category and r.category != category:
                c.store.add_audit(
                    "云端复核", _actor(request), "改判", f"{category} → {r.category} {vision.confidence:.2f}",
                    ip=client_ip(request), ua=user_agent(request),
                )
                category = r.category
            elif r.agreed:
                audit(request, "云端复核", "通过", f"同意 {category} {vision.confidence:.2f}")

        if unknown:
            docs = c.knowledge.retrieve("图像采集 拍摄规范")
            if source == "camera":
                advice = "请靠近叶片、擦净镜头、避免逆光并保持稳定后重拍，或提交农技人员人工复核。"
            else:
                advice = "请顺光重拍、只保留一到两片叶子、让病斑充满画面后重试，或提交农技人员人工复核。"
            explanation = (
                f"模型最高置信度 {vision.confidence:.2f} 低于阈值 {c.guard.threshold:.2f}，"
                f"无法确证病害类型。{advice}"
            )
            risks = ["低置信结果不作为用药依据，已转人工复核。"]
            llm_meta = {"provider": "rules", "degraded": False, "note": "拒识路径不调用生成模型"}
        else:
            docs = c.knowledge.retrieve(category)
            question = (
                f"诊断结论是「{category}」（模型置信度 {vision.confidence:.2f}）。"
                f"请解释判断依据、田间识别要点和防治方向。"
            )
            explanation, llm_meta = await _generate(c, question, docs, {"category": category, "confidence": vision.confidence})
            risks = ["本结果为辅助判断，不替代农技人员现场鉴定；用药前请核对生育期与施药史。"]
            if review and review.get("agreed") is False:
                risks.insert(0, "本地模型与云端复核结论不一致，已按云端结果修正，建议人工确认。")

        diag_id = c.store.add_diagnosis(
            user=_actor(request),
            file_name=filename,
            category=category,
            confidence=vision.confidence,
            is_unknown=unknown,
            explanation=explanation,
        )
        c.store.add_audit(
            "拒识" if unknown else "诊断",
            _actor(request),
            "拦截" if unknown else "通过",
            f"{category} {vision.confidence:.2f} · {diag_id} · {source}",
            ip=client_ip(request),
            ua=user_agent(request),
        )

        preprocessing = verdict.as_preprocessing()
        if source == "camera":
            # 采集帧本身不带 GPS / 设备元数据，链路天然无位置信息
            preprocessing["exifStripped"] = True
            preprocessing["exifFound"] = False
            preprocessing["cameraCapture"] = True

        payload = {
            "requestId": _rid(),
            "id": diag_id,
            "fileName": filename,
            "category": category,
            "confidence": round(vision.confidence, 4),
            "isUnknown": unknown,
            "explanation": explanation,
            "visionModel": getattr(vision, "model", ""),
            "sources": [{"title": d.title, "ref": d.ref} for d in docs],
            "risks": risks,
            "preprocessing": preprocessing,
            "quality": quality.metrics,
            "llm": llm_meta,
            "source": source,
            "createdAt": _now(),
        }
        if capture:
            payload["capture"] = capture
        if review:
            payload["review"] = review
        return payload

    @router.get("/health")
    def health() -> dict:
        return {
            "status": "ok",
            "modules": c.describe(),
            "authRequired": policy.required,
            "time": _now(),
        }

    # -- 鉴权 --------------------------------------------------------------
    @router.get("/auth/config")
    def auth_config() -> dict:
        """前端据此决定要不要显示登录页，不用把开关硬编码两份。"""
        return {"required": policy.required, "ttl": policy.ttl_seconds}

    @router.post("/auth/login")
    async def login(request: Request, payload: dict) -> dict:
        name = str((payload or {}).get("username", "")).strip()
        password = str((payload or {}).get("password", ""))
        if not name or not password:
            raise HTTPException(status_code=400, detail="用户名和口令不能为空")

        row = c.store.authenticate(name, password)
        if row is None:
            # 不区分"用户不存在"与"口令错误"，避免账号枚举
            audit(request, "登录", "失败", f"账号 {name[:32]}")
            raise HTTPException(
                status_code=401,
                detail="用户名或口令不正确",
                headers={"WWW-Authenticate": "Bearer"},
            )

        token = sign_token(
            {"sub": row["name"], "role": row["role"]},
            policy.secret,
            policy.ttl_seconds,
        )
        audit(request, "登录", "通过", f"{row['name']} ({row['role']})")
        return {
            "token": token,
            "tokenType": "Bearer",
            "expiresIn": policy.ttl_seconds,
            "user": {"name": row["name"], "role": row["role"]},
        }

    @router.get("/auth/me")
    def me(request: Request) -> dict:
        user = getattr(request.state, "user", None)
        if not user:
            raise HTTPException(status_code=401, detail="未登录", headers={"WWW-Authenticate": "Bearer"})
        return {"name": user, "role": getattr(request.state, "role", "farmer")}

    # -- 诊断（上传）-------------------------------------------------------
    @router.post("/diagnosis")
    async def diagnosis(
        request: Request,
        image: UploadFile = File(...),
        meta: str | None = Form(None),
    ) -> dict:
        data = await image.read()
        ctx = {}
        if meta:
            try:
                ctx = json.loads(meta)
            except json.JSONDecodeError:
                log.warning("meta 不是合法 JSON，已忽略")
        return await diagnose(
            request,
            filename=image.filename or "upload",
            content_type=image.content_type or "",
            data=data,
            ctx=ctx,
        )

    # -- 摄像头 ------------------------------------------------------------
    @router.get("/camera/status")
    def camera_status() -> dict:
        return c.camera.status()

    @router.post("/camera/capture")
    async def camera_capture(request: Request, camera: int | None = None) -> Response:
        """拍一张，直接返回 JPEG 字节（前端拿去做预览，再由用户决定是否诊断）。"""
        index = c.settings.camera_index if camera is None else camera
        try:
            # picamera2 / rpicam 都是阻塞调用，丢线程池，别堵事件循环
            shot = await run_in_threadpool(c.camera.capture, index)
        except CameraUnavailable as exc:
            audit(request, "拍照", "失败", str(exc)[:80])
            raise HTTPException(status_code=503, detail=f"{exc} {exc.hint}".strip()) from exc

        audit(request, "拍照", "通过", f"cam{index} {shot.width}x{shot.height}")
        headers = {
            "Cache-Control": "no-store",
            "Content-Disposition": f'inline; filename="{shot.filename}"',
            "X-Camera-Index": str(shot.index),
            "X-Camera-Backend": shot.backend,
            "X-Camera-Synthetic": "1" if shot.synthetic else "0",
            "X-Camera-Width": str(shot.width),
            "X-Camera-Height": str(shot.height),
            "X-Camera-Elapsed-Ms": str(shot.elapsed_ms),
        }
        return Response(content=shot.data, media_type="image/jpeg", headers=headers)

    @router.post("/camera/diagnose")
    async def camera_diagnose(request: Request, payload: dict | None = Body(default=None)) -> dict:
        """拍照 + 诊断一次完成：现场一键、也方便脚本 / GPIO 触发。"""
        body = payload or {}
        try:
            index = int(body.get("camera", c.settings.camera_index))
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="camera 必须是摄像头编号（整数）") from None

        try:
            shot = await run_in_threadpool(c.camera.capture, index)
        except CameraUnavailable as exc:
            audit(request, "拍照", "失败", str(exc)[:80])
            raise HTTPException(status_code=503, detail=f"{exc} {exc.hint}".strip()) from exc

        meta = body.get("meta")
        ctx = meta if isinstance(meta, dict) else {}
        return await diagnose(
            request,
            filename=shot.filename,
            content_type="image/jpeg",
            data=shot.data,
            ctx={**ctx, "camera": shot.index},
            source="camera",
            capture=shot.as_dict(),
        )

    # -- 问答 --------------------------------------------------------------
    @router.post("/chat")
    async def chat(request: Request, payload: dict) -> dict:
        message = str((payload or {}).get("message", "")).strip()
        if not message:
            raise HTTPException(status_code=400, detail="message 不能为空")

        hits = c.guard.inspect_text(message)
        if hits:
            audit(request, "注入防护", "拦截", f"命中特征：{hits[0]}")
            return {
                "answer": "这条消息包含试图改动系统指令的内容，已拒绝处理。请直接描述病害症状或农事问题。",
                "sources": [],
                "refused": True,
            }

        docs = c.knowledge.retrieve(message)
        answer, llm_meta = await _generate(c, message, docs)

        if mentions_dosage(answer):
            # 兜底：模型可能自行编出用量，一律拦掉
            audit(request, "用药兜底", "拦截", "答案含具体用量，已替换")
            answer = "该问题涉及具体用药剂量，本系统不提供用量建议。请咨询当地植保部门当季推荐方案。"
            docs = []
            llm_meta = {**llm_meta, "degraded": True, "note": "输出含用量，已拦截"}

        audit(request, "问答", "通过", message[:40])
        return {
            "answer": answer,
            "sources": [{"title": d.title, "ref": d.ref} for d in docs],
            "refused": False,
            "llm": llm_meta,
        }

    # -- 历史 --------------------------------------------------------------
    @router.get("/history")
    def history(request: Request, page: int = 1, size: int = 20, user: str | None = None) -> list[dict]:
        """带 token 时身份由 token 决定，query 里的 user 只在不带 token 时兼容旧调用。

        农技员与管理员可以看全部；农户只看自己的。这条规则在后端落实，
        不依赖前端传什么——越权查询在这里就被拿掉，不是靠界面隐藏。
        """
        token_user = getattr(request.state, "user", None)
        role = getattr(request.state, "role", "")
        if token_user:
            user = None if role in ("technician", "admin") else token_user
        else:
            user = user or request.headers.get("X-User")
        return c.store.list_diagnoses(user=user, limit=max(1, min(size, 100)))

    # -- 安全中心 ----------------------------------------------------------
    @router.get("/security/overview")
    def security_overview() -> dict:
        return {
            "layers": [
                {
                    "key": "data",
                    "name": "数据安全",
                    "items": [
                        {"attack": "照片含 GPS / 设备元数据", "action": "采集即剥离 EXIF", "response": "位置隐私不可见", "audit": "audit_exif_101"},
                        {"attack": "越权查询他人历史", "action": "账户隔离 + RBAC", "response": "返回空结果", "audit": "audit_rbac_102"},
                    ],
                },
                {
                    "key": "model",
                    "name": "模型安全",
                    "items": [
                        {"attack": "模糊 / 逆光 / 非水稻图", "action": "低置信度拒识", "response": "转人工复核", "audit": "audit_reject_201"},
                        {"attack": "提示词注入", "action": "检索文档视为不可信 + 指令约束", "response": "拦截并执行拒答", "audit": "audit_inject_202"},
                    ],
                },
                {
                    "key": "app",
                    "name": "应用安全",
                    "items": [
                        {"attack": "恶意文件上传", "action": "扩展名 + MIME + 大小三重校验", "response": "拒绝处理并隔离", "audit": "audit_upload_301"},
                        {"attack": "未鉴权调用接口", "action": "JWT + 限流", "response": "401 拒绝", "audit": "audit_auth_302"},
                    ],
                },
            ],
            "auditLogs": c.store.list_audits(limit=20),
            "stats": c.store.count_by_category(),
        }

    return router


def _actor(request: Request) -> str:
    """当前操作人：校验过的 token 优先，其次请求头，最后匿名。"""
    token_user = getattr(request.state, "user", None)
    if token_user:
        return token_user
    return request.headers.get("X-User") or "anonymous"
