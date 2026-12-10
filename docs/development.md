# 开发规范

## 一、环境

| 项 | 要求 |
|---|---|
| Python | 3.11+（Bookworm 自带 3.11；代码用到联合类型等 3.10+ 语法） |
| Node | 18+（vite 5 要求） |
| Flutter | 3.24+（Dart 3.5+），只做客户端时才需要 |
| Xcode | 15+，只构建 macOS / iOS 时需要 |
| 包管理 | pnpm（前端）、pip（后端）、pub（Flutter） |

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt
pnpm install
pnpm build
python main.py --check      # 确认装配无异常
python main.py --doctor     # 确认环境齐
python main.py --dev

# 客户端
cd mobile && flutter pub get && flutter test
```

---

## 二、代码组织

### 三层职责，不许越界

| 层 | 文件 | 只做 | 不做 |
|---|---|---|---|
| 入口 | `main.py`、`backend/app.py` | 起进程、起前端、开窗口、挂路由 | 业务逻辑 |
| 编排 | `backend/api.py`、`backend/live/router.py` | 串模块、转 HTTP、写审计 | 算法实现、SQL |
| 实时 | `backend/live/pipeline.py` | 线程调度、帧与结果的存取、指标统计 | 解码模型、画图 |
| 实现 | `backend/services/*`、`backend/live/segmenter.py`、`live/camera_stream.py` | 单一能力 | 校验文件、写数据库、决定放行 |

判断标准很简单：`services/` 和 `live/segmenter.py` **不应该 import fastapi**。需要拿 `Request` 就说明放错层了。`live/router.py` 是唯一允许碰 HTTP 的实时模块。

### 模块约定

每个 service 一个文件，文件头写清：

1. 这个模块负责什么
2. 接口有几个方法
3. 哪些事不归它管

`vision.py` 的头部就是模板：

```python
"""视觉层：叶片病害分类。

接口 `VisionService` 只有一个方法，方便替换实现：
  - `OnnxVision`     ：有权重时的主路径；
  - `HeuristicVision`：无权重时的真实基线；
  - `MockVision`     ：只在显式设置 VISION_MODE=mock 时使用。

约定：不做文件校验、不写数据库，这些属于接入层与数据层，由上层编排。
"""
```

### 换实现只走容器

`container.py` 是唯一 `import` 具体实现的地方。新增一个视觉后端：

```python
# services/vision.py
class TfliteVision:
    name = "tflite"
    async def predict(self, image: bytes) -> VisionResult: ...

# container.py 的 build_vision() 里加一个分支，其他地方不动
```

---

## 三、后端风格

**类型注解写全。** 公开函数必须有参数和返回类型，`Protocol` 用来定义接口而不是抽象基类。

**不用 print。** 统一 `logging.getLogger(__name__)`，模块级 `log`。

**降级要留痕。** 任何「失败后换一条路」都必须能被观察到：

```python
# 好：日志 + 返回值里标出来
log.warning("加载视觉模型失败（%s），改用基线分类器", exc)
return VisionResult(..., model="heuristic-v1")

# 坏：静默吞掉
try:
    ...
except Exception:
    pass
```

**不引没必要的依赖。** JWT 和 PBKDF2 都是标准库手写的，就是为了让树莓派上少装东西。加依赖前先问一句「标准库能不能做」。

**注释写「为什么」，不写「是什么」。** 代码本身能看出在做什么，注释要留住踩过的坑：

```python
# 褐变阈值取 1.22 而不是 1.12：黄色（R≈G）会被误算成褐色，两者差的就是红绿比
brown = (r > g * 1.22) & ...
```

**错误信息给用户看。** `HTTPException(detail=...)` 的文案会直接展示在前端，写成人话，别写 `invalid input`。

---

## 四、前端风格

- Vue 3 `<script setup>`，组件文件 PascalCase（`CameraCapture.vue`）
- 接口封装统一放 `src/api/`，组件里不直接写 `fetch`
- Element Plus 组件按需引入（当前是整体引入，TODO 里记了优化）
- 状态用 `ref` / `computed`，不引 Pinia——应用状态还没复杂到需要它

接口返回的降级标记要展示出来，不要吞掉：

```js
// 后端明确告诉你这是模板回答，界面就该标「离线模式」
if (res.llm?.provider === 'template') showOfflineTag()
```

---

## 五、客户端风格

Flutter 客户端在 `mobile/`，一套代码出 Web / macOS / Android / iOS。

- 页面放 `lib/pages/`，一个页面一个文件，用 `Page` 后缀
- 网络请求统一走 `lib/services/`，页面里不直接 `http.get`
- 全局状态在 `lib/state/app_state.dart`，用 `ChangeNotifier`，不引 Riverpod/Bloc——状态量还没到需要它的程度
- 颜色、字号、圆角全从 `lib/theme.dart` 取，页面里不写字面色值

三条现场的硬约定：

**地址不能写死。** 优先级 `--dart-define=API_BASE_URL` > `Uri.base.host` > `127.0.0.1:8000`。加新的后端地址前先想清楚原生端怎么拿到它。

**等待态不要用 `pumpAndSettle`。** 等待页有循环动画，`pumpAndSettle` 永远不会返回，测试会超时。用 `pump(Duration(...))` 推进固定时长。

**失败要能重试。** 拍摄接口传给页面的是 `Future<CaptureResult> Function()` 而不是 `Future`，失败后点重试能重新发起，不用返回上一页重进。

---

## 六、改动的常见路径

### 加一个接口

1. 离线接口加在 `api.py` 的 `create_router()`，实时接口加在 `live/router.py`，**必须挂在 `router` 上**
2. 挂在 `app` 上会绕过鉴权与限流
3. 更新 `docs/api.md`
4. `src/api/` 或 `mobile/lib/services/api_client.dart` 加对应封装

### 改阈值

先改代码，再跑测试，最后同步文档。三处阈值：

| 位置 | 影响 |
|---|---|
| `services/quality.py` 顶部常量 | 什么图会被拦 |
| `guard.py` 的 `_DOSAGE_RE` | 什么回答会被拦 |
| `config.py` 的 `confidence_threshold` | 什么结果判拒识 |

改完必须跑 `python scripts/selftest.py`。质量闸和剂量拦截都有对应用例，改错会立刻红。

### 加依赖

1. 写进 `backend/requirements.txt`，**锁版本上界**
2. 树莓派上验证能否装（arm64 轮子）
3. `numpy` 必须 `<2`，否则 picamera2 的 simplejpeg 会 ABI 崩

### 改前端

改完 `pnpm build`，`dist/` 才是后端实际托管的东西。开发时用 `--dev` 走 vite 不受影响，但**提交前要确认 dist 是新的**——否则部署到树莓派上看到的是旧界面。

---

## 七、提交规范

Conventional Commits，正文中文，说明「为什么」而不是「改了什么」。

```
<type>(<scope>): <一句话>

<正文：动机、做法、踩过的坑>
```

| type | 用途 |
|---|---|
| `feat` | 新功能 |
| `fix` | 修 bug |
| `docs` | 只改文档 |
| `test` | 只改测试 |
| `chore` | 构建、依赖、配置 |
| `refactor` | 不改行为的结构调整 |

scope 用模块名：`backend` / `vision` / `camera` / `llm` / `security` / `store` / `deploy` / `entry`。

一个提交一个关注点。12 个文件同时改、涉及三个功能，就该拆成三个提交——出问题能单独回滚。

示例：

```
feat(vision): 用可解释基线替换固定 mock，ONNX 权重放进去即接管

原 MockVision 对任何图片都返回稻瘟病 0.91，换张图就能看穿。
现在按 VISION_MODE 分三档：有权重走 onnx，没有走 heuristic-v1，
只有显式设 mock 才用固定返回（留给回归测试）。
```

---

## 八、提交前检查

```bash
python scripts/selftest.py        # 必须 29/29
python main.py --check            # 看每层实际实现
git status --short                # 别把 data/、.venv、dist 提交上去
```

`.gitignore` 已排除 `data/`、`backend/models/*.onnx`、`dist/`、`.idea/`、`.env`。

**云端 Key 永远不进仓库。** 只写 `/etc/daoan-medintel.env` 或本地 `.env`。提交前扫一眼：

```bash
git diff --cached | grep -iE "sk-[a-z0-9]{20,}|api[_-]?key\s*=\s*['\"][^'\"]{10,}"
```

---

## 九、调试

| 现象 | 从哪看 |
|---|---|
| 接口 500 | `journalctl -u daoan-medintel -n 50` 或 `main.py --debug` |
| 诊断结果不对 | 响应里的 `quality` 和 `visionModel` 字段 |
| 为什么走了模板回答 | 响应里的 `llm.provider` / `llm.note` |
| 摄像头不可用 | `GET /api/camera/status` 的 `hint` |
| 审计里有没有记 | `GET /api/security/overview` 的 `auditLogs` |
| 窗口没出来 | `DISPLAY=:0 wmctrl -l` |
