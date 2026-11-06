# 接口文档

## 通用约定

| 项 | 说明 |
|---|---|
| Base URL | `http://<host>:8000/api` |
| 编码 | 请求与响应均为 UTF-8，JSON 响应 `application/json` |
| 时间格式 | `YYYY-MM-DD HH:MM`（本地时区，不带时区后缀） |
| 鉴权 | `Authorization: Bearer <token>`。`AUTH_REQUIRED=0` 时可匿名访问 |
| 限流 | 普通接口 120 次/分钟/IP；登录 10 次/分钟/IP。超限返回 429 + `Retry-After` |
| 错误体 | FastAPI 标准 `{"detail": "说明文字"}`，`detail` 为可直接展示给用户的中文 |

### 鉴权范围

`/api/health`、`/api/auth/login`、`/api/auth/config` 三个路径公开，其余接口在 `AUTH_REQUIRED=1` 时必须带 token。

### 角色

| role | 权限 |
|---|---|
| `farmer` | 只看自己的诊断历史 |
| `technician` | 看全部历史 |
| `admin` | 看全部历史 |

角色来自 token 里的 `role` 声明，不信任前端传参。

### 接口总表

| 方法 | 路径 | 用途 | 公开 |
|---|---|---|---|
| GET | `/api/health` | 健康检查与服务能力 | 是 |
| GET | `/api/auth/config` | 前端判断是否要登录 | 是 |
| POST | `/api/auth/login` | 登录换 token | 是 |
| GET | `/api/auth/me` | 当前登录身份 | 否 |
| POST | `/api/diagnosis` | 上传照片诊断 | 否 |
| GET | `/api/camera/status` | 摄像头状态 | 否 |
| POST | `/api/camera/capture` | 拍一张，返回 JPEG | 否 |
| POST | `/api/camera/diagnose` | 拍照并诊断 | 否 |
| POST | `/api/chat` | 农业问答 | 否 |
| GET | `/api/history` | 诊断历史 | 否 |
| GET | `/api/security/overview` | 安全中心数据 | 否 |

---

## GET /api/health

返回服务状态与当前实际装配的模块。前端据此提示「未加载深度模型」「摄像头不可用」这类降级状态。

```json
{
  "status": "ok",
  "modules": {
    "vision": "heuristic-v1",
    "vision_note": "未加载深度模型权重，使用颜色+形态基线",
    "camera": "picamera2",
    "camera_count": 1,
    "quality": "rules",
    "knowledge": "lexical",
    "llm": {"enabled": false, "chain": [], "reviewer": null, "reviewBand": [0.4, 0.6]},
    "store": "/home/xwj/DaoAn-MedIntel/data/daoan.db",
    "confidence_threshold": 0.6,
    "auth_required": false
  },
  "authRequired": false,
  "time": "2026-11-06 00:14"
}
```

`vision` 的取值：`onnx`（深度模型）、`heuristic-v1`（规则基线）、`mock`（固定返回，仅测试）。
`vision_note` 为空字符串表示已加载真实权重。

---

## GET /api/auth/config

```json
{"required": false, "ttl": 28800}
```

`ttl` 是 token 有效期（秒），默认 8 小时。

---

## POST /api/auth/login

请求：

```json
{"username": "农户A", "password": "明文口令"}
```

成功 200：

```json
{
  "token": "eyJhbGciOiJIUzI1NiIs...",
  "tokenType": "Bearer",
  "expiresIn": 28800,
  "user": {"name": "农户A", "role": "farmer"}
}
```

| 状态码 | 场景 |
|---|---|
| 400 | 用户名或口令为空 |
| 401 | 账号不存在或口令错误（两者不区分，避免账号枚举） |
| 429 | 登录尝试过于频繁 |

---

## GET /api/auth/me

```json
{"name": "农户A", "role": "farmer"}
```

未登录或无 token 返回 401。

---

## POST /api/diagnosis

上传照片诊断。`multipart/form-data`。

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `image` | file | 是 | JPG / PNG / WebP，≤ 8MB |
| `meta` | string | 否 | 附加信息 JSON 字符串，当前仅记录，不参与判定 |

成功 200：

```json
{
  "requestId": "req_3f9a2c1d8b04",
  "id": "diag_20261106_0001",
  "fileName": "leaf.jpg",
  "category": "稻瘟病",
  "confidence": 0.7812,
  "isUnknown": false,
  "explanation": "……",
  "visionModel": "heuristic-v1",
  "sources": [{"title": "《水稻稻瘟病防治技术规程》", "ref": "KB-001 / 2024版"}],
  "risks": ["本结果为辅助判断，不替代农技人员现场鉴定；用药前请核对生育期与施药史。"],
  "preprocessing": {"formatOk": true, "sizeOk": true, "clarityOk": true, "exifStripped": true, "exifFound": false},
  "quality": {"width": 1920, "height": 1080, "blurVariance": 312.7, "brightness": 126.4, "overexposedRatio": 0.01, "leafRatio": 0.62},
  "llm": {"provider": "template", "degraded": true, "note": "未配置云端模型，使用本地知识库模板"},
  "source": "upload",
  "createdAt": "2026-11-06 00:14"
}
```

拍照入口额外带两个字段：

```json
{
  "source": "camera",
  "capture": {"index": 0, "model": "imx219", "backend": "picamera2", "width": 1920, "height": 1080, "elapsedMs": 485, "synthetic": false, "fileName": "camera0-20261106-001432.jpg"},
  "preprocessing": {"cameraCapture": true, "exifStripped": true, "exifFound": false}
}
```

灰区触发云端复核时追加：

```json
{"review": {"provider": "qwen3-vl-plus", "agreed": false, "category": "白叶枯病", "reason": "病斑沿叶脉呈长条，边缘呈黄白色", "degraded": false}}
```

### 返回字段说明

| 字段 | 说明 |
|---|---|
| `category` | 五类之一：正常叶片 / 稻瘟病 / 白叶枯病 / 纹枯病 / 未知/需复核 |
| `confidence` | 0–1，已四舍五入到 4 位 |
| `isUnknown` | 拒识标记，前端应显著提示 |
| `visionModel` | 实际使用的视觉实现，如 `heuristic-v1` 或 `onnx:224px/0.131s` |
| `sources` | 命中的知识库条目，可能是空数组 |
| `risks` | 风险提示，前端应展示 |
| `preprocessing` | 上传校验结果，`exifStripped` 表示已剥离元数据 |
| `quality` | 画面质量指标，可直接用于调试 |
| `llm` | `provider` 为 `template` 说明是本地模板，不是云端生成 |

### 错误码

| 状态码 | detail 示例 | 触发条件 |
|---|---|---|
| 400 | `文件头不是 JPEG/PNG/WebP，已拒绝` | 文件头不是图片 |
| 400 | `文件超过上限 8MB` | 超过 `MAX_UPLOAD_MB` |
| 400 | `扩展名 .gif 不在允许列表` | 扩展名不在白名单 |
| 400 | `扩展名/类型与真实格式（jpeg）不一致` | 伪装文件 |
| 400 | `分辨率过低（短边 240px），请至少 320px 后重拍` | 短边不足 |
| 400 | `画面过暗，请补光或避开逆光后重拍` | 灰度均值 < 38 |
| 400 | `画面过曝，病斑细节已丢失，请避开强光或阴影拍摄` | 均值 > 210 或高光占比 > 0.22 |
| 400 | `画面中未检测到水稻叶片，请让病叶充满画面后重拍` | 叶片像素占比 < 6% |
| 400 | `画面模糊，请保持稳定、对准病斑后重拍` | 拉普拉斯方差 < 55 |
| 401 | `未登录或登录已失效，请重新登录` | `AUTH_REQUIRED=1` 且无有效 token |
| 429 | `请求过于频繁，请 N 秒后再试` | 超限流 |

---

## GET /api/camera/status

```json
{
  "available": true,
  "backend": "picamera2",
  "synthetic": false,
  "busy": false,
  "resolution": "1920x1080",
  "cameras": [
    {"index": 0, "model": "imx219", "location": "左", "available": true, "native": "3280x2464"}
  ],
  "hint": ""
}
```

| 字段 | 说明 |
|---|---|
| `backend` | `picamera2` / `cli`（rpicam-still）/ `mock`（演示图）/ `off`（无摄像头） |
| `synthetic` | 为 `true` 表示返回的是演示图，不是真实采集 |
| `hint` | 不可用时的排查提示，前端应展示 |

---

## POST /api/camera/capture

拍一张，直接返回 `image/jpeg` 字节，不返回 JSON。用于前端预览，用户确认后再决定是否诊断。

Query 参数：`camera`（整数，可选，默认取 `CAMERA_INDEX`）

响应头带元信息：

| 响应头 | 说明 |
|---|---|
| `X-Camera-Index` | 实际使用的摄像头编号 |
| `X-Camera-Backend` | 后端实现 |
| `X-Camera-Synthetic` | `1` 表示演示图 |
| `X-Camera-Width` / `X-Camera-Height` | 分辨率 |
| `X-Camera-Elapsed-Ms` | 采集耗时 |

失败返回 503，`detail` 含可读原因与排查提示（如「摄像头被占用，先停掉占用进程」）。

---

## POST /api/camera/diagnose

拍照并诊断，一次完成。请求体可选：

```json
{"camera": 0, "meta": {"plot": "A3", "note": "雨后第二天"}}
```

返回结构与 `POST /api/diagnosis` 相同，另外带 `source: "camera"` 与 `capture` 对象。

`camera` 不是整数时返回 400。摄像头不可用返回 503。

---

## POST /api/chat

```json
{"message": "叶子发黄卷起来咋办"}
```

成功 200：

```json
{
  "answer": "……",
  "sources": [{"title": "《水稻纹枯病防治要点》", "ref": "KB-009 / 2024版"}],
  "refused": false,
  "llm": {"provider": "qwen/qwen-plus", "latencyMs": 1240, "degraded": false, "note": ""}
}
```

命中提示词注入特征时返回 200，但 `refused: true`，`answer` 为固定拒答文案，`sources` 为空。

答案里出现具体用药剂量时会被整段替换为「请咨询当地植保部门」，`llm.note` 标为「输出含用量，已拦截」。

| 状态码 | 场景 |
|---|---|
| 400 | `message` 为空 |

---

## GET /api/history

Query 参数：

| 参数 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `size` | int | 20 | 返回条数，上限 100 |
| `user` | string | — | 仅在不带 token 时生效，兼容旧调用 |
| `page` | int | 1 | **当前未参与分页**，保留字段。需要翻页请用 `size` + 前端截取 |

```json
[
  {
    "id": "diag_20261106_0001",
    "category": "稻瘟病",
    "confidence": 0.7812,
    "user": "农户A",
    "createdAt": "2026-11-06 00:14",
    "risk": "已提示复核"
  }
]
```

带 token 时身份由 token 决定：`farmer` 只能查到自己的记录，传 `user` 参数无效。

---

## GET /api/security/overview

返回三层安全防护的静态说明、最近 20 条审计日志、按类别统计的诊断数。

```json
{
  "layers": [
    {
      "key": "data",
      "name": "数据安全",
      "items": [
        {"attack": "照片含 GPS / 设备元数据", "action": "采集即剥离 EXIF", "response": "位置隐私不可见", "audit": "audit_exif_101"}
      ]
    }
  ],
  "auditLogs": [
    {"time": "2026-11-06 00:14", "type": "诊断", "actor": "农户A", "result": "通过", "detail": "稻瘟病 0.78 · diag_xxx · upload", "ip": "10.216.47.152", "ua": "curl/8.7.1"}
  ],
  "stats": {"正常叶片": 12, "稻瘟病": 8, "未知/需复核": 3}
}
```

审计 `type` 取值：`诊断` / `拒识` / `上传拦截` / `质量拦截` / `鉴权` / `限流` / `登录` / `拍照` / `问答` / `注入防护` / `用药兜底` / `云端复核`。

---

## 调用示例

```bash
# 健康检查
curl -s http://127.0.0.1:8000/api/health | python3 -m json.tool

# 上传诊断
curl -s -X POST -F "image=@public/demo/demo-leaf.jpg;type=image/jpeg" \
  http://127.0.0.1:8000/api/diagnosis | python3 -m json.tool

# 拍照诊断
curl -s -X POST -H "Content-Type: application/json" -d '{"camera":0}' \
  http://127.0.0.1:8000/api/camera/diagnose | python3 -m json.tool

# 登录后带 token 查询
TOKEN=$(curl -s -X POST -H "Content-Type: application/json" \
  -d '{"username":"农户A","password":"..."}' \
  http://127.0.0.1:8000/api/auth/login | python3 -c "import json,sys;print(json.load(sys.stdin)['token'])")
curl -s -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8000/api/history
```

## 与服务端常量对照

改这些常量会影响接口行为，改完同步本文档：

| 位置 | 常量 | 当前值 |
|---|---|---|
| `services/quality.py` | `MIN_SHORT_SIDE` / `BLUR_VAR` / `DARK_MEAN` / `BRIGHT_MEAN` / `OVEREXPOSED_RATIO` / `LEAF_RATIO` | 320 / 55 / 38 / 210 / 0.22 / 0.06 |
| `services/guard.py` | 上传大小上限 | 取 `MAX_UPLOAD_MB`，默认 8 |
| `config.py` | `confidence_threshold` | 0.60 |
| `config.py` | `review_low` / `review_high` | 0.40 / 0.60 |
| `services/auth.py` | `AuthPolicy.ttl_seconds` | 28800 |
