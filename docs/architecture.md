# 架构设计

## 一、为什么这么分

单人项目最容易写成一个两千行的 `app.py`，加第二个模型时才发现改不动。这里按「变与不变」切：

- **不变**：HTTP 契约、数据库表、安全规则
- **常变**：视觉模型、检索方式、云端供应商、摄像头后端

所以每个可变部件都被抽成一个只有 1–2 个方法的接口，在 `container.py` 里选实现。接口层只认接口，不认具体类。

```python
# container.py 里唯一决定实现的地方
vision=build_vision(settings.model_path, settings.confidence_threshold, settings.vision_mode),
camera=build_camera(settings),
llm=build_llm(settings),
```

系统里有两条互不干扰的链路，分开装配：

- **离线诊断** `/api/*`：上传或拍一张，过质量校验、分类、云端解读，落库。
- **实时链路** `/live/*`：摄像头持续出流，前端看画面，按快门时定格当场分析。

两者共用 `vision`、`llm`、`knowledge`、`store` 这几个服务，但入口、并发模型、降级策略都不一样，所以没有强行合并成一条。

## 二、分层与依赖方向

依赖只往下走，不出现反向引用：

```
        ┌──────────────────────────────────────────────┐
        │  src/  Vue3（网页控制台）   mobile/  Flutter（现场端）│
        └───────────────┬──────────────────────────────┘
                        │ HTTP /api/*、/live/*（MJPEG + WS + SSE）
        ┌───────────────▼──────────────────────────────┐
        │  main.py       进程入口与生命周期               │
        │  backend/app.py  ASGI 入口（纯装配）            │
        └───────────────┬──────────────────────────────┘
        ┌───────────────▼──────────────────────────────┐
        │  backend/api.py   离线接口编排（11 个路由）      │
        │  backend/live/    实时链路（采集 / 分割 / 推流）  │
        │  backend/container.py  实现选择                 │
        └───────────────┬──────────────────────────────┘
        ┌───────────────▼──────────────────────────────┐
        │  backend/services/*   可替换模块                │
        └──────────────────────────────────────────────┘
```

`services/` 之间不互相调用。需要协作时由上层串起来，比如诊断链路是「guard → quality → vision → llm.review → knowledge → store」，全部写在 `api.py` 的 `diagnose()` 里，一眼能看到顺序。

`live/` 是独立包，但同样只依赖 `services/` 的接口，不反向引用 `api.py`。

## 三、模块职责

| 模块 | 职责 | 可替换实现 |
|---|---|---|
| `services/vision.py` | 病叶分类（离线单图） | `OnnxVision` / `HeuristicVision` / `MockVision` |
| `services/camera.py` | 单张拍照 | `Picamera2Camera` / `CliCamera`（rpicam-still）/ `MockCamera` / `NullCamera` |
| `services/quality.py` | 画面可用性判定 | 规则（短边/暗/过曝/非叶片/模糊） |
| `services/knowledge.py` | 知识检索与答案组织 | 词面检索 |
| `services/llm.py` | 云端生成 + 灰区复核 | `ChainLLM`（主备降级）/ `NullLLM` |
| `services/llm_profile.py` | 模型配置读写（`data/llm.json`，0600） | 文件实现 |
| `services/llm_runtime.py` | 配置热替换、连通性探测 | 内存实现 |
| `services/store.py` | 数据持久化 | SQLite（三表） |
| `services/guard.py` | 上传校验、EXIF 剥离、注入检测、拒识阈值 | 规则 |
| `services/auth.py` | JWT 签发校验、限流 | 标准库 |
| `live/camera_stream.py` | 连续取帧 | `PiCameraStream` / `CliStream` / `MockStream` |
| `live/segmenter.py` | 实例分割与后处理 | `OnnxSegmenter` / `UltralyticsSegmenter` / `MockSegmenter` |
| `live/pipeline.py` | 采集线程 + 推理线程 + 状态统计 | 单实现 |
| `live/labels.py` | 类别名、性质、防治建议 | 数据表 |

每个模块的文件头都写了「约定」：不碰文件校验、不写数据库、不做放行决定。这些属于其他层，越界会让责任变模糊。

## 四、离线诊断链路

两条入口，一条链路。上传和拍照没有分叉，拍照进来的图照样过四重校验、EXIF 剥离、拒识阈值、审计落库。

```
POST /api/diagnosis         上传
POST /api/camera/diagnose   拍照
        │
        ▼
  guard.inspect_upload      扩展名 / MIME / 文件头 / 体积四重校验 → 剥 EXIF
        │ 失败 → 400，记「上传拦截」
        ▼
  quality.check             短边 / 亮度 / 高光占比 / 叶片占比 / 拉普拉斯方差
        │ 失败 → 400，记「质量拦截」
        ▼
  vision.predict            分类 + 置信度
        │
        ▼
  confidence < 阈值 ?  ──是──▶ 拒识：不给病名，给重拍建议，记「拒识」
        │否
        ▼
  0.40 ≤ confidence < 0.60 ?  ──是──▶ llm.review 云端 VLM 复核
        │否                              │ 改判 → 记「云端复核/改判」
        ▼                                ▼
  knowledge.retrieve(category)      （回到主流程）
        │
        ▼
  llm.complete ──失败/含用量──▶ knowledge.compose 模板兜底
        │
        ▼
  store.add_diagnosis + add_audit
        │
        ▼
  返回 JSON（含 visionModel / llm.provider / review / quality 指标）
```

### 为什么拒识排在复核前面

置信度低于阈值时不给病名。这时候送上云端也是浪费——样本本身就不合格，VLM 大概率也只能猜。先让用户重拍，比给一个错答案好。

### 为什么灰区要单设一段

`0.40–0.60` 这段是「有倾向但不确定」。全量送云端太贵（每张 2–3 秒、两三分钱），完全不送又浪费 VLM 的能力。只在这一段触发，成本可控。

### 降级不静默

云端不可用、输出含用量、复核与本地结论不一致，全部在响应里标出来（`llm.degraded`、`llm.note`、`review.agreed`）。用户和评委都该知道这句话是谁说的。

## 五、实时链路

### 5.1 两个线程，不是一个

`LivePipeline` 起两个线程，职责分开：

```
采集线程 _capture_loop          推理线程 _infer_loop
  按 stream_fps 节流（默认 20）     按 infer_fps 节流（默认 6，Pi 上实际 3）
  read() 取帧                      只取最新一帧，不排队
  编 JPEG                          segmenter.infer()
  seq += 1，notify_all            结果写 _result
  每 0.5s 算一次 sharpness
```

这样分的原因：编码和推理的耗时差一个数量级。Pi 5 上编一张 720p JPEG 约几毫秒，跑一次分割约 300 ms。放同一个线程里，画面就跟着推理节奏卡到 3 fps。分开以后画面维持 19–20 fps，推理自己慢不影响看。

推理线程「只吃最新帧、不排队」是有意的：田间画面变化快，积压的旧帧没有价值，处理它只会让延迟越滚越大。

### 5.2 推流用 MJPEG，结果走 WebSocket

- `GET /live/stream` 用 `multipart/x-mixed-replace` 持续推 JPEG。浏览器和 Flutter 的 `Image` 都能直接吃这种流，不需要额外的解码库。
- `WS /live/ws` 推结构化结果（实例框、掩膜多边形、置信度、严重度）。每 0.12 秒查一次 `seq`，变了就发；不变则每 5 秒发一个心跳，客户端据此判断连接是否还活着。

画面和结果分开走，是因为两者的更新频率差三倍，混在一个通道里会让结果被画面拖着走。

### 5.3 分割后处理：掩膜必须先按框裁剪

YOLOv8-seg 的 ONNX 输出里，掩膜是 32×32 的低分辨率原型，要乘系数、上采样回原图尺寸再取阈值。这一步有个坑：

如果直接在全图原型上取阈值，一个小框也会报出接近 100% 的画面覆盖率——实际是一个斑点，报告却说整片叶子都病了。正确做法是**先在原型坐标系里按 bbox 裁出子区域，再双线性放大贴回原图**。改完之后掩膜面积与框面积之比落在 0.29–1.00 的合理区间。

### 5.4 输入尺寸固定 640

导出的 ONNX 是固定输入，`LIVE_IMGSZ` 改成 480 会直接报 `Got invalid dimensions ... Expected 640`。想在 Pi 上降分辨率提速，只能在训练侧重导出动态轴，改配置没用。这条写进配置项的注释里，避免下次又试一遍。

### 5.5 onnxruntime 线程要封顶

默认的 intra-op 线程数在 Pi 5 上会让 ORT 自旋吃满 CPU：实测 474% CPU、单帧 600 ms。封顶到 4 线程并关掉 intra/inter 自旋（`ORT_DISABLE_SPINNING`）后，单帧 26–39 ms（Mac 实测），Pi 上稳定在 295–350 ms。

### 5.6 快门的处理顺序

客户端按下快门后先跳转到等待页，再发 `POST /live/capture`。服务端这一步做四件事：

1. 定格当前帧，连同已有推理结果一起取出；
2. 用 `label + 症状 防治` 检索知识库；
3. 把检出明细（类别性质、置信度、覆盖率、严重度、各处分部位置）拼成上下文，交云端生成完整报告；
4. 云端失败或报告里出现具体用量，退到规则模板报告，`degraded=true`。

图片以 base64 随响应回传（叠加版 + 原图各一份），不另开取图接口——存档只在这一次请求里有意义，走 URL 还得管缓存与过期。

## 六、客户端

`mobile/` 是 Flutter 应用，一套代码出 Web / macOS / Android / iOS / Linux(arm64)。七个页面：首页、扫描（实时画面）、详细分析（三种状态：等结果 / 有结果 / 失败重试）、对话、历史（列表 + 详情）、设置、安全中心。

设置页只管配置：设备地址、访问口令、文本模型、运行状态。安全中心是独立页面，数据来自 `/live/security`，展示三层防护清单、审计日志与链路运行态；两页不共用同一份数据源，也不在安全中心放本地假开关。历史页的列表可按操作人筛选，详情页读 `explanation` 显示落库时的结论全文——`diagnoses` 表不存原图，所以详情页没有照片预览。

连接地址优先级：`--dart-define=API_BASE_URL` > `Uri.base.host`（Web 端从页面地址推导）> `127.0.0.1:8000`。现场用手机时，页面托管在哪台机器上就把地址指到哪台；后端在树莓派，就必须用编译期变量覆盖。

## 七、目录结构

```
DaoAn-MedIntel/
├── main.py                     进程入口：装配 → 起服务 → 起前端 → 开窗口
├── backend/
│   ├── app.py                  ASGI 入口
│   ├── api.py                  离线接口编排（11 个路由）
│   ├── build.py                create_app()：路由 + CORS + 静态托管 + SPA 回退
│   ├── container.py            依赖容器，唯一决定实现的地方
│   ├── config.py               Settings dataclass + 环境变量覆盖
│   ├── live/                   实时链路
│   │   ├── router.py           /live/* 路由（14 个端点）
│   │   ├── pipeline.py         采集线程 + 推理线程 + 状态
│   │   ├── camera_stream.py    连续取帧（picamera2 / 命令行 / 演示图）
│   │   ├── segmenter.py        实例分割与掩膜后处理
│   │   └── labels.py           类别表与防治建议
│   ├── models/                 权重（.onnx 被 .gitignore 排除，json 入库）
│   └── services/               可替换模块
├── mobile/                     Flutter 客户端
│   ├── lib/pages/              首页 / 扫描 / 详情 / 对话 / 历史 / 设置 / 安全中心
│   ├── linux/                  GTK 桌面壳，全屏无标题栏，320x480 适配
│   ├── lib/services/           API、MJPEG、WS、SSE 封装
│   ├── lib/state/app_state.dart 全局状态与地址推导
│   └── test/                   六个测试文件，19 个用例
├── src/                        Vue3 网页控制台源码
├── dist/                       网页构建产物（pnpm build 生成，不入库）
├── scripts/
│   ├── fetch_dataset.py        Roboflow 数据集下载与目录整理
│   ├── train_seg.py            YOLOv8n-seg 训练 + 导出 ONNX 与类别元数据
│   ├── start.sh / launch.sh    开发与桌面入口
│   ├── selftest.py             全链路自测
│   └── focus_assist.py         对焦辅助（分块锐度评分）
├── deploy/
│   ├── daoan-medintel.service  主程序 systemd
│   ├── yukiho-wifi.service     无线守护 systemd
│   ├── yukiho-wifi.sh          掉线循环重连脚本
│   ├── env.example             环境变量模板
│   └── daoan-medintel.desktop  桌面图标
├── docs/                       工程文档 + 比赛 docx
└── data/                       运行期 SQLite、模型配置（不入库）
```

## 八、单进程与跨源

`dist/` 和 `/api/*` 由同一个 uvicorn 进程提供。网页控制台同源，不需要 CORS；但 Flutter 客户端是独立应用（Web 版还托管在另一台机器上），必须跨源访问，所以 `build.py` 里配了 CORS。

放行规则是正则匹配私网三段：`10/8`、`192.168/16`、`172.16/12`，加上 `localhost`。只放行 localhost 的话，手机用局域网 IP 打开客户端会全部被拦掉，而现象是「curl 正常、页面连不上」，很容易误判成后端挂了。

单进程的代价是改前端要重新 `pnpm build`；开发时用 `main.py --dev` 走 vite 热更新，不受影响。

## 九、扩展点

### 换分割模型

把权重丢到 `backend/models/`，设 `LIVE_MODEL_PATH`，重启生效。`.pt` 走 ultralytics，`.onnx` 走 onnxruntime。类别顺序必须与 `live/labels.py` 一致。详见 [model.md](model.md)。

### 换文本模型

不用改代码也不用重启：`POST /live/llm` 提交新配置，`llm_runtime` 就地热替换。也可以在设置页填。配置落在 `data/llm.json`（0600）。

### 换检索方式

`KnowledgeService` 只有 `retrieve()` 和 `compose()` 两个方法。换成 FAISS：

```python
class VectorKnowledge:
    def retrieve(self, query: str, k: int = 3) -> list[Doc]: ...
    def compose(self, question: str, docs, diagnosis=None) -> str: ...
```

在 `build_knowledge()` 里换掉返回值就行。

### 加接口

离线接口挂在 `api.py` 的 `router` 上，实时接口挂在 `live/router.py` 的 `router` 上。必须挂 `router` 不挂 `app`——鉴权与限流是 router 级依赖，挂到 `app` 上会绕过全部安全检查。

### 换数据库

`Store` 的方法都是「传参 → 执行 → 返回 dict」，换成 PostgreSQL 只需重写这一个类。

## 十、已知的取舍

| 取舍 | 原因 | 代价 |
|---|---|---|
| 树莓派上用 CPU 推理 | 没有加速棒，也不想引额外硬件 | 单帧 295–350 ms，实时链路约 3 fps |
| ONNX 固定 640 输入 | 导出时没开动态轴 | 分辨率不能按机器能力调，弱机器只能牺牲帧率 |
| 知识检索用词面匹配 | 不引向量库，减少部署依赖 | 口语化提问命中率低 |
| 限流用进程内滑动窗口 | 单进程部署，够用 | 多 worker 时失效，需换 Redis |
| IMX219 固定焦距 | 采购的是标准模组，无对焦马达 | 目标必须距镜头 30–50 cm，靠拧镜筒调焦 |
| 网页控制台整体引入 Element Plus | 开发速度优先 | 主包 1.28MB，首屏偏慢 |
| 双目标定未做 | 当前只用单路 | 无法输出叶面积/株高等尺度量 |
