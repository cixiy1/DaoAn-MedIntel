# 稻安智医 · 项目说明书

> 基于多模态 AI 的水稻病虫害智能诊疗与安全防护系统
> 赛项：2026"一带一路"暨金砖国家技能发展与技术创新大赛 · AI+应用创新与安全设计赛项（BRICS2026-ST-143）
> 参赛组别：高职组 · 大湾区赛区　|　参赛编号：**A-204**

---

## 一、这是什么

稻安智医是一套面向基层农技人员与种植户的**水稻病虫害辅助诊疗系统**。两种用法：

- **实时模式**：手机对准叶片，画面实时回传，病斑在画面上被框出并标出类别与置信度；按下快门，当场生成一段带防治建议的解读。
- **上传模式**：传一张照片或直接在网页/客户端提问，系统给出病害类别、置信度、可追溯的解释与知识来源。

采集端是树莓派 + 摄像头，推理在本机（不依赖网络），文字解读走云端大模型，断网时自动退出到本地规则模板。数据、模型、应用三个维度都内置了安全防护。

**定位说明**：本系统是辅助决策工具，**不替代**农技人员的现场鉴定。涉及用药时，建议结合当地农技部门指导执行。

---

## 二、赛题与评分

线上选拔赛作品 = 演示视频（16:9，≤100MB，≤10 分钟）+ 本 PPT + 程序源码 + 作品说明书。决赛为 10 分钟路演 + 5 分钟问答，赛前一周提交源码做安全扫描。

| 考核维度 | 权重 | 本项目的对应落点 |
|---|---|---|
| 场景功能完备性 | 30% | 诊断 / 问答 / 历史 / 安全中心四大模块 |
| 安全防护水平 | 25% | 数据·模型·应用三层，攻击→防护→证据闭环 |
| AI 模型优化设计 | 20% | 视觉分类 + 大模型 + RAG 协同 |
| 展演水平 | 15% | 主链路演示 + 安全演示 |
| 创新设计水平 | 10% | 可信诊疗闭环、安全可验证化、轻量可部署 |

**关键节点**：报名 2026-10-31 24:00 前；作品上传 2026-11-01 至 11-07；上传地址 https://st143.xqcr.cn/。

---

## 三、怎么用（使用流程）

**实时模式**（现场）

1. 手机打开客户端，连到树莓派的地址，扫描页出现实时画面。
2. 画面上实时浮现病斑的框与掩膜，底部显示类别、置信度、覆盖面积、严重度。
3. 对好焦、对准病斑后按快门，页面跳到等待页，云端生成解读后回到详细分析页。
4. 详细分析页可以看叠加标注图、原图、报告正文、知识来源，也可以直接追问。

**上传模式**（网页 / 历史）

1. 打开前端页面，上传一张水稻叶片照片（支持常见格式，单张 ≤ 限制大小）。
2. 系统返回：病害类别、置信度、文字解释、知识来源引用、风险提示。
3. 对结果有疑问时，可进入农业问答，用自然语言继续追问。
4. 历史记录页可回看本人过往诊断；管理员可在安全中心查看拦截与审计统计。

> 上传的图片在落盘前会剥离 EXIF（位置等元数据）；普通账户只能查看自己的历史。

---

## 四、系统架构

系统有两条链路，共用一个进程、一套服务：

```
用户（农户 / 农技员）
   │
   ├── 实时：手机/平板客户端（Flutter，Web·iOS·Android·macOS）
   │        │ MJPEG 看画面 + WebSocket 收结果 + HTTP 按快门
   │        ▼
   └── 上传：网页控制台（Vue 3 + Element Plus）
            │ HTTP
            ▼
后端（Python + FastAPI，单进程）
   ├─ 实时链路 /live    采集线程（20 fps 推流） + 推理线程（3 fps 分割）
   ├─ 视觉层             YOLOv8n-seg 实例分割（ONNX，本机 CPU）
   ├─ 接入层             文件校验、EXIF 剥离、JWT 鉴权、限流、CORS
   ├─ 认知层             云端文本模型（DeepSeek，主备降级）+ 本地知识库检索
   ├─ 安全层             拒识判断、提示词注入防护、用药安全兜底、操作审计
   └─ 存储层             SQLite（诊断历史 + 安全审计日志）
            ▼
返回：类别 + 置信度 + 病斑位置与覆盖面积 + 解释 + 知识来源引用 + 风险提示
```

诊疗链路：**图像采集 → 病斑分割 → 知识检索 → 可信建议 → 安全校验 → 记录留存**。

实时与上传的区别只在入口：上传模式先过质量闸（过小/过暗/过曝/非叶片/模糊），实时模式靠人眼看画面自己判断，按下快门时那一帧才落库。

---

## 五、功能模块

| 模块 | 输入 | 输出 | 技术实现 |
|---|---|---|---|
| 实时扫描 | 摄像头连续画面 | 19–20 fps 画面 + 病斑框/掩膜 + 类别与覆盖率 | MJPEG 推流 + YOLOv8n-seg 分割 + WebSocket 推结果 |
| 快门分析 | 定格的那一帧 | 标注图 + 原图 + 完整报告 + 知识引用 | 定格 → 知识检索 → 云端生成 → 落库 |
| 图像诊断 | 叶片图像 | 病害类别 + 置信度 + 解释 + 来源引用 | 质量闸 → 视觉模型 → 文本模型 + 本地知识库 |
| 农业问答 | 自然语言问题 | 带引用的答案 + 风险提示 | 词面检索 → 云端生成（SSE 流式）→ 安全校验 |
| 设备连接 | 服务器地址与口令 | 连通状态、模型与摄像头信息 | `/live/status` 轮询 + 文本模型热配置 |
| 诊断历史 | 用户身份 | 本人历史（权限隔离） | SQLite 查询 + RBAC 过滤 |
| 安全中心 | 管理员 | 攻击拦截日志、审计证据 | 审计日志聚合 + 可视化 |

---

## 六、三层安全防护

每个维度均按"攻击输入 → 防护动作 → 系统响应 → 审计证据"闭环设计，不做纯架构图式说明。

- **数据安全**：上传即剥离 EXIF 防位置泄露；日志脱敏；账户间历史隔离。
- **模型安全**：模糊 / 非水稻图低置信度拒识；提示词注入防护；用药安全规则兜底，禁止凭空编用药信息。
- **应用安全**：文件扩展名 + MIME + 大小三重校验并隔离存储；JWT + RBAC；操作全量审计。

---

## 七、目录结构

```
DaoAn-MedIntel/
├── README.md                      # 本说明书
├── main.py                        # 程序入口：装配后端 → 起服务 → 开窗口
├── docs/                          # 官方模板文档 + 技术报告 + 工程文档
├── ppt/                           # 路演 PPT（21 页）与逐页 DSL 源文件
├── mobile/                        # Flutter 客户端（现场端）
│   ├── lib/pages/                 # 首页 / 扫描 / 详细分析 / 对话 / 历史 / 设置
│   ├── lib/services/              # API、MJPEG、WebSocket、SSE 封装
│   ├── lib/state/app_state.dart   # 全局状态与地址推导
│   └── test/                      # 11 个 widget/单元测试
├── src/                           # 网页控制台（Vue 3 + Element Plus）
│   ├── views/                     # 页面：Home / Diagnosis / History / Security / About
│   ├── components/                # ImageUploader / CameraCapture / DiagnosisResult / ChatPanel
│   └── api/ mock/ router/ styles/
├── backend/                       # Python 后端（FastAPI）：托管前端 + 提供 /api 与 /live
│   ├── container.py               # 依赖容器：唯一决定各模块用哪个实现的地方
│   ├── build.py                   # create_app()：路由 + CORS + 静态托管 + SPA 回退
│   ├── api.py                     # 离线接口编排：诊断 / 摄像头 / 问答 / 历史 / 安全中心
│   ├── live/                      # 实时链路
│   │   ├── router.py              # /live/* 14 个端点
│   │   ├── pipeline.py            # 采集线程 + 推理线程 + 状态统计
│   │   ├── camera_stream.py       # 连续取帧（picamera2 / 命令行 / 演示图）
│   │   ├── segmenter.py           # YOLOv8-seg 推理与掩膜后处理
│   │   └── labels.py              # 类别中文名、性质、防治建议
│   ├── models/                    # rice_seg.onnx（13MB，不入库）+ rice_seg.json
│   ├── config.py                  # 配置（环境变量可覆盖）
│   └── services/                  # 可替换模块
│       ├── vision.py              # 离线分类调度（onnx / heuristic-v1 / mock）
│       ├── heuristic_vision.py    # 规则基线：ExG 分割 + 病斑着色 + 形态判别
│       ├── quality.py             # 画面质量闸：过小 / 过暗 / 过曝 / 非叶片 / 模糊
│       ├── camera.py              # 单张拍照（picamera2 / rpicam / 演示图）
│       ├── knowledge.py           # 知识检索与答案组织
│       ├── llm.py                 # 云端模型：主备降级 + 预算阶梯
│       ├── llm_profile.py         # 文本模型配置读写（data/llm.json）
│       ├── llm_runtime.py         # 配置热替换与连通性探测
│       ├── store.py               # SQLite：诊断记录 / 用户 / 审计日志
│       ├── guard.py               # 安全：上传校验 / EXIF 剥离 / 注入检测
│       └── auth.py                # JWT 签发校验 + 分档限流
├── scripts/                       # fetch_dataset / train_seg / selftest / focus_* / start.sh
├── deploy/                        # 两个 systemd 单元 + env 模板 + 桌面图标
└── dist/                          # 网页构建产物（pnpm build 生成）
```

> **当前实现状态**：实时链路已在树莓派 5 上跑通——720p 推流 19.5 fps、分割推理 2.9–3.4 fps（单帧 295–350 ms）、快门到出报告 5.5 秒。分割模型在 4 类病害上训练 30 轮，验证集 Mask mAP50 **0.7732**、Box mAP50 **0.8250**，40 张抽检主类命中 37 张（92.5%）。上传链路仍是 `heuristic-v1` 规则基线（分割权重未接入分类链路），云端模型需配 Key 才启用，29 项自测与 19 项客户端测试在 macOS 与树莓派上均通过。

---

## 八、部署规划

| 部分 | 部署方式 |
|---|---|
| 采集与推理 | 树莓派 5（8GB）+ IMX219 摄像头，CPU 跑 YOLOv8n-seg ONNX |
| 后端 | 与采集同一台树莓派，FastAPI 单进程，systemd 常驻 |
| 网页控制台 | `pnpm build` 产出 `dist/`，由后端托管，树莓派无需 Node |
| 移动客户端 | Flutter 一套代码出 Android / iOS / Web / macOS，编译期指定后端地址 |
| 文本模型 | 云端 API（DeepSeek 主用，可配备用），不在树莓派本地跑大模型 |
| 数据 | SQLite 单文件，随机器走，无需额外数据库 |

- **后端**：`pip install -r backend/requirements.txt && python main.py`（Python 3.11+；`--no-window` 用于无界面环境）。
- **开机自启**：两个 systemd 单元——主程序 + 无线守护（掉线循环重连）。详见 `docs/deployment.md`。
- **模型分发**：`rice_seg.onnx` 13 MB 被 `.gitignore` 排除，需单独传；`rice_seg.json`（类别顺序）入库。
- **离线演示**：推理与知识库都在本机，断网只有文字解读会退到规则模板，画面与检测不受影响。准备好非水稻图拒识、提示词注入拦截、越权访问拒绝三个安全演示样例及其审计日志。

---

## 九、交付物清单

| 文件 | 说明 |
|---|---|
| `docs/附件3-项目作品说明文档.docx` | 官方作品说明书（**11-07 版，需按新架构重出**） |
| `docs/附件2-安全架构专项设计说明书.docx` | 官方安全专项说明书（同上） |
| `docs/技术报告-稻安智医.docx` | 独立补充技术报告（同上） |
| `ppt/稻安智医-路演PPT/稻安智医-路演PPT.pptx` | 路演 PPT(21 页) |
| `README.md` | 本说明书 |
| `mobile/`（客户端） | Flutter 现场端：实时画面、快门分析、问答、历史、设备设置 |
| `src/`（网页控制台） | Vue 3 + Element Plus，默认调真实后端 /api（mock 可选） |
| `backend/`（后端服务） | FastAPI + 可替换服务模块 + `/live` 实时链路；接口契约见 `docs/api.md` |
| `backend/models/rice_seg.onnx` | 分割权重（13 MB，需单独分发） |
| `scripts/train_seg.py` / `fetch_dataset.py` | 训练与数据集准备，可复现 |
| `deploy/*.service` / `deploy/yukiho-wifi.sh` | 开机自启与无线守护 |

---

## 十、程序入口与前端原型（src/）

基于 **Vue 3 + Element Plus + Vue Router + Vite** 实现，对应文档中的「用户交互」与五大功能模块。**默认走真实后端**（`/api/*` 由 FastAPI 响应）；仅在 `.env` 设 `VITE_USE_MOCK=true` 时才用 `src/mock` 兜底，便于不起后端时单独演示界面。

**目录结构**

- `src/views/`：`Home`(工作台) / `Diagnosis`(智能诊断) / `History`(诊断历史) / `Security`(安全中心) / `About`(项目介绍)
- `src/components/`：`ImageUploader` / `DiagnosisResult` / `ChatPanel`
- `src/api/`：`request`(axios 实例) + `diagnosis` / `chat` / `history` / `security`，每个文件含 `TODO(后端对接)` 标注的真实接口契约
- `src/mock/`：演示用假数据

**运行**

```bash
pnpm install
pnpm dev        # 默认 http://localhost:5173
pnpm build      # 产物输出到 dist/
```

**程序入口（main.py）**

一条命令拉起整套系统：装配后端模块 → 起 HTTP 服务 → 开窗口。

```bash
python main.py                 # 生产：托管 dist/ + 原生窗口（窗口不可用则退浏览器）
python main.py --dev           # 开发：自动起 vite 进程（热更新），窗口指向 5173
python main.py --no-window     # 无界面：systemd / 只提供后端服务
python main.py --kiosk         # 全屏窗口（现场演示、触摸屏）
python main.py --port 8011     # 换端口（8000 被占用时）
python main.py --doctor        # 环境自检：Python/位数/依赖/窗口/摄像头/目录/端口
python main.py --check         # 只装配并打印各模块实现，不起服务
python main.py --shot a.jpg    # 用 CSI 摄像头拍一张存盘后退出（验证硬件，--camera-index 选左右）
```

窗口关闭或 Ctrl+C 时，前端子进程与后端服务按序回收。窗口由 `pywebview` 提供（已在 `backend/requirements.txt` 里）；Linux 上需要 `python3-gi` + WebKit2，缺任何一项都不会崩——`detect_webview()` 会给出具体原因并退回系统浏览器。

> 带原生窗口时，主线程交给系统事件循环，进程收到 SIGTERM 会直接终止（不做优雅回收）；无界面模式（`--no-window`）下 SIGTERM 走正常退出流程，systemd 场景用这个。

**对接后端（FastAPI）**

1. `pnpm build` 后由后端托管 `dist/`（见「树莓派部署」章节），前端默认即以真实 HTTP 调用 `src/api/*.js` 标注的接口：`/api/diagnosis`、`/api/camera/*`、`/api/chat`、`/api/history`、`/api/security/overview`。
2. 开发态已配置 Vite 代理（`/api` → `http://localhost:8000`）；后端独立部署时用 `.env` 的 `VITE_API_BASE` 改为后端地址。
3. 是否需要 mock 由环境变量决定：`VITE_USE_MOCK=true` 走前端内置假数据，未设置（默认）走真实后端。切换无需改代码。

> 视觉分类在无权重时走 `heuristic-v1` 规则基线（放 ONNX 权重到 `backend/models/rice_cls.onnx` 即自动切换）；问答走本地知识库词面检索，配了云端 Key 则由主备链式降级生成；诊断记录与审计日志已落 SQLite（`data/daoan.db`）。剩余缺口见 TODO.md。

**摄像头采集（MIPI CSI-2 双目）**

树莓派加装双目工业摄像头模组后，诊断页多一个「摄像头拍照」标签：选左/右相机 → 拍照 → 自动走识别。拍照得到的图与上传照片走**同一条**链路（四重校验、EXIF 剥离、拒识阈值、审计落库），只是图像来源不同。

后端实现按优先级自动探测，三层都不满足时降级为演示图（界面明确提示"未检测到摄像头"，不伪装成真机）：

| 路径 | 依赖 | 双摄方式 |
|---|---|---|
| picamera2 | `apt install python3-picamera2` | `Picamera2(camera_num=0/1)` |
| rpicam-still | `apt install rpicam-apps`（老系统 libcamera-apps） | `--camera 0/1` |
| 演示图 | 无 | 返回内置示例图，`synthetic: true` |

```bash
# 不开界面，直接验证硬件能不能拍
python main.py --shot test0.jpg --camera-index 0   # 左目
python main.py --shot test1.jpg --camera-index 1   # 右目
```

相关环境变量：`CAMERA_MODE`（auto/picamera2/cli/mock/off）、`CAMERA_INDEX`（默认路）、`CAMERA_WIDTH/HEIGHT`（默认 1920x1080）、`CAMERA_BGR_SWAP`（画面红蓝反了才设 1）。

接口：`GET /api/camera/status`（枚举+能力）、`POST /api/camera/capture?camera=0`（返回 JPEG）、`POST /api/camera/diagnose`（拍照+诊断一次完成，方便脚本/GPIO 触发）。

**界面预览（效果图）**

> 以下为前端经真实后端（`FastAPI`）提供的实拍界面；访问 `/#/diagnosis?demo=1` 会自动加载示例图并向 `/api/diagnosis` 发起一次真实请求，便于答辩演示与截图。

**工作台（Home）** —— 六步智能诊疗链路总览与快捷入口

![工作台 Home](screenshots/home.png)

**智能诊断（Diagnosis）** —— 上传/预处理校验 → 诊断结果（类别 + 置信度仪表 + 解释 + 知识来源 + 风险提示）→ 农业问答 RAG

![智能诊断 Diagnosis](screenshots/diagnosis.png)

**诊断历史（History）** —— 按账户隔离的历史记录

![诊断历史 History](screenshots/history.png)

**安全中心（Security）** —— 数据/模型/应用三层「攻击→防护→响应→审计」闭环 + 审计日志

![安全中心 Security](screenshots/security.png)

**项目介绍（About）** —— 模块、创新点、技术栈与评分映射

![项目介绍 About](screenshots/about.png)

---

## 十一、树莓派部署（ARM64 Linux）

本机（Apple Silicon macOS，arm64）与树莓派 4/5（aarch64）**架构一致**，后端依赖可直接复用；前端在开发机构建后只部署 `dist/` 静态产物，**树莓派无需安装 Node**。

**运行架构**：`main.py` 装配后端模块并起 FastAPI，同一个进程同时托管前端 `dist/`、离线接口 `/api/*` 和实时链路 `/live/*`。访问 `http://<树莓派IP>:8000/` 就看到网页控制台，手机客户端连同一地址即可看实时画面——"启动后端即拉起全部服务"。现场演示可在 Pi 上跑 `python main.py --kiosk`，直接进全屏窗口。

实时链路的硬件路径：IMX219 → Picamera2（1280×720）→ 采集线程编 JPEG（约 19.5 fps）→ 推理线程跑 YOLOv8n-seg（约 3 fps，单帧 320 ms）→ MJPEG 推画面 + WebSocket 推结果。

### 前提条件（三个硬要求，缺一个都跑不起来）

| 要求 | 说明 |
|---|---|
| **64 位系统** | 必须是 Raspberry Pi OS **64-bit**（aarch64）。32 位 armhf 上 `onnxruntime` / `numpy` 没有轮子，装不上 |
| **Python ≥ 3.11** | Bookworm 自带 3.11 |
| **glibc ≥ 2.28** | Bookworm 2.36 / Bullseye 2.31，满足 `onnxruntime` 的 manylinux_2_28 轮子 |

### 部署步骤

```bash
# 1. 系统依赖（窗口的 GTK/WebKit 后端 + CSI 摄像头栈 + 中文字体）
sudo apt update
sudo apt install -y python3-venv python3-gi python3-gi-cairo \
                    gir1.2-gtk-3.0 gir1.2-webkit2-4.1 fonts-noto-cjk \
                    python3-picamera2 rpicam-apps
# 老系统（Bullseye）把 rpicam-apps 换成 libcamera-apps；只用命令行拍照可不装 python3-picamera2

# 1b. 把运行用户加进 video 组（CSI 摄像头访问权限），加完重新登录生效
sudo usermod -aG video $USER

# 2. 取代码与前端产物（dist/ 在开发机 pnpm build 后一起拷过来）
cd ~ && git clone <仓库地址> DaoAn-MedIntel && cd DaoAn-MedIntel

# 3. 建虚拟环境：必须带 --system-site-packages，否则 venv 里看不到系统的 gi
python3 -m venv --system-site-packages .venv && source .venv/bin/activate
pip install -r backend/requirements.txt
# picamera2 依赖的 simplejpeg 按 numpy 1.x ABI 编译，被顶到 2.x 会打崩摄像头
pip install "numpy>=1.26,<2"

# 4. 放模型（13 MB，不在 git 里，需单独传）
ls -lh backend/models/rice_seg.onnx backend/models/rice_seg.json

# 5. 写环境文件（Key、分辨率、白平衡都在这里）
sudo cp deploy/env.example /etc/daoan-medintel.env
sudo chmod 600 /etc/daoan-medintel.env
sudo nano /etc/daoan-medintel.env
#   至少改这几项：
#   LLM_API_KEY=sk-...
#   CAMERA_WIDTH=1280 / CAMERA_HEIGHT=720
#   CAMERA_BGR_SWAP=1        ← Pi 5 + PiSP 上红蓝通道通常反序
#   LIVE_MODEL_PATH=/home/<user>/DaoAn-MedIntel/backend/models/rice_seg.onnx

# 6. 先自检，逐项告诉你缺什么
python main.py --doctor

# 7A. 有桌面/触摸屏：开窗口（--kiosk 全屏）
python main.py --kiosk
# 7B. 无桌面（SSH / systemd）：只提供服务
python main.py --no-window
```

**7C. 桌面图标（现场演示用，双击即开）**
```bash
cd ~/DaoAn-MedIntel
cp deploy/daoan-medintel.desktop ~/Desktop/
chmod +x ~/Desktop/daoan-medintel.desktop
gio set ~/Desktop/daoan-medintel.desktop metadata::trusted true   # 部分桌面的"允许启动"标记
cp deploy/daoan-medintel.desktop ~/.local/share/applications/      # 顺带进应用菜单
```

图标走 `scripts/launch.sh`，行为分两种：后台已有服务在跑（systemd 常驻）就只开窗口接上去，不会起第二份后端撞 8000 端口；服务没跑就完整启动。启动日志在 `data/desktop.log`，出错会弹桌面通知。

`scripts/start.sh` 已封装 1–7 步：自动建 venv、装依赖，并**按有没有 `DISPLAY` 自动决定是否开窗口**（systemd 下自然落到无界面模式）。

**开机自启（两个 systemd 单元）**

```bash
sudo cp deploy/daoan-medintel.service deploy/yukiho-wifi.service /etc/systemd/system/
sudo install -m 755 deploy/yukiho-wifi.sh /usr/local/sbin/yukiho-wifi-connect.sh
# 按需修改主程序单元里的 User 与 WorkingDirectory 为实际路径
sudo systemctl daemon-reload
sudo systemctl enable --now yukiho-wifi daoan-medintel
```

| 单元 | 作用 |
|---|---|
| `yukiho-wifi` | 把无线关联到目标 SSID，掉线就循环重连，永不放弃 |
| `daoan-medintel` | 主程序（采集 + 推理 + HTTP），崩了 5 秒后自动拉起 |

重启后两个都会自己起来。查看日志：`journalctl -u daoan-medintel -f`、`journalctl -u yukiho-wifi -f`。

现场开机连不上 Wi-Fi 通常是两个原因叠在一起：同名 SSID 存了两份配置、优先级都是 0；以及开放网络的配置里残留了 `key-mgmt=wpa-psk` 却没有密码。处理办法写在 `docs/deployment.md`。

### 树莓派上的已知取舍

- **窗口开不起来不会拖垮服务**。`detect_webview()` 会依次检查 `DISPLAY` / `gi` / `WebKit2`，任一缺失就退回系统浏览器；连浏览器都没有（纯 SSH）就只跑服务并打印访问地址。日志里能直接看到是哪一项不满足。
- **窗口模式下 `kill` 是硬终止**。pywebview 的原生事件循环占住主线程，Python 信号处理跑不了，所以这种模式不接管 SIGTERM（否则会挂到 systemd 的 TimeoutStopSec）。systemd 场景请用 `--no-window`，那边走的是完整优雅退出。
- **kiosk 全屏**：Bookworm 默认 Wayland（labwc），GTK 窗口全屏一般正常；若现场遇到全屏被窗口管理器抢焦点，退而用 `chromium-browser --kiosk http://127.0.0.1:8000/` 指向本机服务，效果一样。
- **摄像头打不开不会拖垮服务**：CSI 模组没接好、被别的进程占用、用户不在 video 组，都只会让「摄像头拍照」标签显示不可用并给出排查提示，上传诊断照常能用。先跑 `python main.py --shot t.jpg` 定位问题。
- **Linux 上窗口后端要显式指定 GTK**。pywebview 6.x 会按已装的绑定自选后端，这台机器上默认后端能 `create_window` 却不把窗口映射出去（`wmctrl -l` 里查不到，看起来像"点了没反应"）。`open_window()` 在 Linux 下固定 `webview.start(gui="gtk")`。
- **窗口尺寸跟着屏幕走**。设计尺寸 1280×880，但按主显示器留边后取小值；纯 SSH 无显示器时 X 只有 320×480 的虚拟屏，窗口怎么调都装不下界面，接上显示器再看。
- **视觉层的真实状态**：离线链路没有 `backend/models/rice_cls.onnx` 时走 `heuristic-v1`（颜色+形态基线，单帧 20–60ms），不是空壳：它真的算 ExG 分割、病斑占比、病斑尺度，结论可复算；但也没有深度模型的分辨力，置信度上限压到 0.85，特征不足时主动落灰区。`/api/health` 的 `vision` 与 `vision_note` 会如实标明当前用的是哪一层。实时链路用的是另一套权重（`rice_seg.onnx`），两者互不影响。
- **实时推理只有 3 fps，这是硬件上限**。YOLOv8n-seg 在 Pi 5 四个 A76 核上单帧 295–350 ms。推流是 19–20 fps，画面流畅，但病斑框的更新是每秒三次。想提速只能在训练侧重导出动态轴模型把输入降到 416/480，改配置无效——当前 ONNX 是固定 640 输入，`LIVE_IMGSZ=480` 会直接报维度不匹配。
- **摄像头不能自动对焦**。IMX219 是固定焦距模组，没有 VCM 马达，`camera_controls` 里没有 `AfMode` 这类项。只能物理拧镜筒，目标距镜头 30–50 cm，用 `/live/status` 的 `sharpness` 找合焦点。叶子贴到镜头前必然是糊的，这不是模型问题。
- **红蓝通道可能反序**。Pi 5 的 PiSP 申请 `BGR888` 不报错但返回反序数组，表现为拍手发蓝紫、白纸发青。`CAMERA_BGR_SWAP=1` 修掉。判断时用已知中性色或肤色，不要用整帧均值——绿叶占满画面时结论会反过来。

### 云端模型配置（Qwen / DeepSeek）

系统按「本地轻量 + 云端主力」分工。云端这一层默认关闭，配了 Key 才启用：

```bash
export LLM_API_KEY=sk-xxx            # 阿里云百炼，主力
export LLM_BACKUP_API_KEY=sk-xxx     # DeepSeek，备用，可不填
export VLM_API_KEY=sk-xxx            # 视觉复核，可不填
python main.py
```

或写进 `/etc/daoan-medintel.env`（模板见 `deploy/env.example`）。注意 `deploy/daoan-medintel.service` 里**没有** `EnvironmentFile`，需要手动加一行 `EnvironmentFile=-/etc/daoan-medintel.env`，否则 Key 读不到。完整变量清单见同一文件。

也可以在手机端配：设置 → 文本模型，选预设（通义千问 / DeepSeek / Kimi）或填接口地址、模型名、Key，先「测试连接」确认通，再「保存并生效」。配置写入 `data/llm.json`（权限 0600），优先级高于环境变量，改完不用重启服务；点「清除」就回落到环境变量。

模型配置的写权限只开两种：服务端配了 `LIVE_TOKEN`（手机端在「访问口令」里填同一个值），或者请求来自树莓派本机。没配口令时同网段任何设备都改不了——能改 `base_url` 就能把已存的 Key 引到外部地址。

启用后的行为：

| 环节 | 行为 |
|---|---|
| 病害解释 / 问答 | 云端生成，两者共用同一套提示词（检索片段包裹为「资料」，不视为指令） |
| 低置信样本 | 置信度落在 `REVIEW_LOW`–`REVIEW_HIGH`（默认 0.40–0.60）时送 VLM 复核，结论不一致按云端改判并写审计 |
| 主供应商故障 | 自动切备用；全挂则回落本地知识库模板，响应 `llm.degraded=true` 并注明原因 |
| 输出含农药用量 | 整段弃用，换模板回答并记「用药兜底」审计 |

未配 Key 时行为与之前一致：问答走本地模板，诊断只做本地分类，响应里 `llm.provider=template`。

**注意事项**

- **视觉层当前是规则基线，不是深度模型**。没有 `backend/models/rice_cls.onnx` 时走 `heuristic-v1`：真的算 ExG 分割、病斑占比、病斑尺度，结论可复算，但它没学过任何一张病叶，阈值是手定的。把 ONNX 权重放到 `backend/models/rice_cls.onnx` 即自动启用真实推理（`onnxruntime` / `numpy` / `pillow` 已在依赖里）。切换实现只动 `backend/container.py`，接口层与前端零改动。训练与接入流程见 `docs/model.md`。
- 树莓派上不要托管参数量大的模型：实测 0.6B 的 Q4_K_M 量化版（约 400 MB）在 Pi 5 上能到 15–25 tok/s，这已经是可用的上限，再大就没法做交互。它只适合断网兜底，不承担防治建议生成。
- 端口默认 `8000`；被占用时用 `PORT=8011 ./scripts/start.sh` 覆盖，或 `python main.py --port 8011`。
- 数据落在 `data/daoan.db`（SQLite，WAL 模式），备份直接拷这个目录即可。

---

## 十二、工程文档

本文是给评审看的整体介绍。开发与运维细节在 `docs/` 下：

| 文档 | 内容 |
|---|---|
| [`docs/README.md`](docs/README.md) | 文档索引与一句话架构 |
| [`docs/architecture.md`](docs/architecture.md) | 分层、两条链路、线程模型、分割后处理、扩展点 |
| [`docs/api.md`](docs/api.md) | 11 个离线接口 + 14 个实时端点的契约与错误码 |
| [`docs/deployment.md`](docs/deployment.md) | 开发机 / 树莓派 / 客户端 / 双 systemd 服务 / 排错 |
| [`docs/model.md`](docs/model.md) | 分割模型训练与指标、后处理、离线分类、云端模型 |
| [`docs/testing.md`](docs/testing.md) | 29 项自测、实时链路验收、判据阈值、真机实测 |
| [`docs/development.md`](docs/development.md) | 环境搭建、代码约定、三端风格、提交规范 |
| [`docs/CHANGELOG.md`](docs/CHANGELOG.md) | 按时间记录变更 |
| [`mobile/README.md`](mobile/README.md) | 客户端构建、地址配置、页面结构 |
| [`TODO.md`](TODO.md) | 待办与已知缺口 |

---

## 十三、免责声明

- 本系统是辅助决策工具，不替代农技人员现场鉴定；用药建议请结合当地农技部门指导。
- 已实测且可复现的数字：分割模型验证集 Mask mAP50 **0.7732** / Box mAP50 **0.8250**（30 轮，最优第 24 轮）；40 张抽检主类命中 **92.5%**；树莓派上推流 **19.5 fps**、推理 **2.9–3.4 fps**（单帧 295–350 ms）、快门到出报告 **5.5 秒**；自测 **29/29**、客户端测试 **19/19**。
- **未测**：65 张独立测试集上的指标、多客户端并发表现、长时间运行的内存曲线。这些在文档里都标了「待测」，没有估算值。
- 离线分类链路仍用 `heuristic-v1` 规则基线，不对它声称准确率。
- 部分账号信息待报名后填写，不预先编造。
