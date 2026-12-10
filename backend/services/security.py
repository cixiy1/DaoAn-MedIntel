"""安全概览：三层防护清单 + 审计日志 + 统计。

`/api/security/overview`（Web 前端，JWT 鉴权）与 `/live/security`
（Flutter 客户端，LIVE_TOKEN 鉴权）共用这一份数据，避免两处各写一套
防护条目、改了一处漏另一处。

实时链路的运行态（帧率、推理耗时、采集错误、口令是否启用）由调用方通过
`extra` 补进来：这些只有 live 侧拿得到，Web 侧没有 pipepine。
"""
from __future__ import annotations

from .store import Store

# 每条措施按「攻击输入 → 防护动作 → 系统响应 → 审计证据」写，
# 演示时能逐条指着讲，也方便对照审计日志里的实际记录。
LAYERS: list[dict] = [
    {
        "key": "data",
        "name": "数据安全",
        "items": [
            {
                "attack": "照片含 GPS / 设备元数据",
                "action": "采集即剥离 EXIF",
                "response": "位置隐私不可见",
                "audit": "audit_exif_101",
            },
            {
                "attack": "越权查询他人历史",
                "action": "账户隔离 + RBAC",
                "response": "返回空结果",
                "audit": "audit_rbac_102",
            },
            {
                "attack": "本地留档被随意翻看",
                "action": "记录只落类别与结论，不带原图",
                "response": "拿不到可复用的原始画面",
                "audit": "audit_store_103",
            },
        ],
    },
    {
        "key": "model",
        "name": "模型安全",
        "items": [
            {
                "attack": "模糊 / 逆光 / 非水稻图",
                "action": "低置信度拒识",
                "response": "转人工复核",
                "audit": "audit_reject_201",
            },
            {
                "attack": "提示词注入",
                "action": "检索文档视为不可信 + 指令约束",
                "response": "拦截并执行拒答",
                "audit": "audit_inject_202",
            },
            {
                "attack": "问答索要具体农药用量",
                "action": "回答流式兜底替换",
                "response": "整段换成咨询植保站",
                "audit": "audit_dosage_203",
            },
        ],
    },
    {
        "key": "app",
        "name": "应用安全",
        "items": [
            {
                "attack": "恶意文件上传",
                "action": "扩展名 + MIME + 文件头 + 体积四重校验",
                "response": "拒绝处理并隔离",
                "audit": "audit_upload_301",
            },
            {
                "attack": "未鉴权调用接口",
                "action": "JWT / LIVE_TOKEN + 限流",
                "response": "401 / 429 拒绝",
                "audit": "audit_auth_302",
            },
            {
                "attack": "改模型配置把 Key 引到外部地址",
                "action": "改配置要求管理员口令",
                "response": "无口令只许本机操作",
                "audit": "audit_admin_303",
            },
        ],
    },
]


def security_overview(store: Store, extra: dict | None = None) -> dict:
    """组装概览。`extra` 里的键直接合并到顶层，供实时链路补运行态。"""
    payload = {
        "layers": LAYERS,
        "auditLogs": store.list_audits(limit=20),
        "stats": store.count_by_category(),
        "auditCounts": store.count_audits_by_result(),
    }
    if extra:
        payload.update(extra)
    return payload
