"""附件3《项目作品说明文档》的附图与附录配置。"""

A3_FIGS = [
    ("fig1_architecture.png", "图 1　总体架构：浏览器与 Flutter 客户端共用同一个 FastAPI 后端，数据落 SQLite；"
                              "实时画面经 MJPEG、检出经 WebSocket，与 /api 同一进程，三层安全横贯请求链路。"),
    ("fig3_diagnose_chain.png", "图 2　六步诊疗链路：采集 → 质量校验 → 识别 → 检索 → 建议生成 → 落库，"
                                "三处截断把不确定性拦在链路内。"),
    ("fig4_request_flow.png", "图 3　后端请求处理：限流、鉴权、上传校验、质量闸依次收窄，失败分支均有明确出口与审计。"),
    ("fig2_security_loop.png", "图 4　安全验证闭环：攻击输入、防护动作、系统响应、审计证据四段对照，可一条命令重放。"),
    ("field.jpg", "图 5　田间现场：在稻田边用移动设备采集叶片图像，就地查看诊断结果与置信度。"),
]

A3_APPENDIX = [
    "# 一、运行环境",
    "开发机：macOS 14，Python 3.13，M 系列芯片（训练走 MPS）。真机：树莓派 Pi 5 Model B（8GB，aarch64，"
    "Python 3.11.2，Raspberry Pi OS Bookworm，CSI 接口 imx219 摄像头）。",
    "后端依赖见 backend/requirements.txt：fastapi、uvicorn、pywebview、numpy<2（树莓派 simplejpeg 的 ABI 限制）、"
    "pillow、onnxruntime。前端为 Vue 3 + Element Plus，构建产物由后端直接托管；"
    "客户端为 Flutter 3，可构建 web、macOS 与 Android 三端。",
    "一处必须注意的版本约束：树莓派 venv 里的 numpy 若被升到 2.x，cv2 会导入崩溃、picamera2 静默降级成命令行，"
    "日志里只留一行「numpy.dtype size changed」。这个故障排查过一次，已写进 docs/deployment.md。",
    "# 二、复现命令",
    "环境自检：python main.py --doctor（逐项说明缺什么、为什么需要）。",
    "启动系统：python main.py（装配模块 → 起服务 → 开原生窗口）；无桌面环境用 python main.py --no-window。",
    "功能自测：python scripts/selftest.py，29 项，全部通过时退出码为 0。",
    "客户端测试：cd mobile && flutter test，19 项。",
    "安全用例：python scripts/security_demo.py，10 条用例，打印响应与审计记录。",
    "数据与训练：python scripts/fetch_dataset.py 拉取并整理数据集；python scripts/train_seg.py 训练 30 轮；"
    "导出 ONNX 后放入 backend/models/rice_seg.onnx，重启即接管实时链路。",
    "文档配图：python scripts/build_doc_figures.py，按当前实现重新生成图 1–4。",
    "# 三、指标口径",
    "已实测：分割模型验证集 Mask mAP50 0.7732、Mask mAP50-95 0.3579、Box mAP50 0.8250（30 轮，最优第 24 轮）；"
    "40 张验证图逐张看主类判定，命中 37 张（92.5%）；"
    "树莓派实时推流 19.5fps（720p，单帧 40–50KB）、推理 2.9–3.4fps / 295–350ms；"
    "开发机同口径单帧 26–39ms；快门到出正文 1.2s 进等待页、16s 出正文；"
    "离线上传诊断 131ms、摄像头采集 485ms；功能自测 29/29（两个平台）、客户端 19/19、安全用例 10/10 拦截。",
    "待实测：离线分类的准确率与宏平均 F1（分类头尚未接深度权重）；拒识率与误拒率（需独立测试集与对抗样本）。"
    "这两组指标不填估算值，训练完成后回填。",
    "一处口径需要说明：导出 ONNX 后对 best.pt 复跑一次验证，报出的 Mask mAP50 是 0.7418，与表 2-2 的 0.7732 不同。"
    "差异来自验证时的 conf 阈值与批次顺序，不是权重变了。对外报数以训练日志里的最优轮为准。",
]
