# 稻安智医 · 文档索引

面向开发与运维的工程文档。比赛提交材料（技术报告、安全专项、作品说明）在 `docs/` 根目录，见文末。

| 文档 | 内容 | 什么时候看 |
|---|---|---|
| [architecture.md](architecture.md) | 分层、依赖方向、离线与实时两条链路、线程模型、扩展点 | 接手代码前 |
| [api.md](api.md) | 11 个离线接口 + 14 个实时端点的完整契约 | 写前端 / 做联调 |
| [deployment.md](deployment.md) | 开发机、树莓派、Flutter 客户端、双 systemd 服务、排错 | 上线 / 换机器 |
| [model.md](model.md) | 分割模型训练与指标、后处理、离线分类、云端模型 | 换模型 / 提准确率 |
| [testing.md](testing.md) | 自测项、实时链路验收、质量闸判据、真机实测 | 改完代码验证 |
| [development.md](development.md) | 环境搭建、代码约定、后端/前端/客户端风格、提交规范 | 提交前 |
| [CHANGELOG.md](CHANGELOG.md) | 按日期记录变更 | 查某功能何时加的 |

根目录另有：

- [`README.md`](../README.md) —— 项目说明书，给评审看的整体介绍
- [`TODO.md`](../TODO.md) —— 待办与已知缺口
- [`mobile/README.md`](../mobile/README.md) —— 客户端构建、地址配置、页面结构

## 一句话架构

两条链路共用一个进程、一套服务：

```
src/ (Vue3)  ──HTTP──▶  backend/api.py       离线：上传/拍照 → 质量闸 → 分类 → 解读
mobile/ (Flutter) ────▶  backend/live/router  实时：MJPEG 画面 + WS 结果 + 快门分析
                                  │
                                  ▼
                        backend/container.py（唯一决定用哪个实现）
                                  │
        ┌─────────────────────────┴─────────────────────────┐
        │ services/                                         │ live/
        ├─ vision     叶片分类（离线）                        ├─ camera_stream 连续取帧
        ├─ camera     单张拍照                                ├─ segmenter    分割与后处理
        ├─ quality    画面质量闸                              ├─ pipeline     采集线程 + 推理线程
        ├─ knowledge  知识检索                                └─ labels       类别与防治建议
        ├─ llm        云端模型（主备降级）
        ├─ store      SQLite
        └─ guard      安全层
```

`container.py` 是唯一决定「用哪个实现」的地方。换模型、换检索、换数据库都只动这里或环境变量，接口层不受影响。

## 比赛材料

| 文件 | 说明 | 时效 |
|---|---|---|
| `附件3-项目作品说明文档.docx` | 作品说明主文档 | 2026-11-07 版，**不含实时链路与客户端** |
| `附件2-安全架构专项设计说明书.docx` | 三层安全防护专项 | 同上 |
| `技术报告-稻安智医.docx` | 技术实现与测试验证 | 同上 |
| `_template/a2.docx`、`a3.docx` | 官方模板，不要改 | — |
| `assets/` | 架构图、诊断流程图、程序流程图、测试流程图、现场照 | 部分图仍是分类版架构 |

三份 docx 是 11 月 7 日按当时的「分类 + 单张上传」架构生成的，之后加的实时链路、分割模型、Flutter 客户端都没写进去。**对外提交前需要重出**，流程是用 `scripts/build_docs.py` 从 `content_a2.py` / `content_a3.py` 重新生成。工程文档（本目录的 `.md`）已经同步到最新实现，可以直接作为重写素材。

## 维护约定

改代码顺带改文档，尤其是这四处：

- 新增或改动接口 → `api.md`
- 新增环境变量 → `deployment.md` 的配置表 + `deploy/env.example`
- 模型或阈值改动 → `model.md`，同步 `api.md` 的常量对照表
- 改了客户端行为 → `mobile/README.md`

文档里出现的数字（延迟、准确率、阈值）必须来自实测，不能估。做不到就先空着写「待测」，别填假数。写了数字的地方要标清口径——同一个「帧率」，推流和推理是两个值；同一个「耗时」，Pi 和 Mac 差一个数量级。
