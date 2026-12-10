
---

## 2026-12-02 · 树莓派 Flutter 原生展示端

- 桌面入口从 `scripts/launch.sh`（浏览器窗口）换成 Flutter Linux arm64 原生应用 `daoan_live`，`StartupWMClass` 改为 `com.daoan.daoan_live`。
- 新增 `deploy/daoan-kiosk-app.service`：随 `graphical.target` 自启，等后端就绪后全屏进首页；设 `zh_CN.UTF-8` 与 `XDG_RUNTIME_DIR`。
- 新增 `deploy/build_kiosk_pi.sh`：Pi 本机构建脚本，用清华镜像装 Flutter 3.47.7 与 arm64 engine。
- 修 320×480 三处适配：卡片宽度用外层真实可用宽度、Linux 主题指定 Noto Sans CJK SC、窄屏底部用户条只留设置图标。
- `home_page.dart` 的 `_CardGrid` 改为接收 `availableWidth`，不再读 `Column` 放松后的约束。

# 变更日志

按时间倒序。版本号暂未启用（比赛项目，未做正式发布），以日期分段。

---

## 2026-12-02 · 参赛编号 A-204 与交付材料刷新

- 参赛编号确定为 **A-204**。根 `README.md`、三份提交用 docx 的封面、`PACKAGE-README.txt` 全部换成正式编号
- `scripts/build_docs.py` 加 `ENTRY_NO = "A-204"` 与 `_fill_entry_no()`：重出附件2 / 附件3 时自动替换模板封面的占位符，不再手工改 docx
- 重出两份 docx 并校验：正文 0 缺失、配图 md5 与 `docs/assets/docx_figs` 一致、主图宽 14.00cm 不超页框
- 同步过时数字：实时端点 13 → 14、客户端测试 11 → 19，涉及根 README、`docs/README.md`、`docs/testing.md` 与两份 docx 的附录
- 重出源码包 `~/Downloads/DaoAn-MedIntel-src-20261202c.zip`（25.7 MB，311 文件）：`unzip -t` 无错、`sk-` 密钥零命中、解压后 selftest 29/29

`docs/_template/` 里两份模板仍保留 `〔待报名后填写〕`，是空版式，编号由生成脚本填入，不需要单独改。

---

## 2026-12-02 · 历史诊断与安全中心（客户端补正）

### 新增

- **安全中心独立页** `mobile/lib/pages/security_page.dart`：三层防护 9 条、审计日志、链路运行态、数据去向。数据来自新增的 `GET /live/security`
- **共用安全概览** `backend/services/security.py`：`/api/security/overview`（Web，JWT）与 `/live/security`（客户端，LIVE_TOKEN）读同一份清单与审计记录
- **历史详情页**：列表可按操作人筛选、按来源区分「定格分析 / 实时结论」，点开显示落库时的 `explanation` 全文
- **测试**：`test/history_security_test.dart`、`test/pages_test.dart`，Flutter 用例从 11 个增至 19 个

### 修复

- 历史页只有类别和置信度、条目点不开，看不到当时的报告 → 补详情页与结论全文
- `list_diagnoses` 没返回 `explanation` / `fileName` / `isUnknown` → 补齐字段
- `risk` 文案写反：正常记录一律标成「已提示复核」 → 正常记录改为「高于阈值 · 正常出具」，低置信为「低置信 · 建议复核」
- 首页「安全中心」卡片跳到「系统设置」，与底部设置入口打开同一页 → 改为独立页面；设置页的「数据与隐私」段换成跳转入口

### 变更

- macOS 客户端重新构建：`mobile/build/macos/Build/Products/Release/daoan_live.app`（45 MB），地址 `10.216.47.57:8000`

---

## 2026-12-02 · 实时链路、真实分割模型、Flutter 客户端、现场部署

这一版把「拍一张、传上去、等结果」补成「实时能看到画面，按快门当场出报告」。

### 新增

- **实时链路** `backend/live/`：12 个端点。MJPEG 推流 + WebSocket 推结果 + SSE 流式问答 + 快门分析。采集与推理分两个线程，画面 19.5 fps、推理 3 fps 并行不互拖
- **实例分割模型**：YOLOv8n-seg 训练 30 轮（4 类：稻瘟、白叶枯、胡麻斑、东格鲁），验证集 Mask mAP50 **0.7732**、Box mAP50 **0.8250**；导出固定 640 输入的 ONNX（13 MB）+ 类别元数据 JSON
- **训练与数据集脚本**：`scripts/train_seg.py`（含数据集体检、防睡眠、训练后自动导出）、`scripts/fetch_dataset.py`（Roboflow 下载与目录整理）
- **Flutter 客户端** `mobile/`：首页 / 扫描 / 详细分析 / 对话 / 历史 / 设置六页，一套代码出 Web、macOS、Android。`--dart-define=API_BASE_URL` 覆盖地址
- **文本模型热配置**：`POST /live/llm` 写完即生效，不用重启；`/live/llm/test` 可以先测再存；配置落 `data/llm.json`（0600）
- **无线守护服务** `yukiho-wifi.service`：掉线循环重连，开机自启
- **画面清晰度指标**：`/live/status` 的 `sharpness`，给手动对焦做实时反馈

### 修复

- **掩膜没按框裁剪**：小斑点报出 99.2% 的画面覆盖率。改为在原型坐标系里按 bbox 裁出子区域再放大贴回，掩膜/框比落回 0.29–1.00
- **onnxruntime 线程自旋**：默认设置吃掉 474% CPU、单帧 600 ms。封顶 4 线程并关掉 intra/inter 自旋后，单帧 26–39 ms
- **`infer_fps` 口径错**：用「样本数 ÷ 开机秒数」，队列有上限，跑二十分钟摊薄到 0.09。改成按时间跨度算
- **numpy 2.x 打崩摄像头**：`cv2` 导入失败、`picamera2` 报 `numpy.dtype size changed`，摄像头静默降级到命令行。降到 1.26.4
- **红蓝通道反序**：Pi 5 的 PiSP 申请 BGR888 返回反序数组，表现为拍手发蓝紫、白纸发青。之前一直当「色温不对」调白平衡，方向本身就错
- **CORS 只放行 localhost**：手机用局域网 IP 打开客户端全部被拦，而 curl 正常，容易误判成后端挂了。改为正则放行私网三段
- **客户端连到自己**：地址写死 `127.0.0.1`，手机打开连的是手机自己。改为从 `Uri.base.host` 推导 + 编译期变量覆盖
- **推理型模型正文为空**：`reasoning_content` 与正文共用 `max_tokens`，700 全部被推理吃光，每次拍照都静默降级成规则模板。加预算阶梯，拍摄起始预算提到 1600
- **开机连不上 Wi-Fi**：两份同名 SSID 配置优先级都是 0；其中一份是开放网络却残留 `key-mgmt=wpa-psk`。改优先级 + 删安全段

### 变更

- **摄像头默认 1280×720**：单帧 159 KB → 43 KB，客户端解码 CPU 从 41% 降到 11–17%，推理反而从 2.93 升到 3.35 fps
- **拍摄解读的 `degraded` 语义**：`provider != "cloud"` 即为降级，客户端据此显示「规则报告」
- **`/live/status` 增加字段**：`sharpness`、`stream.awb`、`llm`、`labels`

### 文档

- 重写 `architecture.md`（加实时链路分层、线程模型、分割后处理）、`model.md`（从分类改为分割为主）、`deployment.md`（双 systemd 服务、调色调焦、CORS 排查）
- `api.md` 补 13 个实时端点契约，标注 `/live` 鉴权现状与缺口
- `testing.md` 加实时链路手工验收清单与真机实测数据

---

## 2026-11-06 · 后端模块化、真机落地、文档补齐

### 新增

- **程序入口** `main.py`：装配模块 → 起 uvicorn → 起前端 → 开原生窗口。支持 `--dev` / `--no-window` / `--kiosk` / `--attach` / `--check` / `--doctor` / `--shot` / `--camera-index`
- **依赖容器** `backend/container.py`：实现选择集中在一处，换模型只改这里
- **接口层** `backend/api.py`：11 个路由，两条图像入口共用同一条诊断链路
- **视觉基线** `backend/services/heuristic_vision.py`：ExG 分割 + 病斑着色 + 形态判别，不再返回固定结果
- **ONNX 推理** `backend/services/onnx_vision.py`：权重放进 `backend/models/` 即接管
- **画面质量闸** `backend/services/quality.py`：短边 / 过暗 / 过曝 / 非叶片 / 模糊五类判据
- **云端模型层** `backend/services/llm.py`：Qwen 主 + DeepSeek 备的链式降级，灰区 VLM 复核
- **鉴权与限流** `backend/services/auth.py`：HS256 JWT + PBKDF2，标准库实现，两档滑动窗口
- **数据层** `backend/services/store.py`：诊断 / 用户 / 审计三表，WAL 模式
- **双目摄像头** `backend/services/camera.py`：picamera2 → rpicam-still → 演示图三层降级
- **自测** `scripts/selftest.py`：29 项，覆盖视觉、质量闸、剂量拦截、JWT、限流、HTTP 全链路
- **部署物料** `deploy/`：systemd 模板、环境变量模板、桌面图标、图标位图
- **启动脚本** `scripts/launch.sh`：桌面图标入口，探活 + 单实例锁 + 日志
- **调焦工具** `scripts/focus_assist.py` / `focus_sweep.py`：分块锐度评分与焦平面扫描
- **文档** `docs/` 七份工程文档

### 变更

- `backend/app.py` 从 170 行收敛为纯 ASGI 入口，路由编排移到 `api.py`
- `backend/config.py` 改为 dataclass + 环境变量覆盖，新增视觉模式、鉴权、云端、摄像头四组配置
- 前端诊断页改为上传 / 拍照双标签，URL 带 `?tab=camera` 可直接进拍照态
- `scripts/start.sh` 改走 `main.py`，按 `DISPLAY` 自动决定开不开窗口

### 修复

- **窗口模式 `systemctl stop` 卡死**：窗口模式不接管信号，否则 Cocoa 事件循环会吞掉 SIGTERM
- **窗口创建成功但不显示**：pywebview 默认后端选错，必须显式 `gui="gtk"`
- **窗口尺寸超出屏幕**：改用 gi Gdk 取主屏尺寸，不再写死 1280×880
- **剂量正则漏网**：原规则只认 `100克/亩`，`100 克，兑水 50 公斤` 能穿过去，重写后 7 项风险全拦、7 项正常零误杀
- **质量闸误判纯色图为模糊**：非叶片判据要排在模糊前面
- **numpy 2.x 导致 picamera2 导入失败**：simplejpeg 按 numpy 1.x ABI 编译，锁 `numpy<2`
- **venv 看不到系统 gi**：`--system-site-packages`
- **PPT / 文档组别写错**：本科组 → 高职组

### 文档

- README 补程序入口与四条运行路径，模块表按七层重写
- TODO 按真机结果回填
- 新增 `docs/`：索引、架构、接口、部署、模型、测试、开发规范

---

## 2026-10-28 · 前端原型与接口打通

### 新增

- 前端原型（Vue3 + Element Plus）：工作台 / 智能诊断 / 历史记录 / 安全中心 / 项目介绍
- FastAPI 后端托管前端 `dist/`，SPA fallback

### 变更

- 前端默认走真实后端 `/api`，mock 改由 `VITE_USE_MOCK` 控制
- 修复 `baseURL` 双重 `/api`
- demo 加载真实示例图

---

## 2026-10-27 · 仓库与材料初始化

### 新增

- 仓库初始化
- 三份比赛文档（技术报告、安全专项、作品说明）
- 路演 PPT 21 页
- 架构图、诊疗链路图、后端流程图、测试流程图
- 田间现场应用实景照

---

## 待发布

按 [TODO.md](../TODO.md) 跟踪。近期优先级：

1. 训练 MobileNetV3 接入视觉层，替换规则基线
2. 拒识校准（温度缩放 + 能量分数）
3. 向量检索替换词面匹配
4. 严重度分级
5. 云端 Key 接入与灰区复核实测
