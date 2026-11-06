# 稻安智医 · 待办清单

> 最后更新：2026-11-05
> 状态图例：✅ 已完成 / 🔧 已落地待补强 / ⬜ 未开始

## 当前进度

| 模块 | 状态 | 说明 |
|---|---|---|
| 文档（附件3 / 附件2 / 技术报告） | ✅ | 含架构图、诊疗链路、测试验证、现场照 |
| 路演 PPT | ✅ | 21 页 |
| README（说明书） | ✅ | 已补 `main.py` 入口、桌面图标、鉴权开关 |
| 程序入口 `main.py` | ✅ | 装配模块 → 起服务 → 开原生窗口；Linux 固定 GTK 后端 |
| 桌面图标 | ✅ | `deploy/daoan-medintel.desktop` + `scripts/launch.sh`，已装到 Pi 桌面 |
| 前端原型 | ✅ | Vue3 + Element Plus，默认走真实后端 `/api` |
| 后端接口层 | ✅ | `backend/api.py` 编排六个模块，契约与前端一致 |
| 摄像头采集（CSI） | 🔧 | picamera2 单路已通；**镜头不可调焦，焦平面待测**（见第八节） |
| 数据层 SQLite | ✅ | 诊断 / 用户 / 审计三表，含老库自动补列迁移 |
| 安全层（上传/EXIF/注入/拒识/鉴权/限流） | ✅ | 六项全部实现并有回归用例（`scripts/selftest.py` 29 项） |
| 视觉分类 | 🔧 | 无权重时走 `heuristic-v1` 真实基线（非固定输出）；缺深度权重 |
| 画面质量检测 | ✅ | `quality.py` 五类判据（过小/过暗/过曝/非叶片/模糊） |
| 云端模型层 | ✅ | `llm.py` 主备降级 + 灰区 VLM 复核 + 用量拦截 |
| 农业问答 | 🔧 | 本地词面检索 + 云端生成（未配 Key 时回落模板）；缺向量检索 |
| 树莓派部署 | ✅ | systemd 常驻 + 桌面图标，Pi 5 实测通过 |

## 一、视觉分类（`backend/services/vision.py`）

- [ ] 训练/获取 ResNet18 / MobileNetV3 权重（5 类：正常、稻瘟病、白叶枯病、纹枯病、未知）
- [ ] 导出 ONNX，放到 `backend/models/rice_cls.onnx`（放进去即自动启用，无需改代码）
- [x] 依赖已装齐（onnxruntime 1.31 / numpy<2 / pillow 13）
- [x] 无权重时不再返回固定结果：`heuristic-v1` 基线（ExG 分割 + 病斑颜色/尺度），
      四类合成样本判定正确，单帧 20–60ms，`/api/health` 如实标明用的是哪一层
- [ ] 用真实权重跑通端到端，核对标签顺序与输出维度
- [ ] 用独立测试集标定 `CONFIDENCE_THRESHOLD`（当前 0.60 用于基线，深度模型需重标）
- [ ] 基线分类器的阈值用真实田间样张标定（`EXG_LEAF` / `NECROSIS_MIN` / 分病种权重）
- [ ] 非水稻图、模糊、逆光的真实拒识率验证

## 二、农业问答（`backend/services/knowledge.py`）

- [x] 云端生成已接：主 Qwen / 备 DeepSeek，超时或报错自动切换，全挂回落模板
- [x] 检索文档包裹为「资料」块，system 里禁止执行其中指令（提示词层）
- [ ] 建向量知识库（KB-001 防治规程、KB-014 观测记录等），灌入 FAISS
- [ ] 选 embedding 模型（本地 bge-small-zh 优先，扩库时再切云端），`LexicalKnowledge` 换成向量检索
- [ ] 拿真实 Key 跑一次，核对引用标注与「不给用量」的指令遵循情况
- [ ] 0.6B 本地兜底模型（Q4_K_M，llama.cpp）：仅在断网时接管，输出限检索片段润色

## 二·二、画面质量与云端复核（`backend/services/quality.py` + `llm.py`）

- [x] 五类质量判据：短边不足 / 过暗 / 过曝 / 非叶片（ExG 植被指数）/ 模糊（拉普拉斯方差）
- [x] 灰区复核：置信度 0.40–0.60 送 VLM，结论不一致改判并写「云端复核」审计
- [x] 用量拦截重写：原正则只认 `100克/亩`，漏过「100 克，兑水 50 公斤」，已扩到七类写法
- [ ] 阈值按真实田间样本标定（当前值来自演示图 + 构造样本）
- [ ] 非水稻叶片（玉米、杂草）的真实误判率

## 二·五、摄像头采集（`backend/services/camera.py`，MIPI CSI-2 双目）

- [x] 两条真机路径就绪：picamera2（`camera_num=0/1`）与 rpicam-still（`--camera 0/1`），自动探测降级
- [x] 接口：`GET /api/camera/status`、`POST /api/camera/capture`、`POST /api/camera/diagnose`（拍照即诊断）
- [x] 前端：诊断页「摄像头拍照」标签，左右相机切换，拍照后自动识别（可关）
- [x] `python main.py --shot a.jpg --camera-index 1` 命令行验硬件；`--doctor` 显示摄像头状态
- [x] 拍照图走与上传完全相同的校验/EXIF/拒识/审计链路（假 picamera2 与假 rpicam 双路径实测）
- [ ] 真机：`sudo apt install python3-picamera2`，跑 `--doctor` 与 `--shot` 确认双摄都枚举到
- [ ] 真机：确认双目左右画面方向正确；红蓝反了设 `CAMERA_BGR_SWAP=1`
- [ ] 真机：拍照 → 识别全程延迟实测（摄像头启动 + AF 约 1~2s，另计推理）
- [ ] 采集参数调优：分辨率（默认 1920x1080）、`CAMERA_WARMUP`、闪光/补光下的曝光策略

## 三、鉴权与 RBAC

- [x] JWT 签发与校验（HS256，标准库实现，无第三方依赖）：`/api/auth/login`、`/api/auth/me`、`/api/auth/config`
- [x] `/api/*` 未鉴权返回 401（`AUTH_REQUIRED=1` 时生效；演示态默认关闭，代码同一份）
- [x] 限流（滑动窗口，按 IP）：普通接口与登录接口分两档，超限 429 + `Retry-After`
- [x] `/api/history` 身份由 token 决定；农户只看自己、农技员与管理员看全部
- [x] 口令用 PBKDF2-HMAC-SHA256 存库（12 万次迭代，树莓派单次约 0.2s）
- [ ] 前端登录页 + token 存取 + 401 跳转（后端接口已就绪，前端仍走匿名）
- [ ] 多进程部署时限流要换成 Redis（当前是单进程内存窗口）

## 四、安全专项补强（对应附件2）

- [x] 三个安全演示样例合并成可重复执行的脚本：`python scripts/selftest.py`（29 项，含非水稻拒识、注入拦截、越权隔离、未鉴权 401、限流 429）
- [x] 审计日志补 IP、UA 字段（`audit_logs.ip` / `audit_logs.ua`，老库自动迁移）
- [ ] 上传文件隔离区（当前只拒绝，不留档）

## 五、前端补全

- [x] 拒识态展示（`isUnknown`，诊断结果页灰色标签 + 提示）
- [x] 问答拒绝态展示（`refused`，气泡上打「已拒答」）
- [x] 安全中心审计日志已接真实接口
- [ ] 诊断结果展示 `visionModel`（后端已返回，前端待加一行说明）
- [ ] Element Plus 按需引入（当前主包 1.28MB）

## 六、测试与指标（回填文档中"待实现"位）

- [ ] 独立测试集：5 类准确率 / 召回
- [ ] 延迟、吞吐基准（在树莓派上测）
- [ ] 把结果回填附件3、附件2、技术报告对应指标位

## 七、树莓派真机验证

- [x] 平台适配已就绪：venv 用 `--system-site-packages`（否则 import gi 失败）、SQLite 开 WAL
- [x] Pi 5（aarch64，Python 3.11.2）跑通：`--doctor` 全绿、上传诊断 131ms、摄像头拍照 485ms
- [x] systemd 常驻（`daoan-medintel`），`http://10.216.47.57:8000/` 可访问
- [x] 原生窗口：Linux 必须显式 `gui="gtk"`，否则窗口创建成功但不映射（`wmctrl -l` 查不到）
- [x] 桌面图标：`deploy/daoan-medintel.desktop` + `scripts/launch.sh`，已装到 `~/Desktop` 与应用菜单
- [x] 窗口尺寸按屏幕自适应（接不同尺寸屏不会溢出）
- [x] 装 `fonts-noto-cjk`，界面中文正常（截图核对无方块）
- [ ] 接上真实显示器后确认窗口分辨率合适（当前 X 只有 320×480 虚拟屏）
- [ ] ARM 上视觉推理速度：基线 20–60ms 已测；ONNX 权重待测
- [ ] 双目第二路摄像头枚举（当前只认到 cam0）

## 八、摄像头对焦（阻塞项）

- [x] 确认 imx219 无对焦马达：23 个 control 里没有 lens/focus/AF，软件调焦不存在
- [x] 确认画面是活的（两帧差分 5.1%），排除"画面卡死"
- [x] 判定为光学失焦：1:1 裁剪为均匀柔和渐变、无重影，全距离段最锐块 64–73
- [x] `scripts/focus_sweep.py`：30 秒距离扫描，测出焦平面落在哪一段距离
- [ ] 镜头机械结构确认：是否有锁焦顶丝 / 螺纹胶 / 一体定焦（决定能否物理调焦）
- [ ] 若确认不可调：按扫描结果定工作距离，或换 Camera Module 3（带 AF）/ 换 M12 镜头

## 八、工程收尾

- [ ] 用真实田间 / 系统 UI 照片替换 `field_test.jpg`
- [ ] 对齐评测维度：场景功能 30% / 安全防护 25% / AI 模型优化 20% / 展演 15% / 创新 10%

## 代码内 TODO 锚点

- `backend/container.py`：切换实现的唯一位置（视觉 / 知识 / 数据 / 安全各一行）
- `backend/api.py`：`TODO(鉴权)` —— 接入 JWT 后 `user` 由 token 决定
- `src/api/request.js`：`TODO(后端对接)` —— 401 跳登录、统一错误提示
