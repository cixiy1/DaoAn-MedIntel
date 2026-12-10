"""实时链路的 HTTP / WebSocket 接口。

鉴权只有一层：配置了 LIVE_TOKEN 就要求请求带 token（查询参数或请求头都行），
没配置就直通——局域网演示时省事，对外暴露前必须设上，否则谁都能看你的摄像头。

不做上传校验与 EXIF 剥离：这条链路不接收文件，画面是 Pi 自己采的。
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import time

from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse, Response, StreamingResponse

from ..container import Container
from ..services.guard import mentions_dosage
from ..services.llm import SYSTEM_PROMPT, LLMUnavailable
from ..services.llm_profile import PRESETS
from .labels import catalog
from .pipeline import BOUNDARY, LivePipeline

log = logging.getLogger(__name__)

# 客户端问什么，就带上「当前这一帧看到了什么」，否则模型只能空谈
LIVE_SYSTEM_EXTRA = """
你现在在解析一台田间设备的实时画面。下面是设备刚给出的结论，回答时优先结合它，
但不要把它当成绝对正确：如果用户描述与画面结论冲突，先指出冲突再给建议。

当前画面结论：
{context}

回答仍然遵守前面的全部规则：不给具体用量，不编造资料里没有的内容。
"""

# 拍摄分析：一次定格、一段完整说明。分段写是为了让报告能直接展示，
# 也让「判断依据 / 该怎么办」这两件不同的事不会混成一段。
CAPTURE_SYSTEM = """
下面是一张田间拍摄的定格画面，分割模型已经跑完，给出的结论是：

{context}

请据此写一份农户能照着做的说明。硬性要求：
- 写四段，每段一个自然段，不要编号、不要小标题、不要 markdown 记号；
- 第一段：画面里看到了什么，包括病斑的位置、形态、分布；
- 第二段：这个结论有多可信，以及什么情况下它可能是错的；
- 第三段：接下来三天先做什么，动作要具体，但不许出现任何药剂名称、浓度与用量；
- 第四段：什么情况下应当带着样品去找当地植保站；
- 全文 400 字以内，语气平实，不写客套话与鼓励语。
"""

CAPTURE_QUESTION = "请按上面的要求写这份诊断说明。"

# 两处兜底共用：模型不可用走规则拼接，命中用量走固定口径
NO_DETECT_REPORT = (
    "这一帧没有检出符合病害特征的区域，叶片表面暂未见明显病斑。\n"
    "模型只对训练过的类别敏感，早期症状、叶背病斑、缺素黄化都可能漏检。"
    "没有检出并不等于没有病害，只能说明这一帧里没有它认识的目标。\n"
    "接下来三天按常规田管走，重点看新叶和茎基部；同一位置隔两天再拍一次做对比，"
    "看斑块面积是否扩大。\n"
    "如果出现成片发黄、大面积枯死或茎基部腐烂，不要再等复拍结果，直接联系当地植保站。"
)

DOSAGE_REPLY = "该结论涉及具体用药剂量，本系统不提供用量建议。请咨询当地植保部门当季推荐方案。"


def _sse(event: str, data: dict) -> bytes:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n".encode()


# 把 bbox 中心点换算成「画面左上 / 中部 / 右下」这类位置词，报告里要能指得着地方
def _position(bbox: list) -> str:
    try:
        x = (float(bbox[0]) + float(bbox[2])) / 2
        y = (float(bbox[1]) + float(bbox[3])) / 2
    except (IndexError, TypeError, ValueError):
        return "中部"
    col = "左" if x < 0.34 else ("右" if x > 0.66 else "中")
    row = "上" if y < 0.34 else ("下" if y > 0.66 else "中")
    return "中部" if (col, row) == ("中", "中") else f"{row}{col}部"


# 云端不可用时的规则化报告：只用分割结果里已有的字段，不补充任何没测到的东西
def _rule_report(summary: dict, objects: list[dict]) -> str:
    if not objects:
        return NO_DETECT_REPORT

    label = str(summary.get("label") or "未知")
    kind = str(summary.get("kind") or "")
    conf = float(summary.get("conf") or 0.0)
    coverage = float(summary.get("coverage") or 0.0)
    severity = str(summary.get("severity") or "-")
    count = int(summary.get("count") or len(objects))
    advice = str(summary.get("advice") or "")

    top = max(objects, key=lambda o: float(o.get("area") or 0))
    where = _position(top.get("bbox") or [])
    top_conf = float(top.get("conf") or 0.0)

    p1 = (
        f"画面中检出 {count} 处符合「{label}」特征的区域，面积最大的一处在画面{where}，"
        f"单处置信度 {top_conf * 100:.0f}%，全部区域合计覆盖约 {coverage * 100:.1f}% 的画面，"
        f"按覆盖率判为{severity}。"
    )
    p2 = (
        f"整帧结论取自面积最大的一处，置信度 {conf * 100:.0f}%。"
        f"{'这个类别属于' + kind + '，' if kind else ''}"
        "覆盖率只是掩膜占画面的比例，不等于减产幅度；"
        "逆光、叶面反光、露水与背景杂草都会让掩膜偏大或偏小，"
        "同一片叶子的正面与背面给出的结果也可能不同。"
    )
    p3 = advice or "先在发病中心做标记，观察两三天内的扩展方向，再决定是否需要干预。"
    p3 += "这三天内不要盲目加药，先把位置、面积和天气记下来。"
    p4 = "如果斑块在三天内明显扩大、或田间出现成片枯死，带上病叶样品到当地植保站做镜检确认。"
    return "\n".join([p1, p2, p3, p4])


# 报告里要交代清楚「模型看到了什么」，只给一个类别名撑不起详细解读
def _detail_context(result: dict) -> str:
    summary = result.get("summary") or {}
    objects = result.get("objects") or []
    parts = [
        f"类别 {summary.get('label', '未知')}",
        f"类别性质 {summary.get('kind') or '未知'}",
        f"最高置信度 {round(float(summary.get('conf') or 0) * 100)}%",
        f"病斑覆盖 {round(float(summary.get('coverage') or 0) * 100, 1)}%",
        f"严重度 {summary.get('severity', '-')}",
        f"检出 {summary.get('count', len(objects))} 处",
        f"模型 {result.get('model', '未知')}",
        f"单帧推理 {result.get('infer_ms', 0)} ms",
    ]
    if objects:
        spots = [
            f"{_position(o.get('bbox') or [])}占比 {round(float(o.get('area') or 0) * 100, 1)}%"
            f"（置信度 {round(float(o.get('conf') or 0) * 100)}%）"
            for o in objects[:6]
        ]
        parts.append("各处分部：" + "；".join(spots))
    return "，".join(parts)


# 鉴权：没配 token 就放行；配了就比对查询参数或请求头
def _check_token(container: Container, token: str | None, header: str | None) -> None:
    expected = container.settings.live_token
    if not expected:
        return
    if (token or header or "") != expected:
        raise HTTPException(status_code=401, detail="实时链路需要正确的 token")


def _check_admin(container: Container, request: Request | None, token: str | None) -> None:
    """改模型配置比看画面危险：能改 base_url 就能把已存的 Key 引到外部地址。

    设了 LIVE_TOKEN 就按口令校验；没设只允许本机回环操作，
    同网段其他设备必须先让管理员配上口令。
    """
    header = request.headers.get("x-live-token") if request else None
    if container.settings.live_token:
        _check_token(container, token, header)
        return
    host = (request.client.host if request and request.client else "") or ""
    if host not in ("127.0.0.1", "::1", "localhost"):
        raise HTTPException(
            status_code=403,
            detail="服务端没设 LIVE_TOKEN，只允许在树莓派本机改模型配置。"
                   "先在服务端设好口令，并把口令填到「设备连接 → 访问口令」再来保存",
        )


def create_live_router(container: Container, pipeline: LivePipeline) -> APIRouter:
    router = APIRouter(prefix="/live", tags=["live"])

    # -- 状态 -------------------------------------------------------------
    @router.get("/status")
    def status() -> dict:
        info = pipeline.status()
        info["llm"] = container.llm.describe()
        info["labels"] = catalog()
        return info

    @router.get("/labels")
    def labels() -> list[dict]:
        return catalog()

    # -- 文本模型设置（设置页填，填完即生效，不用重启服务）------------------
    @router.get("/llm")
    def llm_status() -> dict:
        info = container.llm.describe()
        info["presets"] = PRESETS
        return info

    @router.post("/llm")
    async def llm_save(payload: dict, token: str | None = None, request: Request = None) -> dict:
        _check_admin(container, request, token)
        try:
            return container.llm.apply(payload)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except OSError as exc:
            log.warning("模型配置写入失败：%s", exc)
            raise HTTPException(status_code=500, detail=f"配置保存失败：{exc}") from exc

    @router.post("/llm/test")
    async def llm_test(payload: dict | None = None, token: str | None = None,
                       request: Request = None) -> dict:
        """可以带一份未保存的配置来试：填完先测再存，省得存坏了才发现在报错。"""
        _check_admin(container, request, token)
        return await container.llm.probe(payload or None)

    @router.delete("/llm")
    def llm_reset(token: str | None = None, request: Request = None) -> dict:
        _check_admin(container, request, token)
        return container.llm.reset()

    # -- 画面 -------------------------------------------------------------
    @router.get("/stream")
    async def stream(token: str | None = None, request: Request = None) -> StreamingResponse:
        _check_token(container, token, request.headers.get("x-live-token") if request else None)

        async def gen():
            last = 0
            idle = 0.0
            while True:
                if await request.is_disconnected():
                    break
                got = await asyncio.to_thread(pipeline.wait_jpeg, last, 2.0)
                if got is None:
                    idle += 2.0
                    # 连续 30 秒没有新帧说明采集挂了，主动断开让客户端重连
                    if idle > 30:
                        log.warning("推流空闲超时，断开连接")
                        break
                    continue
                idle = 0.0
                last, jpeg = got
                yield BOUNDARY + b"Content-Type: image/jpeg\r\nContent-Length: " + str(len(jpeg)).encode() + b"\r\n\r\n" + jpeg + b"\r\n"

        return StreamingResponse(
            gen(),
            media_type="multipart/x-mixed-replace; boundary=frame",
            headers={"Cache-Control": "no-store, no-cache, must-revalidate", "Pragma": "no-cache"},
        )

    @router.get("/snapshot")
    def snapshot(overlay: int = 1) -> Response:
        data = pipeline.snapshot(overlay=bool(overlay))
        if not data:
            raise HTTPException(status_code=503, detail="还没有可用画面")
        return Response(content=data, media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    # -- 结果 -------------------------------------------------------------
    @router.websocket("/ws")
    async def ws(websocket: WebSocket, token: str | None = None) -> None:
        expected = container.settings.live_token
        if expected and token != expected:
            await websocket.close(code=1008)
            return
        await websocket.accept()
        last = -1
        last_beat = 0.0
        try:
            while True:
                await asyncio.sleep(0.12)
                data = pipeline.latest()
                if data.get("seq", 0) != last:
                    last = data.get("seq", 0)
                    await websocket.send_json(data)
                elif time.time() - last_beat > 5:
                    # 结果没变也发个心跳，客户端据此判断连接是否还活着
                    last_beat = time.time()
                    await websocket.send_json({"type": "heartbeat", "ts": round(time.time(), 3), "seq": last})
        except WebSocketDisconnect:
            pass
        except Exception as exc:
            log.info("WebSocket 断开：%s", exc)

    # -- 问答 -------------------------------------------------------------
    @router.post("/chat")
    async def chat(payload: dict) -> StreamingResponse:
        message = str((payload or {}).get("message", "")).strip()
        if not message:
            raise HTTPException(status_code=400, detail="message 不能为空")

        hits = container.guard.inspect_text(message)
        if hits:
            async def refused():
                yield _sse("error", {"message": "这条消息包含试图改动系统指令的内容，已拒绝处理。", "refused": True})
                yield _sse("done", {"refused": True})
            return StreamingResponse(refused(), media_type="text/event-stream")

        context = str((payload or {}).get("context", "")).strip() or _context_from(payload)
        docs = container.knowledge.retrieve(message)
        material = "\n".join(f"[{d.ref}] {d.title}：{d.text}" for d in docs) or "（本轮没有检索到相关资料）"
        system = SYSTEM_PROMPT.format(material=material) + LIVE_SYSTEM_EXTRA.format(context=context or "（暂无检测结果）")
        sources = [{"title": d.title, "ref": d.ref} for d in docs]

        async def gen():
            buf: list[str] = []
            try:
                async for delta in container.llm.stream(system, message, max_tokens=600):
                    buf.append(delta)
                    yield _sse("delta", {"t": delta})
            except LLMUnavailable as exc:
                yield _sse("error", {"message": f"云端模型暂不可用：{exc}"})
                yield _sse("done", {"degraded": True})
                return

            text = "".join(buf)
            # 流式吐出后才发现用量，无法中途拦，只能整段替换——和上传链路的兜底口径一致
            if mentions_dosage(text):
                container.store.add_audit("问答兜底", "拦截", "流式回答含具体用量，已替换")
                yield _sse("replace", {"text": "该问题涉及具体用药剂量，本系统不提供用量建议。请咨询当地植保部门当季推荐方案。"})
            yield _sse("done", {"sources": sources, "chars": len(text)})

        return StreamingResponse(
            gen(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )

    # -- 拍摄分析 ---------------------------------------------------------
    # 客户端点快门时调：定格当前帧，跑一遍完整说明，落一条记录。
    # 图片走 base64 回传，不另开取图接口——存档只在这一次请求里有意义，
    # 走 URL 还得管缓存与过期，局域网这点体积不值得。
    @router.post("/capture")
    async def capture(payload: dict | None = None) -> dict:
        body = payload or {}
        shot = pipeline.capture()
        if not shot:
            raise HTTPException(status_code=503, detail="还没有可用画面，等相机出第一帧再拍")

        result = shot["result"] or {}
        summary = result.get("summary") or {}
        objects = result.get("objects") or []
        label = str(summary.get("label") or "未知/需复核")
        conf = float(summary.get("conf") or 0.0)

        material = "\n".join(
            f"[{d.ref}] {d.title}：{d.text}"
            for d in container.knowledge.retrieve(f"{label} 症状 防治")
        ) or "（本轮没有检索到相关资料）"
        system = SYSTEM_PROMPT.format(material=material) + CAPTURE_SYSTEM.format(
            context=_detail_context(result)
        )

        report, provider = "", "rule"
        try:
            buf: list[str] = []
            # 1600 是按实测给的：这份提示词光推理就要 800 多 token，700 会让正文一个字都出不来
            async for delta in container.llm.stream(system, CAPTURE_QUESTION, max_tokens=1600):
                buf.append(delta)
            report = "".join(buf).strip()
            if report:
                provider = "cloud"
        except LLMUnavailable as exc:
            log.info("拍摄分析降级为规则报告：%s", exc)

        # 云端报告命中用量就整段作废，退到规则报告——规则报告里本来就没有剂量
        if report and mentions_dosage(report):
            container.store.add_audit("拍摄分析", "拦截", "报告含具体用量，已替换")
            report, provider = "", "rule"
        if not report:
            report = _rule_report(summary, objects)

        diag_id = container.store.add_diagnosis(
            user=str(body.get("user") or "农户A"),
            file_name=f"capture-{int(shot['ts'])}.jpg",
            category=label,
            confidence=conf,
            is_unknown=conf < container.settings.confidence_threshold,
            explanation=report,
        )
        return {
            "id": diag_id,
            "label": label,
            "ts": round(shot["ts"], 3),
            "seq": shot["seq"],
            "summary": summary,
            "objects": objects,
            "model": result.get("model", ""),
            "infer_ms": result.get("infer_ms", 0),
            "frame": result.get("frame", {}),
            "report": report,
            "provider": provider,
            "degraded": provider != "cloud",
            "image": base64.b64encode(shot["overlay"]).decode(),
            "image_raw": base64.b64encode(shot["plain"]).decode(),
        }

    # -- 落库 -------------------------------------------------------------
    @router.post("/record")
    def record(payload: dict) -> dict:
        summary = (payload or {}).get("summary") or {}
        user = str((payload or {}).get("user") or "农户A")
        label = str(summary.get("label") or "未知/需复核")
        conf = float(summary.get("conf") or 0.0)
        advice = str(summary.get("advice") or "")
        diag_id = container.store.add_diagnosis(
            user=user,
            file_name=f"live-{int(time.time())}.jpg",
            category=label,
            confidence=conf,
            is_unknown=conf < container.settings.confidence_threshold,
            explanation=advice,
        )
        return {"id": diag_id, "label": label, "confidence": conf}

    @router.get("/history")
    def history(limit: int = 20, user: str | None = None) -> list[dict]:
        return container.store.list_diagnoses(user=user, limit=min(max(limit, 1), 100))

    # -- 安全中心 ----------------------------------------------------------
    @router.get("/security")
    def security(token: str | None = None, request: Request = None) -> dict:
        """Flutter 客户端的安全中心数据源。

        Web 前端走 `/api/security/overview`（JWT），那条链路客户端没有登录态，
        所以在这里用 LIVE_TOKEN 开一个只读口子，数据仍从同一份概览组装。
        """
        _check_token(container, token, request.headers.get("x-live-token") if request else None)
        from ..services.security import security_overview as build_overview

        st = pipeline.status()
        llm = container.llm.describe()
        stream = st.get("stream") or {}
        runtime = {
            "liveToken": bool(container.settings.live_token),
            "running": bool(st.get("running")),
            "openError": st.get("open_error") or "",
            "streamBackend": stream.get("backend") or "-",
            "segmenter": st.get("segmenter") or "-",
            "streamFps": st.get("stream_fps") or 0,
            "inferFps": st.get("infer_fps") or 0,
            "inferMs": st.get("infer_ms_median") or 0,
            "sharpness": st.get("sharpness") or 0,
            "errors": st.get("errors") or 0,
            "llmEnabled": bool(llm.get("enabled")),
            "llmModel": llm.get("model") or "-",
            "llmSource": llm.get("source") or "none",
            "llmLastError": llm.get("lastError") or "",
        }
        return build_overview(container.store, extra={"runtime": runtime})

    return router


# 把客户端传来的结构化结论拼成一句话，塞进系统提示
def _context_from(payload: dict) -> str:
    summary = (payload or {}).get("summary") or {}
    if not summary:
        return ""
    parts = [
        f"类别 {summary.get('label', '未知')}",
        f"置信度 {summary.get('conf', 0)}",
        f"病斑覆盖 {summary.get('coverage', 0)}",
        f"严重度 {summary.get('severity', '-')}",
    ]
    if summary.get("count"):
        parts.append(f"检出 {summary['count']} 处")
    return "，".join(parts)
