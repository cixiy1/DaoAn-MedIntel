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

## 二、分层与依赖方向

依赖只往下走，不出现反向引用：

```
        ┌──────────────────────────────────────┐
        │  src/  Vue3 + Element Plus（前端）     │
        └───────────────┬──────────────────────┘
                        │ HTTP /api/*
        ┌───────────────▼──────────────────────┐
        │  main.py       进程入口与生命周期       │
        │  backend/app.py  ASGI 入口（纯装配）    │
        └───────────────┬──────────────────────┘
        ┌───────────────▼──────────────────────┐
        │  backend/api.py     接口编排           │
        │  backend/container.py  实现选择         │
        └───────────────┬──────────────────────┘
        ┌───────────────▼──────────────────────┐
        │  backend/services/*   八个可替换模块    │
        └──────────────────────────────────────┘
```

`services/` 之间不互相调用。需要协作时由 `api.py` 串起来，比如诊断链路是「guard → quality → vision → llm.review → knowledge → store」，全部写在 `api.py` 的 `diagnose()` 里，一眼能看到顺序。

## 三、模块职责

| 模块 | 职责 | 可替换实现 |
|---|---|---|
| `services/vision.py` | 叶片病害分类 | `OnnxVision` / `HeuristicVision` / `MockVision` |
| `services/camera.py` | 图像采集 | `Picamera2Camera` / `CliCamera`（rpicam-still）/ `MockCamera`（演示图）/ `NullCamera` |
| `services/quality.py` | 画面可用性判定 | 规则实现（短边/暗/过曝/非叶片/模糊） |
| `services/knowledge.py` | 知识检索与答案组织 | 词面检索（后续可换向量） |
| `services/llm.py` | 云端生成 + 灰区视觉复核 | `ChainLLM`（主备降级）/ `NullLLM` |
| `services/store.py` | 数据持久化 | SQLite（三表） |
| `services/guard.py` | 上传校验、EXIF 剥离、注入检测、拒识阈值 | 规则实现 |
| `services/auth.py` | JWT 签发校验、限流 | 标准库实现 |

每个模块的文件头都写了「约定」：不碰文件校验、不写数据库、不做放行决定。这些属于其他层，越界会让责任变模糊。

## 四、诊断链路

两条入口，一条链路。上传和拍照没有分叉，拍照进来的图照样过四重校验、EXIF 剥离、拒识阈值、审计落库。

```
POST /api/diagnosis         上传
POST /api/camera/diagnose   拍照
        │
        ▼
  guard.inspect_upload      格式看文件头、大小、MIME 三重校验 → 剥 EXIF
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

## 五、目录结构

```
DaoAn-MedIntel/
├── main.py                     进程入口：装配 → 起服务 → 起前端 → 开窗口
├── backend/
│   ├── app.py                  ASGI 入口，挂路由与静态文件
│   ├── api.py                  接口编排（11 个路由）
│   ├── container.py            依赖容器，唯一决定实现的地方
│   ├── config.py               Settings dataclass + 环境变量覆盖
│   ├── build.py                create_app()：路由 + 静态托管 + SPA 回退
│   ├── requirements.txt        后端依赖
│   ├── models/                 视觉权重放这里（.gitignore 排除 .onnx）
│   └── services/               八个可替换模块
├── src/                        Vue3 前端源码
│   ├── api/                    接口封装（client.js / camera.js）
│   ├── components/             CameraCapture.vue 等
│   └── views/                  Diagnosis / Chat / History / Security
├── dist/                       前端构建产物（pnpm build 生成，不入库）
├── scripts/
│   ├── start.sh                建 venv、装依赖、按 DISPLAY 决定开不开窗口
│   ├── launch.sh               桌面图标入口，单实例锁
│   ├── selftest.py             29 项全链路自测
│   ├── focus_assist.py         分块锐度评分，判断合焦
│   └── focus_sweep.py          扫描焦平面
├── deploy/
│   ├── daoan-medintel.service  systemd 模板
│   ├── env.example             环境变量模板
│   ├── daoan-medintel.desktop  桌面图标
│   └── daoan-medintel.png      图标位图
├── docs/                       本文档目录 + 比赛 docx
└── data/                       运行期 SQLite（不入库）
```

## 六、为什么单进程

`dist/` 和 `/api/*` 由同一个 uvicorn 进程提供：

- 现场部署少一个组件，少一处能挂的地方
- 没有跨域，不用配 CORS
- 树莓派 8GB 上少一个 node 进程

代价是改前端要重新 `pnpm build`。开发时用 `main.py --dev` 走 vite 热更新，不受影响。

## 七、扩展点

### 换视觉模型

权重丢到 `backend/models/rice_cls.onnx`，重启即接管。标签顺序必须与 `vision.py` 的 `LABELS` 一致。详见 [model.md](model.md)。

### 换检索方式

`KnowledgeService` 只有 `retrieve()` 和 `compose()` 两个方法。换成 FAISS：

```python
class VectorKnowledge:
    def retrieve(self, query: str, k: int = 3) -> list[Doc]: ...
    def compose(self, question: str, docs, diagnosis=None) -> str: ...
```

在 `container.py` 的 `build_knowledge()` 里换掉返回值就行。

### 加接口

在 `api.py` 的 `create_router()` 内加一个 `@router.get(...)`。注意必须挂在 `router` 上——鉴权与限流是 router 级依赖，挂到 `app` 上会绕过全部安全检查。

### 换数据库

`Store` 的方法都是「传参 → 执行 → 返回 dict」，换成 PostgreSQL 只需重写这一个类。

## 八、已知的取舍

| 取舍 | 原因 | 代价 |
|---|---|---|
| 视觉层未接深度权重 | 无训练数据与算力 | 分类精度只到「粗分」水平，见 model.md |
| 知识检索用词面匹配 | 不引向量库，减少部署依赖 | 口语化提问命中率低 |
| 限流用进程内滑动窗口 | 单进程部署，够用 | 多worker 时失效，需换 Redis |
| 前端整体引入 Element Plus | 开发速度优先 | 主包 1.28MB，首屏偏慢 |
| 双目标定未做 | 当前只用单路 | 无法输出叶面积/株高等尺度量 |
