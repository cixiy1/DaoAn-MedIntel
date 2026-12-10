# daoan_live · 稻安智医客户端

树莓派现场端。连到跑着 `backend` 的那台机器，看实时画面、按快门出报告、追问、翻历史、改设备设置。一套 Flutter 代码出 Web / macOS / Android / iOS / Linux(arm64)。

## 页面

| 文件 | 页面 | 做什么 |
|---|---|---|
| `lib/pages/home_page.dart` | 首页 | 入口卡片、最近一次诊断、连接状态 |
| `lib/pages/scan_page.dart` | 扫描 | MJPEG 实时画面 + 检测框叠加 + 快门 |
| `lib/pages/analysis_page.dart` | 详细分析 | 三态：等结果（推理动画）/ 有结果 / 失败重试 |
| `lib/pages/chat_page.dart` | 对话 | SSE 流式问答，带当前检测上下文 |
| `lib/pages/history_page.dart` | 历史 | 记录列表（按操作人筛选）+ 详情页显示落库时的结论全文 |
| `lib/pages/settings_page.dart` | 设置 | 服务器地址、访问口令、文本模型配置、运行状态 |
| `lib/pages/security_page.dart` | 安全中心 | 三层防护、审计日志、链路运行态、数据去向 |

## 服务层

| 文件 | 负责 |
|---|---|
| `lib/services/api_client.dart` | REST：状态、快门、历史、安全概览、模型配置 |
| `lib/services/mjpeg_stream.dart` | 解析 `multipart/x-mixed-replace` 逐帧出 `Uint8List` |
| `lib/services/live_socket.dart` | WebSocket `/live/ws`，结果与心跳 |
| `lib/services/chat_stream.dart` | SSE 解析（`delta` / `replace` / `error` / `done`） |

全局状态在 `lib/state/app_state.dart`（`ChangeNotifier` + `provider`），颜色字号在 `lib/theme.dart`。

## 服务器地址

三级优先级，从高到低：

1. 编译期 `--dart-define=API_BASE_URL=http://10.0.0.5:8000`
2. 设置页里存的值（`shared_preferences`）
3. 运行时推导：Web 用 `Uri.base.host` + `:8000`，原生端用 `127.0.0.1:8000`

现场一定要用第 1 种或第 2 种。Web 版托管在笔记本上而后端在树莓派时，`Uri.base.host` 指的是笔记本，必然连错。

## 跑起来

```bash
flutter pub get

# Web（调试）
flutter run -d chrome --dart-define=API_BASE_URL=http://10.216.47.57:8000

# Web（构建）
flutter build web --release --dart-define=API_BASE_URL=http://10.216.47.57:8000
# 产物在 build/web/，任意静态服务器托管即可

# macOS
flutter build macos --release --dart-define=API_BASE_URL=http://10.216.47.57:8000
open build/macos/Build/Products/Release/daoan_live.app

# Android
flutter build apk --release --dart-define=API_BASE_URL=http://10.216.47.57:8000
```

## 平台配置

**Android 已开明文 HTTP**：`android/app/src/main/AndroidManifest.xml` 里有 `android:usesCleartextTraffic="true"` 与 `INTERNET` 权限。局域网走 `http://` 必须开，换 HTTPS 后可以关掉。

**macOS 已带网络权限**：`macos/Runner/DebugProfile.entitlements` 与 `Release.entitlements` 都有 `com.apple.security.network.client`，不用改。

**iOS 需要自己加 ATS 例外**：`ios/Runner/Info.plist` 里加

```xml
<key>NSAppTransportSecurity</key>
<dict>
  <key>NSAllowsArbitraryLoads</key>
  <true/>
</dict>
```

只在局域网演示时用，上架前改成按域名放行。

## 依赖的后端

| 接口 | 用途 |
|---|---|
| `GET /live/status` | 连接状态、帧率、模型名、清晰度 |
| `GET /live/stream` | MJPEG 画面 |
| `WS /live/ws` | 检测结果（框、掩膜、置信度、严重度） |
| `POST /live/capture` | 快门：定格、解读、落库、回传标注图 |
| `POST /live/chat` | 流式问答 |
| `GET /live/history` | 历史记录（含 `explanation` 结论全文） |
| `GET /live/security` | 安全概览：三层防护、审计日志、运行态 |
| `GET/POST/DELETE /live/llm` | 文本模型配置 |
| `GET /live/labels` | 类别中文名与性质 |

完整契约见 `../docs/api.md`。

## 测试

```bash
flutter test
```

19 个用例，覆盖：分析页三态切换、失败重试、设置页窄屏不溢出、模型已接入时显示模型名与 Key 尾号、历史与安全数据解析（含旧版服务端缺字段）、历史页点开详情、安全中心窄屏渲染与兼容来源回退。

**写测试注意**：等待页有循环动画，用 `pumpAndSettle` 会一直等下去。用 `pump(Duration(...))` 推进固定时长。

## 已知限制

- 实时画面是 MJPEG，1080p 下单客户端解码要 40% 左右 CPU，720p 降到 11–17%。后端默认已改 720p。
- 检测框更新频率跟着推理走（Pi 上约 3 fps），画面本身是 19–20 fps，两者不同步是正常的。
- 没有离线缓存，断网后只能看已加载的页面，历史记录拉不到。
- 历史记录只存类别、置信度与文字结论，不存原图。详情页不提供照片预览，需要带框图就回扫描页重新拍摄分析。
- 拍摄失败的重试要靠 `Future<CaptureResult> Function()` 传参实现，别改成直接传 `Future`，否则重试会拿到同一个已完成的失败结果。

## Linux 展示端（树莓派 3.5 寸屏）

`linux/` 是 GTK 桌面壳，编译出的 `daoan_live` 全屏无标题栏，按 320×480 竖屏适配。
桌面图标和 `deploy/daoan-kiosk-app.service` 都指向它，替代原先的浏览器窗口。

构建在 Pi 本机做（`flutter build linux` 不支持交叉编译），步骤见
`deploy/build_kiosk_pi.sh` 与 `docs/deployment.md` 第七节。

三处窄屏适配：
- `_CardGrid` 用外层传入的 `availableWidth`，避免 `Column` 的松约束让卡片撑出屏幕。
- `buildTheme()` 在 Linux 下用 `Noto Sans CJK SC`，否则汉字是方块。
- 底部用户条宽度 < 400 时只留设置图标，问候语保持一行。
