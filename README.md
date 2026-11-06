# 稻安智医 · 项目说明书

> 基于多模态 AI 的水稻病虫害智能诊疗与安全防护系统
> 赛项：2026"一带一路"暨金砖国家技能发展与技术创新大赛 · AI+应用创新与安全设计赛项（BRICS2026-ST-143）
> 参赛组别：高职组 · 大湾区赛区　|　参赛编号：〔待报名后填写〕

---

## 一、这是什么

稻安智医是一套面向基层农技人员与种植户的**水稻病虫害辅助诊疗系统**。用户上传叶片照片或提出农业问题，系统给出病害类别、置信度、可追溯的解释与防治建议，并在数据、模型、应用三个维度内置安全防护措施。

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

1. 打开前端页面，上传一张水稻叶片照片（支持常见格式，单张 ≤ 限制大小）。
2. 系统返回：病害类别、置信度、文字解释、知识来源引用、风险提示。
3. 对结果有疑问时，可进入农业问答，用自然语言继续追问。
4. 历史记录页可回看本人过往诊断；管理员可在安全中心查看拦截与审计统计。

> 上传的图片在落盘前会剥离 EXIF（位置等元数据）；普通账户只能查看自己的历史。

---

## 四、系统架构

```
用户（农户 / 农技员）
   │ 上传图像 / 提出问题（HTTPS）
   ▼
前端（Vue 3 + Element Plus）
   ▼
后端（Python + FastAPI）
   ├─ 接入层：文件校验、EXIF 剥离、JWT 鉴权、限流
   ├─ 视觉层：病害分类（ResNet18 / MobileNetV3）→ 类别 + 置信度
   ├─ 认知层：LLM（Qwen / DeepSeek）+ FAISS 向量库 + RAG 检索
   ├─ 安全层：拒识判断、提示词注入防护、用药安全兜底、操作审计
   └─ 存储层：SQLite（诊断历史 + 安全审计日志）
   ▼
返回：类别 + 置信度 + 解释 + 知识来源引用 + 风险提示
```

诊疗链路：**图像识别 → 信息补充 → 知识检索 → 可信建议 → 安全校验 → 记录留存**。

---

## 五、功能模块

| 模块 | 输入 | 输出 | 技术实现 |
|---|---|---|---|
| 图像诊断 | 叶片图像 | 病害类别 + 置信度 + 解释 + 来源引用 | FastAPI → 视觉模型 → LLM+RAG |
| 农业问答 | 自然语言问题 | 带引用的答案 + 风险提示 | FAISS 检索 → LLM 生成 → 安全校验 |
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
DaoAn MedIntel/
├── README.md                      # 本说明书
├── main.py                        # 程序入口：装配后端 → 起服务 → 开窗口
├── docs/                          # 官方模板文档 + 技术报告（含补图）
├── ppt/                           # 路演 PPT（21 页）与逐页 DSL 源文件
├── src/                           # 前端源码（Vue 3 + Element Plus，可运行原型）
│   ├── views/                     # 页面：Home / Diagnosis / History / Security / About
│   ├── components/                # ImageUploader / CameraCapture / DiagnosisResult / ChatPanel
│   ├── api/                       # request(axios) + diagnosis/chat/history/security/camera（接口契约）
│   ├── mock/                      # 演示用假数据
│   ├── router/ styles/ main.js App.vue
├── backend/                       # Python 后端（FastAPI）：托管前端 + 提供 /api
│   ├── container.py               # 依赖容器：唯一决定各模块用哪个实现的地方
│   ├── build.py                   # create_app()：路由 + CORS + 静态托管 + SPA 回退
│   ├── api.py                     # 接口编排：诊断 / 摄像头 / 问答 / 历史 / 安全中心
│   ├── config.py                  # 配置（环境变量可覆盖）
│   ├── app.py                     # ASGI 入口（uvicorn backend.app:app 亦可）
│   ├── services/                  # 八个可替换模块
│   │   ├── vision.py              # 视觉分类调度（onnx / heuristic-v1 / mock）
│   │   ├── onnx_vision.py         # ONNX Runtime 推理（权重存在即启用）
│   │   ├── heuristic_vision.py    # 规则基线：ExG 分割 + 病斑着色 + 形态判别
│   │   ├── quality.py             # 画面质量闸：过小 / 过暗 / 过曝 / 非叶片 / 模糊
│   │   ├── camera.py              # 图像采集：picamera2 / rpicam 命令行 / 演示图（自动降级）
│   │   ├── knowledge.py           # 知识检索与答案组织（后续换向量检索）
│   │   ├── llm.py                 # 云端模型：主备降级 + 灰区 VLM 复核
│   │   ├── store.py               # SQLite：诊断记录 / 用户 / 审计日志
│   │   ├── guard.py               # 安全：上传校验 / EXIF 剥离 / 注入检测 / 拒识
│   │   └── auth.py                # JWT 签发校验 + 分档限流
│   └── requirements.txt           # fastapi / uvicorn / pywebview / onnxruntime / numpy<2 / pillow
├── scripts/                       # start.sh / launch.sh / selftest.py / focus_*.py
├── deploy/                        # systemd 单元 / env 模板 / 桌面图标
└── dist/                          # 前端构建产物（pnpm build 生成，树莓派只需它）
```

> 前端已实现为可运行原型，**默认走真实后端**（mock 由 `VITE_USE_MOCK=true` 可选启用）。后端八个模块已装配到位：视觉分类在无权重时走 `heuristic-v1` 规则基线（有 ONNX 权重则自动切换），摄像头支持 MIPI CSI-2 双目，知识问答为本地词面检索，云端模型主备降级与灰区复核已就绪（配 Key 才启用），数据层是真实 SQLite，安全层（上传校验 / EXIF 剥离 / 注入检测 / 低置信拒识 / JWT / 限流）都已实跑。29 项全链路自测在 macOS 与树莓派上均通过；**病害分类准确率类指标待深度模型接入后用独立测试集验证**，不在未验证时声称数字。

---

## 八、部署规划

- **前端**：开发机 `pnpm install && pnpm dev` 调试；生产用 `pnpm build` 产出 `dist/` 静态文件，由后端托管，树莓派无需 Node。
- **后端**：`pip install -r backend/requirements.txt && python main.py`（FastAPI，Python 3.11+；`--no-window` 用于无界面环境）。
- **模型与数据**：视觉分类权重（建议 ONNX/TFLite）、FAISS 向量库（本地病虫害知识）随源码准备；LLM 走云端 API（Qwen/DeepSeek），不在树莓派本地托管大模型。
- **离线演示**：演示环境优先使用本地知识库，避免联网依赖；准备好非水稻图拒识、提示词注入拦截、越权访问拒绝三个安全演示样例及其审计日志。

---

## 九、交付物清单

| 文件 | 说明 |
|---|---|
| `docs/附件3-项目作品说明文档.docx` | 官方作品说明书（7 章 + 附录） |
| `docs/附件2-安全架构专项设计说明书.docx` | 官方安全专项说明书（7 章 + 附录） |
| `docs/技术报告-稻安智医.docx` | 独立补充技术报告 |
| `ppt/稻安智医-路演PPT/稻安智医-路演PPT.pptx` | 路演 PPT(21 页) |
| `README.md` | 本说明书 |
| `src/`（前端原型） | Vue 3 + Element Plus 可运行前端，默认调真实后端 /api（mock 可选） |
| `backend/`（后端服务） | FastAPI + 八个可替换服务模块，托管 `dist/` 并提供 `/api/*`；接口契约见 `docs/api.md` |
| `scripts/start.sh` / `deploy/*.service` | 树莓派启动与开机自启 |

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

**运行架构**：`main.py` 装配八个后端模块（视觉 / 摄像头 / 质量 / 知识 / 云端模型 / 数据 / 安全 / 鉴权）并起 FastAPI，同一个进程同时托管前端 `dist/` 与 `/api/*`。访问 `http://<树莓派IP>:8000/` 就看到界面，不需要额外的 Nginx 或 Node 服务——"启动后端即拉起前端"。现场演示可在 Pi 上跑 `python main.py --kiosk`，直接进全屏窗口。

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

# 4. 先自检，逐项告诉你缺什么
python main.py --doctor

# 5A. 有桌面/触摸屏：开窗口（--kiosk 全屏）
python main.py --kiosk
# 5B. 无桌面（SSH / systemd）：只提供服务
python main.py --no-window
```

**5C. 桌面图标（现场演示用，双击即开）**

```bash
cd ~/DaoAn-MedIntel
cp deploy/daoan-medintel.desktop ~/Desktop/
chmod +x ~/Desktop/daoan-medintel.desktop
gio set ~/Desktop/daoan-medintel.desktop metadata::trusted true   # 部分桌面的"允许启动"标记
cp deploy/daoan-medintel.desktop ~/.local/share/applications/      # 顺带进应用菜单
```

图标走 `scripts/launch.sh`，行为分两种：后台已有服务在跑（systemd 常驻）就只开窗口接上去，不会起第二份后端撞 8000 端口；服务没跑就完整启动。启动日志在 `data/desktop.log`，出错会弹桌面通知。

`scripts/start.sh` 已封装 3–5 步：自动建 venv、装依赖，并**按有没有 `DISPLAY` 自动决定是否开窗口**（systemd 下自然落到无界面模式）。

**开机自启（systemd）**

```bash
sudo cp deploy/daoan-medintel.service /etc/systemd/system/
# 按需修改 service 文件里的 User 与 WorkingDirectory 为实际路径
sudo systemctl daemon-reload
sudo systemctl enable --now daoan-medintel
```

重启后自动拉起；查看日志：`journalctl -u daoan-medintel -f`。

### 树莓派上的已知取舍

- **窗口开不起来不会拖垮服务**。`detect_webview()` 会依次检查 `DISPLAY` / `gi` / `WebKit2`，任一缺失就退回系统浏览器；连浏览器都没有（纯 SSH）就只跑服务并打印访问地址。日志里能直接看到是哪一项不满足。
- **窗口模式下 `kill` 是硬终止**。pywebview 的原生事件循环占住主线程，Python 信号处理跑不了，所以这种模式不接管 SIGTERM（否则会挂到 systemd 的 TimeoutStopSec）。systemd 场景请用 `--no-window`，那边走的是完整优雅退出。
- **kiosk 全屏**：Bookworm 默认 Wayland（labwc），GTK 窗口全屏一般正常；若现场遇到全屏被窗口管理器抢焦点，退而用 `chromium-browser --kiosk http://127.0.0.1:8000/` 指向本机服务，效果一样。
- **摄像头打不开不会拖垮服务**：CSI 模组没接好、被别的进程占用、用户不在 video 组，都只会让「摄像头拍照」标签显示不可用并给出排查提示，上传诊断照常能用。先跑 `python main.py --shot t.jpg` 定位问题。
- **Linux 上窗口后端要显式指定 GTK**。pywebview 6.x 会按已装的绑定自选后端，这台机器上默认后端能 `create_window` 却不把窗口映射出去（`wmctrl -l` 里查不到，看起来像"点了没反应"）。`open_window()` 在 Linux 下固定 `webview.start(gui="gtk")`。
- **窗口尺寸跟着屏幕走**。设计尺寸 1280×880，但按主显示器留边后取小值；纯 SSH 无显示器时 X 只有 320×480 的虚拟屏，窗口怎么调都装不下界面，接上显示器再看。
- **视觉层的真实状态**：没有 `backend/models/rice_cls.onnx` 时走 `heuristic-v1`（颜色+形态基线，单帧 20–60ms），不是空壳：它真的算 ExG 分割、病斑占比、病斑尺度，结论可复算；但也没有深度模型的分辨力，置信度上限压到 0.85，特征不足时主动落灰区。`/api/health` 的 `vision` 与 `vision_note` 会如实标明当前用的是哪一层。

### 云端模型配置（Qwen / DeepSeek）

系统按「本地轻量 + 云端主力」分工。云端这一层默认关闭，配了 Key 才启用：

```bash
export LLM_API_KEY=sk-xxx            # 阿里云百炼，主力
export LLM_BACKUP_API_KEY=sk-xxx     # DeepSeek，备用，可不填
export VLM_API_KEY=sk-xxx            # 视觉复核，可不填
python main.py
```

或写进 `/etc/daoan-medintel.env`（模板见 `deploy/env.example`）。注意 `deploy/daoan-medintel.service` 里**没有** `EnvironmentFile`，需要手动加一行 `EnvironmentFile=-/etc/daoan-medintel.env`，否则 Key 读不到。完整变量清单见同一文件。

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
| [`docs/architecture.md`](docs/architecture.md) | 分层结构、依赖方向、诊断链路时序、扩展点 |
| [`docs/api.md`](docs/api.md) | 11 个 HTTP 接口的完整契约与错误码 |
| [`docs/deployment.md`](docs/deployment.md) | 开发机 / 树莓派 / systemd 部署与环境变量 |
| [`docs/model.md`](docs/model.md) | 模型分层、当前实现、训练与权重接入 |
| [`docs/testing.md`](docs/testing.md) | 29 项自测清单、判据阈值、真机实测数据 |
| [`docs/development.md`](docs/development.md) | 环境搭建、代码约定、提交规范 |
| [`docs/CHANGELOG.md`](docs/CHANGELOG.md) | 按时间记录变更 |
| [`TODO.md`](TODO.md) | 待办与已知缺口 |

---

## 十三、免责声明

- 本系统是辅助决策工具，不替代农技人员现场鉴定；用药建议请结合当地农技部门指导。
- 本文档中涉及准确率、Macro-F1 等**病害分类精度**指标的段落，在深度模型接入前不作声称。已实测且可复现的数字只有两类：链路的响应延迟（树莓派上传诊断 131ms、摄像头采集 485ms）与自测通过项（29/29），其余精度指标待独立测试集验证后回填。
- 参赛编号、部分账号信息待报名后填写，不预先编造。
