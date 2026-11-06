# 变更日志

按时间倒序。版本号暂未启用（比赛项目，未做正式发布），以日期分段。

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
