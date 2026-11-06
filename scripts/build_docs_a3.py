"""附件3《项目作品说明文档》的附图与附录配置。"""

A3_FIGS = [
    ("fig1_architecture.png", "图 1　总体架构：前端 Vue 3 / Element Plus，后端 FastAPI 单进程托管界面与接口，"
                              "数据落 SQLite，三层安全横贯请求链路。"),
    ("fig3_diagnose_chain.png", "图 2　六步诊疗链路：采集 → 质量校验 → 识别 → 检索 → 建议生成 → 落库，"
                                "三处截断把不确定性拦在链路内。"),
    ("fig4_request_flow.png", "图 3　后端请求处理：限流、鉴权、上传校验、质量闸依次收窄，失败分支均有明确出口与审计。"),
    ("fig2_security_loop.png", "图 4　安全验证闭环：攻击输入、防护动作、系统响应、审计证据四段对照，可一条命令重放。"),
    ("field.jpg", "图 5　田间现场：在稻田边用移动设备采集叶片图像，就地查看诊断结果与置信度。"),
]

A3_APPENDIX = [
    "# 一、运行环境",
    "开发机：macOS 14，Python 3.13。真机：树莓派 Pi 5 Model B（8GB，aarch64，Python 3.11.2，"
    "Raspberry Pi OS Bookworm，CSI 接口 imx219 摄像头）。",
    "后端依赖见 backend/requirements.txt：fastapi、uvicorn、pywebview、numpy<2（树莓派 simplejpeg 的 ABI 限制）、"
    "pillow、onnxruntime。前端为 Vue 3 + Element Plus，构建产物由后端直接托管。",
    "# 二、复现命令",
    "环境自检：python main.py --doctor（逐项说明缺什么、为什么需要）。",
    "启动系统：python main.py（装配模块 → 起服务 → 开原生窗口）；无桌面环境用 python main.py --no-window。",
    "功能自测：python scripts/selftest.py，29 项，全部通过时退出码为 0。",
    "安全用例：python scripts/security_demo.py，10 条用例，打印响应与审计记录。",
    "文档配图：python scripts/build_doc_figures.py，按当前实现重新生成图 1–4。",
    "# 三、指标口径",
    "已实测：树莓派上传诊断 131ms、摄像头采集 485ms（1920×1080）；开发机基线单帧中位 7.8ms（40 次采样）；"
    "功能自测 29/29 通过（两个平台）；安全用例 10/10 拦截。",
    "待实测：分类准确率、宏平均 F1、各类查准率与查全率、拒识率与误拒率。这些指标依赖训练后的权重与独立测试集，"
    "本文档不填估算值，训练完成后回填。",
]
