# 稻安智医 · 项目说明书

> 基于多模态 AI 的水稻病虫害智能诊疗与安全防护系统
> 赛项：2026"一带一路"暨金砖国家技能发展与技术创新大赛 · AI+应用创新与安全设计赛项（BRICS2026-ST-143）
> 参赛组别：本科组 · 大湾区赛区　|　参赛编号：〔待报名后填写〕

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
├── docs/                          # 官方模板文档 + 技术报告（含补图）
├── ppt/                           # 路演 PPT（21 页）与逐页 DSL 源文件
├── src/                           # 前端源码（Vue 3 + Element Plus，可运行原型）
│   ├── views/                     # 页面：Home / Diagnosis / History / Security / About
│   ├── components/                # ImageUploader / DiagnosisResult / ChatPanel
│   ├── api/                       # request(axios) + diagnosis/chat/history/security（含 TODO 后端契约）
│   ├── mock/                      # 演示用假数据
│   ├── router/ styles/ main.js App.vue
├── backend/                       # Python 后端（FastAPI）：托管前端 + 提供 /api
│   ├── app.py                     # 入口：静态托管(dist/) + SPA fallback + 接口（当前 mock）
│   ├── config.py                  # dist 路径 / host / port
│   └── requirements.txt           # fastapi / uvicorn / python-multipart
├── scripts/start.sh               # 建 venv、装依赖、拉起后端（即拉起前端）
├── deploy/daoan-medintel.service  # systemd 开机自启单元
└── dist/                          # 前端构建产物（pnpm build 生成，树莓派只需它）
```

> 前端已实现为可运行原型，**默认走真实后端**（mock 由 `VITE_USE_MOCK=true` 可选启用）；后端为可运行骨架，视觉分类 / LLM+RAG 当前以 mock 返回，便于在树莓派上无重模型端到端演示。接真实模型时改 `backend/app.py` 中的 `TODO(模型对接)`，前端零改动。运行与测试指标待源码与独立测试集验证后回填。

---

## 八、部署规划

- **前端**：开发机 `pnpm install && pnpm dev` 调试；生产用 `pnpm build` 产出 `dist/` 静态文件，由后端托管，树莓派无需 Node。
- **后端**：`pip install -r backend/requirements.txt && uvicorn backend.app:app`（FastAPI，Python 3.11+）。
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
| `backend/`（后端骨架） | FastAPI 后端，托管前端 dist/ + 提供 /api（当前 mock 返回） |
| `scripts/start.sh` / `deploy/*.service` | 树莓派启动与开机自启 |

---

## 前端原型（src/）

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

**对接后端（FastAPI）**

1. `pnpm build` 后由后端托管 `dist/`（见「树莓派部署」章节），前端默认即以真实 HTTP 调用 `src/api/*.js` 标注的接口：`/api/diagnosis`、`/api/chat`、`/api/history`、`/api/security/overview`。
2. 开发态已配置 Vite 代理（`/api` → `http://localhost:8000`）；后端独立部署时用 `.env` 的 `VITE_API_BASE` 改为后端地址。
3. 是否需要 mock 由环境变量决定：`VITE_USE_MOCK=true` 走前端内置假数据，未设置（默认）走真实后端。切换无需改代码。

> 后端、模型与数据（视觉分类 / LLM+RAG / SQLite）待实现，详见《安全架构专项设计说明书》与各技术文档。后端当前以 mock 返回，但前端到后端的 HTTP 链路是真实的。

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

## 树莓派部署（ARM64 Linux）

本机（Apple Silicon macOS，arm64）与树莓派 4/5（aarch64）**架构一致**，后端依赖可直接复用；前端在开发机构建后只部署 `dist/` 静态产物，**树莓派无需安装 Node**。

**运行架构**：启动 Python 后端（`uvicorn` 跑 FastAPI）即同时托管前端 `dist/` 与 `/api/*`。访问 `http://<树莓派IP>:8000/` 就看到界面，不需要额外的 Nginx 或 Node 服务——"启动后端即拉起前端"。

**部署步骤**

1. 开发机构建前端：`pnpm install && pnpm build`（生成 `dist/`）。
2. 把仓库拷到树莓派（或 `git clone`），确保 `dist/` 已就位。
3. 安装后端依赖（建议先建虚拟环境）：
   ```bash
   python3 -m venv .venv && source .venv/bin/activate
   pip install -r backend/requirements.txt
   ```
4. 启动：`scripts/start.sh`（自动建 venv、装依赖、拉起后端）。
5. 浏览器访问 `http://<树莓派IP>:8000/`。

**开机自启（systemd）**

```bash
sudo cp deploy/daoan-medintel.service /etc/systemd/system/
# 按需修改 service 文件里的 User 与 WorkingDirectory 为实际路径
sudo systemctl daemon-reload
sudo systemctl enable --now daoan-medintel
```

重启后自动拉起；查看日志：`journalctl -u daoan-medintel -f`。

**注意事项**

- 当前视觉分类 / LLM+RAG 均为 mock，目的是让整套系统在树莓派上无需重模型即可端到端演示。接真实模型时改 `backend/app.py` 里标注的 `TODO(模型对接)`，接口路径与返回结构不变，前端零改动。
- 真实模型建议：视觉推理用 **ONNX Runtime / TFLite**（体积小、启动快），LLM 走**云端 API（Qwen / DeepSeek）**；不要在树莓派本地托管大模型。
- 端口默认 `8000`；本机若该端口被占用，用 `PORT=8011 ./scripts/start.sh` 覆盖。
- Pi OS（Bookworm）自带 Python 3.11，`backend/requirements.txt` 已按此锁定范围。

---

## 十、免责声明

- 本系统是辅助决策工具，不替代农技人员现场鉴定；用药建议请结合当地农技部门指导。
- 本文档中涉及准确率、Macro-F1 等运行与测试指标的部分，均为**规划占位**，待 `src/` 源码实现与独立测试集验证后回填，不在未验证时声称高指标。
- 参赛编号、部分账号信息待报名后填写，不预先编造。
