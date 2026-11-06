# 稻安智医 · 文档索引

面向开发与运维的工程文档。比赛提交材料（技术报告、安全专项、作品说明）在 `docs/` 根目录，见文末。

| 文档 | 内容 | 什么时候看 |
|---|---|---|
| [architecture.md](architecture.md) | 分层结构、依赖方向、诊断链路时序、扩展点 | 接手代码前 |
| [api.md](api.md) | 11 个 HTTP 接口的完整契约 | 写前端 / 做联调 |
| [deployment.md](deployment.md) | 开发机、树莓派、systemd 三种部署与排错 | 上线 / 换机器 |
| [model.md](model.md) | 模型分层、当前实现、训练与权重接入 | 换模型 / 提准确率 |
| [testing.md](testing.md) | 自测项、验收指标、真机实测数据 | 改完代码验证 |
| [development.md](development.md) | 环境搭建、代码约定、提交规范 | 提交前 |
| [CHANGELOG.md](CHANGELOG.md) | 按模块记录变更 | 查某功能何时加的 |

根目录另有：

- [`README.md`](../README.md) —— 项目说明书，给评审看的整体介绍
- [`TODO.md`](../TODO.md) —— 待办与已知缺口

## 一句话架构

一张图看懂调用方向：

```
src/ (Vue3)  ──HTTP──▶  backend/api.py  ──▶  backend/container.py
                              │                     │
                              │                     ├─ services/vision   叶片分类
                              │                     ├─ services/camera   双目采集
                              │                     ├─ services/quality  画面质量闸
                              │                     ├─ services/knowledge 知识检索
                              │                     ├─ services/llm     云端模型
                              │                     ├─ services/store   SQLite
                              │                     └─ services/guard   安全层
                              ▼
                        main.py（装配 → uvicorn → 前端进程 → 原生窗口）
```

`container.py` 是唯一决定「用哪个实现」的地方。换模型、换检索、换数据库都只动这里或环境变量，接口层不受影响。

## 比赛材料

| 文件 | 说明 |
|---|---|
| `附件3-项目作品说明文档.docx` | 作品说明主文档 |
| `附件2-安全架构专项设计说明书.docx` | 三层安全防护专项 |
| `技术报告-稻安智医.docx` | 技术实现与测试验证 |
| `assets/` | 架构图、诊断流程图、程序流程图、测试流程图、现场照 |

## 维护约定

改代码顺带改文档，尤其是这三处：

- 新增或改动接口 → `api.md`
- 新增环境变量 → `deployment.md` 的配置表 + `deploy/env.example`
- 模型或阈值改动 → `model.md`

文档里出现的数字（延迟、准确率、阈值）必须来自实测，不能估。做不到就先空着写「待测」，别填假数。
