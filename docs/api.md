# 接口文档

## 通用约定

| 项 | 说明 |
|---|---|
| Base URL | 离线接口 `http://<host>:8000/api`；实时接口 `http://<host>:8000/live` |
| 编码 | 请求与响应均为 UTF-8，JSON 响应 `application/json` |
| 时间格式 | `YYYY-MM-DD HH:MM`（本地时区，不带时区后缀）；实时链路的 `ts` 是 Unix 秒 |
| 鉴权 | 离线接口用 `Authorization: Bearer <token>`；实时接口用 `LIVE_TOKEN`（查询参数 `token` 或请求头 `x-live-token`） |
| 限流 | 普通接口 120 次/分钟/IP；登录 10 次/分钟/IP。超限返回 429 + `Retry-After`。实时接口不限流 |
| 错误体 | FastAPI 标准 `{"detail": "说明文字"}`，`detail` 为可直接展示给用户的中文 |

### 鉴权范围

`/api/health`、`/api/auth/login`、`/api/auth/config` 三个路径公开，其余接口在 `AUTH_REQUIRED=1` 时必须带 token。

`/live/*` 是另一套鉴权，由 `LIVE_TOKEN` 控制：

- `LIVE_TOKEN` 为空时全部放行。局域网演示方便，对外暴露前必须设。
- 设了以后，`/live/stream` 与 `/live/ws` 要带口令（`?token=xxx` 或 `x-live-token`），否则返回 401 / 关闭连接码 1008。
- 其余端点（`status`、`labels`、`snapshot`、`chat`、`capture`、`record`、`history`）**当前不校验口令**。这是已知的缺口：`capture` 会消耗云端额度，`record` 会写库。只在内网使用可以接受，对外暴露前要把这几个补上。
- **改模型配置（`POST/DELETE /live/llm`）收得最紧**：设了口令按口令校验；没设口令时只允许本机回环地址操作，同网段其他设备返回 403。原因是能改 `base_url` 就能把已存的 Key 引到外部地址。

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

### 实时链路总表

| 方法 | 路径 | 用途 | 需要口令 |
|---|---|---|---|
| GET | `/live/status` | 服务状态、帧率、清晰度、类别表 | 否 |
| GET | `/live/labels` | 类别中文名与性质 | 否 |
| GET | `/live/stream` | MJPEG 连续画面 | 是 |
| GET | `/live/snapshot` | 单帧 JPEG（可叠加标注） | 否 |
| WS | `/live/ws` | 推理结果推送 | 是 |
| POST | `/live/capture` | 快门：定格、解读、落库、回图 | 否 |
| POST | `/live/chat` | 带检测上下文的流式问答（SSE） | 否 |
| POST | `/live/record` | 只落库，不跑模型 | 否 |
| GET | `/live/history` | 最近诊断记录（含结论全文） | 否 |
| GET | `/live/security` | 安全中心概览：三层防护、审计、运行态 | 是 |
| GET | `/live/llm` | 当前文本模型配置与预设 | 否 |
| POST | `/live/llm` | 保存文本模型配置（热替换） | 本机或口令 |
| POST | `/live/llm/test` | 用一份配置试连通，不保存 | 本机或口令 |
| DELETE | `/live/llm` | 恢复默认配置 | 本机或口令 |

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
    "id": "D20261202-abcd",
    "category": "稻瘟病",
    "confidence": 0.7812,
    "isUnknown": false,
    "fileName": "capture-1764600000.jpg",
    "explanation": "画面中检出 1 处病斑……",
    "user": "农户A",
    "createdAt": "2026-12-02 03:11",
    "risk": "高于阈值 · 正常出具"
  }
]
```

字段说明：

| 字段 | 说明 |
|---|---|
| `explanation` | 落库时的结论全文。`/live/capture` 写四段报告，`/live/record` 写一句处置建议；旧记录可能为空 |
| `fileName` | 只用于区分来源，`capture-` 开头为定格分析，`live-` 开头为只存结论。库里不存原图，不要拿这个字段拼图片地址 |
| `isUnknown` | 置信度低于阈值被拒识 |
| `risk` | `低置信 · 建议复核` 或 `高于阈值 · 正常出具`。两者不能互换：正常记录不该标成需复核 |

带 token 时身份由 token 决定：`farmer` 只能查到自己的记录，传 `user` 参数无效。

---

## GET /api/security/overview

返回三层安全防护的静态说明、最近 20 条审计日志、按类别统计的诊断数。
Flutter 客户端走 `/live/security`（见实时链路一节），两者共用 `backend/services/security.py`，
区别在于鉴权：这里挂 `/api`，走 JWT；那里走 `LIVE_TOKEN`。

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
  "stats": {"正常叶片": 12, "稻瘟病": 8, "未知/需复核": 3},
  "auditCounts": {"通过": 12, "拦截": 3}
}
```

审计 `type` 取值：`诊断` / `拒识` / `上传拦截` / `质量拦截` / `鉴权` / `限流` / `登录` / `拍照` / `问答` / `注入防护` / `用药兜底` / `云端复核`。

---

## 实时链路接口

以下全部挂在 `/live` 前缀下，由 `backend/live/router.py` 提供。

### GET /live/status

给客户端轮询用，也是排查现场问题的第一入口。

```json
{
  "running": true,
  "open_error": "",
  "stream": {"backend": "picamera2", "index": 0, "size": [1280, 720], "awb": "auto"},
  "segmenter": "yolov8-seg-onnx:rice_seg.onnx",
  "seq": 5124,
  "jpeg_bytes": 43800,
  "stream_fps": 19.6,
  "infer_fps": 3.11,
  "infer_ms_median": 319.0,
  "sharpness": 15.4,
  "errors": 0,
  "uptime_s": 1280.4,
  "config": {"stream_fps": 20, "infer_fps": 6.0, "jpeg_quality": 78},
  "llm": {"enabled": true, "provider": "deepseek", "model": "deepseek-flash", "chain": ["deepseek"], "reviewer": null, "reviewBand": [0.4, 0.6]},
  "labels": [{"label": "稻瘟病", "kind": "真菌性", "advice": "……"}]
}
```

| 字段 | 说明 |
|---|---|
| `open_error` | 管线启动失败的原因，空串表示正常 |
| `stream.awb` | 当前白平衡模式（`auto` / `indoor` / …） |
| `seq` | 帧序号，单调递增；客户端借它判断画面是否在动 |
| `jpeg_bytes` | 单帧 JPEG 字节数。720p 约 40–50 KB，1080p 约 150–160 KB |
| `stream_fps` | 推流帧率，按最近 30 帧的时间跨度算 |
| `infer_fps` | 推理帧率，口径同上。**不是**「样本数 ÷ 开机秒数」——早期版本写错，跑二十分钟会摊薄到 0.09 |
| `infer_ms_median` | 最近 30 次推理的中位耗时 |
| `sharpness` | 画面中心 60% 区域的 Laplacian 方差（缩到 1/4 后计算）。用于手动调焦：失焦时个位数，合焦到几百 |
| `errors` | 取帧失败累计次数 |

`sharpness` 不能跨机器、跨分辨率比绝对值，只看同一台设备上转镜筒时的相对变化。

### GET /live/labels

```json
[{"label": "稻瘟病", "kind": "真菌性", "advice": "先看病斑形状：梭形、中央灰白、边缘褐色多为叶瘟……"}]
```

### GET /live/stream

`multipart/x-mixed-replace; boundary=frame`，持续推 JPEG。浏览器可以直接塞进 `<img src>`，Flutter 用 `Image.memory` 逐帧解。

- 每次取比参数 `after_seq` 更新的一帧，最多等 2 秒；
- 连续 30 秒没有新帧就主动断开，让客户端重连，避免连接挂着假活；
- 响应头 `Cache-Control: no-store`。

### GET /live/snapshot

单帧 JPEG。Query 参数 `overlay`（默认 1）：带框与掩膜轮廓；给 0 返回干净原图。

还没有可用画面时返回 503 `{"detail": "还没有可用画面"}`。

### WS /live/ws

结果推送。每 0.12 秒检查一次 `seq`，变化就发一帧：

```json
{
  "type": "detection",
  "seq": 5124,
  "ts": 1796102412.331,
  "model": "yolov8-seg-onnx:rice_seg.onnx",
  "infer_ms": 319.0,
  "frame": {"w": 1280, "h": 720},
  "objects": [
    {"name": "稻瘟病", "kind": "真菌性", "conf": 0.78, "bbox": [0.31, 0.42, 0.52, 0.61], "area": 0.041, "polygon": [[0.33, 0.44], [0.36, 0.43]]}
  ],
  "summary": {"label": "稻瘟病", "kind": "真菌性", "conf": 0.78, "coverage": 0.041, "severity": "轻", "count": 1, "advice": "……"},
  "ok": true
}
```

- 坐标全部归一化到 0–1，客户端乘自己的控件尺寸就能画；
- 结果没变化时每 5 秒发一次心跳：`{"type": "heartbeat", "ts": ..., "seq": ...}`；
- 需要口令时校验失败直接 `close(1008)`；
- 还没推理过时 `ok=false`，`summary.label` 为「等待首帧」。

### POST /live/capture

快门。定格当前帧、跑一遍完整解读、落一条记录。同步返回，5–20 秒（取决于云端）。

请求体可空，或带 `{"user": "农户A"}`。

```json
{
  "id": "diag_20261202_0007",
  "label": "稻瘟病",
  "ts": 1796102412.5,
  "seq": 5124,
  "summary": {"label": "稻瘟病", "conf": 0.78, "coverage": 0.041, "severity": "轻", "count": 1},
  "objects": [{"name": "稻瘟病", "conf": 0.78, "bbox": [0.31, 0.42, 0.52, 0.61], "area": 0.041, "polygon": []}],
  "model": "yolov8-seg-onnx:rice_seg.onnx",
  "infer_ms": 319.0,
  "frame": {"w": 1280, "h": 720},
  "report": "画面中检出 1 处符合「稻瘟病」特征的区域……",
  "provider": "cloud",
  "degraded": false,
  "image": "<base64，带标注>",
  "image_raw": "<base64，原图>"
}
```

| 字段 | 说明 |
|---|---|
| `provider` | `cloud` 表示云端生成；`rule` 表示退到规则模板 |
| `degraded` | `provider != "cloud"` 时为 true |
| `image` / `image_raw` | 叠加标注版与原图，base64（不带 data URI 前缀） |

降级条件有两个：云端不可用；报告里出现具体用药剂量（整段作废，改用规则报告，同时记一条审计）。还没画面时返回 503。

### POST /live/chat

带当前检测上下文的流式问答，`text/event-stream`。

```json
{"message": "这个病要不要打药", "context": "稻瘟病 覆盖 4.1% 严重度轻"}
```

未传 `context` 时用 `summary`、`objects` 等字段自动拼。事件类型：

| event | data |
|---|---|
| `delta` | `{"t": "增量文本"}` |
| `replace` | `{"text": "整段替换文案"}`，命中用药剂量时下发 |
| `error` | `{"message": "...", "refused": true?}` |
| `done` | `{"sources": [...], "chars": 123}` |

命中提示词注入特征时不调模型，直接 `error` + `done`。

### POST /live/record

只落库，不跑模型。客户端已经有检测结果、只想存档时用。

```json
{"user": "农户A", "summary": {"label": "稻瘟病", "conf": 0.78, "advice": "……"}}
```

返回 `{"id": "...", "label": "稻瘟病", "confidence": 0.78}`。

### GET /live/history

Query 参数 `limit`（默认 20，夹在 1–100）、`user`（可选）。返回与 `/api/history` 同构的列表，
字段见上文「GET /api/history」。Flutter 客户端的历史页与详情页直接消费 `explanation`。

### GET /live/security

Flutter 客户端「安全中心」页的数据源。返回内容与 `/api/security/overview` 相同，
额外带 `runtime`：采集、推理与文本模型的运行态。
服务端配置了 `LIVE_TOKEN` 时，本接口要求口令（查询参数 `token` 或请求头 `X-Live-Token`），
没配则放行——与 `/live/stream`、`/live/ws` 同一套规则。

`runtime` 字段：

| 字段 | 说明 |
|---|---|
| `liveToken` | 服务端是否启用了访问口令 |
| `running` / `errors` / `openError` | 采集线程状态、累计错误数、相机启动失败原因 |
| `streamBackend` / `segmenter` | 相机后端、推理模型标识 |
| `streamFps` / `inferFps` / `inferMs` / `sharpness` | 画面帧率、推理帧率、推理耗时中位数、清晰度 |
| `llmEnabled` / `llmModel` / `llmSource` / `llmLastError` | 文本模型是否接入、模型名、配置来源、最近一次调用失败原因 |

三层清单是静态策略说明；`auditLogs`、`stats`、`auditCounts` 来自 SQLite。
页面不提供任何本地开关，避免出现点下去什么都不做的「安全选项」。

客户端兼容：本接口返回 404（旧版服务端）时退回 `/api/security/overview`，
三层防护与审计日志仍可看，但没有 `runtime`，页面会显示一条说明并隐藏运行态区块。
部署新后端后自动切回本接口。

### 文本模型配置

| 方法 | 路径 | 作用 |
|---|---|---|
| GET | `/live/llm` | 当前配置（脱敏后的 Key）+ 内置预设列表 |
| POST | `/live/llm` | 保存并**立即生效**，不用重启服务 |
| POST | `/live/llm/test` | 用传入的配置试连通，不保存。可以先测再存 |
| DELETE | `/live/llm` | 删掉 `data/llm.json`，回落到环境变量 |

`POST /live/llm` 请求体：

```json
{
  "provider": "deepseek",
  "baseUrl": "https://api.deepseek.com/v1",
  "model": "deepseek-flash",
  "apiKey": "sk-...",
  "backupProvider": "deepseek",
  "backupBaseUrl": "https://api.deepseek.com/v1",
  "backupModel": "deepseek-v4-pro"
}
```

`apiKey` 留空表示沿用已存的值，不会被空串覆盖。配置写进 `data/llm.json`（权限 0600）。

`POST /live/llm/test` 返回 `{"ok": true, "latencyMs": 820, "reply": "pong", "detail": ""}`；失败时 `ok=false`，`detail` 给可读原因。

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

# 实时链路状态
curl -s http://127.0.0.1:8000/live/status | python3 -m json.tool

# 抓一帧看画面（overlay=0 取干净原图）
curl -s "http://127.0.0.1:8000/live/snapshot?overlay=1" -o /tmp/frame.jpg

# 快门分析，耗时 5–20 秒
curl -s -X POST -H "Content-Type: application/json" -d '{"user":"农户A"}' \
  http://127.0.0.1:8000/live/capture \
  | python3 -c "import json,sys;d=json.load(sys.stdin);print(d['label'],d['provider']);print(d['report'][:100])"

# 文本模型连通性（用已存配置）
curl -s -X POST -H "Content-Type: application/json" -d '{}' \
  http://127.0.0.1:8000/live/llm/test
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
| `config.py` | `live_conf` / `live_iou` / `live_imgsz` | 0.25 / 0.45 / 640 |
| `config.py` | `live_stream_fps` / `live_infer_fps` / `live_jpeg_quality` | 20 / 6 / 78 |
| `live/pipeline.py` | 清晰度计算间隔 / 取样区域 | 0.5 s / 中心 60% |
| `live/router.py` | 拍摄解读 `max_tokens` | 1600 |
| `live/router.py` | WS 轮询间隔 / 心跳间隔 | 0.12 s / 5 s |
| `live/router.py` | 推流空闲断开阈值 | 30 s |
| `services/llm.py` | 预算阶梯 | `[max_tokens, min(max_tokens×2.5, 2600)]` |
