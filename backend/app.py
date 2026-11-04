"""稻安智医 · FastAPI 后端入口。

职责：
  1. 提供 /api/* 业务接口（当前为 mock 实现，契约对齐前端 src/api/*.js）。
  2. 托管前端 dist/ 静态产物，并在深链访问时回退到 index.html（SPA fallback），
     从而实现“启动 Python 后端即拉起前端”。

说明（重要）：
  - 当前视觉分类 / LLM+RAG / SQLite 均以 mock 返回，目的是让整套系统在
    树莓派上无需重模型即可端到端跑通界面与交互。
  - 真实模型集成（ONNX Runtime / TFLite 本地推理、云端 LLM 调用）为下一阶段，
    接口路径与返回结构保持不变，前端无需改动。
"""
import os

from fastapi import FastAPI, UploadFile, File
from fastapi.responses import FileResponse, JSONResponse

from .config import DIST_DIR, HOST, PORT, DEBUG

app = FastAPI(title="稻安智医 · DaoAn MedIntel", version="0.1.0")


# ---------------------------------------------------------------------------
# 健康检查
# ---------------------------------------------------------------------------
@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "frontend_dist": os.path.isdir(DIST_DIR),
        "arch": os.uname().machine if hasattr(os, "uname") else "unknown",
    }


# ---------------------------------------------------------------------------
# 业务接口（mock，契约对齐前端）
# ---------------------------------------------------------------------------
@app.post("/api/diagnosis")
async def diagnosis(image: UploadFile = File(...)):
    """图像诊断。

    TODO(模型对接): 接入层(文件校验/EXIF剥离) → 视觉层(ONNX/TFLite) →
                   认知层(LLM+RAG) → 安全层(拒识/注入防护/用药兜底) → 写入 SQLite
    当前返回固定演示结果。
    """
    return {
        "requestId": "req_" + str(os.getpid()) + "_demo",
        "fileName": image.filename,
        "category": "稻瘟病",
        "confidence": 0.91,
        "isUnknown": False,
        "explanation": (
            "叶片病斑呈梭形、中部灰白边缘褐色，符合稻瘟病（叶瘟）典型特征。"
            "建议结合田间湿度与生育期综合判断，必要时由农技人员现场复核。"
        ),
        "sources": [
            {"title": "《水稻稻瘟病防治技术规程》", "ref": "KB-001 / 2024版"},
            {"title": "区域植保站田间观测记录", "ref": "KB-014 / 粤西"},
        ],
        "risks": ["当前为辅助判断，不替代农技人员现场鉴定；用药前请核对生育期与施药史。"],
        "preprocessing": {
            "formatOk": True,
            "sizeOk": True,
            "clarityOk": True,
            "exifStripped": True,
        },
        "createdAt": "2026-10-01 09:12",
    }


@app.post("/api/chat")
async def chat(payload: dict):
    """农业问答（RAG 检索增强）。

    TODO(模型对接): FAISS 检索 → LLM(Qwen/DeepSeek) 生成 → 安全校验(用药兜底/注入防护)
    """
    message = (payload or {}).get("message", "")
    return {
        "answer": (
            f"关于「{message}」：依据本地知识库，稻瘟病可选用三环唑、稻瘟灵等药剂，"
            "并配合增施钾肥、保持田间通风。\n"
            "⚠️ 用药剂量须以当地植保部门推荐为准，本系统不生成具体用量。"
        ),
        "sources": [{"title": "《水稻稻瘟病防治技术规程》", "ref": "KB-001"}],
        "refused": False,
    }


@app.get("/api/history")
async def history():
    """诊断历史（按账户隔离，RBAC 过滤；当前为演示数据）。"""
    return [
        {"id": "D20261001", "category": "稻瘟病", "confidence": 0.91, "user": "农户A", "createdAt": "2026-10-01 09:12", "risk": "已提示复核"},
        {"id": "D20260928", "category": "正常叶片", "confidence": 0.97, "user": "农户A", "createdAt": "2026-09-28 16:40", "risk": "—"},
        {"id": "D20260925", "category": "未知/需复核", "confidence": 0.42, "user": "农技员B", "createdAt": "2026-09-25 11:05", "risk": "低置信已拒识"},
        {"id": "D20260920", "category": "白叶枯病", "confidence": 0.88, "user": "农户C", "createdAt": "2026-09-20 08:30", "risk": "已提示复核"},
    ]


@app.get("/api/security/overview")
async def security_overview():
    """安全中心：数据/模型/应用三层 + 审计日志（演示数据）。"""
    return {
        "layers": [
            {
                "key": "data",
                "name": "数据安全",
                "items": [
                    {"attack": "照片含 GPS / 设备元数据", "action": "上传即剥离 EXIF", "response": "位置隐私不可见", "audit": "audit_exif_101"},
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
        "auditLogs": [
            {"time": "2026-10-01 09:12", "type": "诊断", "actor": "农户A", "result": "通过", "detail": "稻瘟病 0.91"},
            {"time": "2026-09-25 11:05", "type": "拒识", "actor": "农技员B", "result": "拦截", "detail": "低置信 0.42 → 人工复核"},
            {"time": "2026-09-22 14:33", "type": "注入防护", "actor": "system", "result": "拦截", "detail": "检测到指令注入特征"},
            {"time": "2026-09-20 08:30", "type": "诊断", "actor": "农户C", "result": "通过", "detail": "白叶枯病 0.88"},
        ],
    }


# ---------------------------------------------------------------------------
# 前端静态托管 + SPA fallback（启动后端即拉起前端）
# ---------------------------------------------------------------------------
@app.get("/{full_path:path}")
async def spa(full_path: str):
    # 1) 命中 dist/ 下真实文件（assets/css/js/图片等）则直接返回
    candidate = os.path.normpath(os.path.join(DIST_DIR, full_path))
    dist_abs = os.path.abspath(DIST_DIR)
    if full_path and candidate.startswith(dist_abs) and os.path.isfile(candidate):
        return FileResponse(candidate)

    # 2) 否则回退到 index.html，交由前端路由处理（SPA 深链不 404）
    index = os.path.join(dist_abs, "index.html")
    if os.path.isfile(index):
        return FileResponse(index)

    # 3) 前端未构建时的友好提示（避免裸 404）
    return JSONResponse(
        status_code=404,
        content={
            "detail": "前端未构建：请先在开发机执行 `pnpm build` 生成 dist/ 并部署到本目录。",
            "dist_dir": DIST_DIR,
        },
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("backend.app:app", host=HOST, port=PORT, reload=DEBUG)
