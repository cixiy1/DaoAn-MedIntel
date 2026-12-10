# 部署与运维

## 四种形态

| 形态 | 启动方式 | 窗口 | 适用 |
|---|---|---|---|
| 开发机 | `python main.py --dev` | 有 | 改前端，vite 热更新 |
| 桌面现场 | 双击桌面图标 / `python main.py --kiosk` | 有，可全屏 | 触摸屏、演示 |
| 无头服务 | `scripts/start.sh`（`HEADLESS=1`）/ systemd | 无 | 树莓派常驻 |
| 移动客户端 | `flutter run` / `flutter build <平台>` | 独立应用 | 手机、平板、Mac 桌面 |

前三者共用同一份 Python 代码，差别只在启动参数和环境变量。客户端是独立仓库内的 Flutter 工程（`mobile/`），通过 HTTP + WebSocket 连后端，可以指向任意一台在跑服务的机器。

## 客户端构建

```bash
cd mobile
flutter pub get

# Web：托管在笔记本、后端在树莓派时，必须用变量指过去
flutter build web --release --dart-define=API_BASE_URL=http://<树莓派IP>:8000

# macOS 原生
flutter build macos --release --dart-define=API_BASE_URL=http://<树莓派IP>:8000

# Android / iOS 同理，换成 build apk / build ios
```

地址优先级：`--dart-define=API_BASE_URL` > `Uri.base.host`（仅 Web）> `127.0.0.1:8000`。不传变量时，Web 版会连页面所在的同一台机器；原生端只能连本机回环，现场一定要传。

macOS 版需要 Xcode 15+，沙箱权限里已带 `com.apple.security.network.client`，不用改。Android 连明文 HTTP 需要 `usesCleartextTraffic`，见 `mobile/README.md`。

---

## 一、开发机（macOS / Linux）

```bash
# 后端依赖
python3 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt

# 前端依赖与构建
pnpm install
pnpm build          # 产出 dist/，后端直接托管

# 启动（开发模式，前端走 vite 热更新）
python main.py --dev
```

`--dev` 拉起 vite（5173），主进程仍是 8000，窗口指向 5173。改 `.vue` 立刻生效。

只用后端：

```bash
python main.py --no-window
```

自检：

```bash
python main.py --check      # 只装配模块，打印各层实际实现
python main.py --doctor     # 逐项查 Python / 依赖 / 窗口后端 / 摄像头 / 目录 / 端口
```

`--doctor` 每项都带「为什么需要它」。缺 `gi` 会直接告诉你装哪个包，不用等到开窗口才崩。

### main.py 参数

| 参数 | 作用 |
|---|---|
| `--dev` | 起 vite 并使用热更新 |
| `--no-window` | 不开窗口，仅提供服务 |
| `--attach` | 只开窗口接上已有服务（桌面图标二次点击用） |
| `--kiosk` | 窗口全屏 |
| `--debug` | 打开调试日志 |
| `--check` | 装配模块并打印信息后退出 |
| `--doctor` | 环境自检 |
| `--shot PATH` | 用 CSI 摄像头拍一张存到 PATH 后退出 |
| `--camera-index N` | 指定摄像头（双目 0=左 1=右） |
| `--host` / `--port` | 监听地址与端口 |

---

## 二、树莓派（Raspberry Pi OS Bookworm / arm64）

已在 Pi 5 Model B（8GB，Python 3.11.2）验证。

### 1. 系统依赖

```bash
sudo apt update
sudo apt install -y python3-venv python3-pip \
  python3-gi gir1.2-webkit2-4.1 \
  python3-picamera2 rpicam-apps \
  fonts-noto-cjk
sudo usermod -aG video $USER     # CSI 摄像头权限，重新登录生效
```

| 包 | 为什么要 |
|---|---|
| `python3-gi` / `gir1.2-webkit2-4.1` | pywebview 在 Linux 上的 GTK + WebKit2 后端 |
| `python3-picamera2` | CSI 摄像头 Python 接口 |
| `rpicam-apps` | 命令行拍照兜底（Bullseye 及更早叫 `libcamera-apps`） |
| `fonts-noto-cjk` | 不装的话界面中文显示成方块 |

只做无头服务、不开窗口，可以不装 `python3-gi` 和 `gir1.2-webkit2-4.1`。

### 2. 代码与依赖

```bash
git clone <repo> ~/DaoAn-MedIntel && cd ~/DaoAn-MedIntel

# dist/ 在开发机上 pnpm build 后拷过来，树莓派上不建议现装 node
rsync -az dist/ <pi>:~/DaoAn-MedIntel/dist/

# venv 必须带 --system-site-packages，否则里面看不到系统的 gi
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
pip install -r backend/requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

# 关键：picamera2 依赖的 simplejpeg 按 numpy 1.x 的 ABI 编译
pip install "numpy<2"
```

`numpy 2.x` 会让 `import picamera2` 直接报 ABI 错误。`requirements.txt` 已锁 `numpy<2`，被其他包顶上去时手动降回（实测 1.26.4 可用）。

`scripts/start.sh` 封装了建 venv、装依赖、按 `DISPLAY` 决定开不开窗口：

```bash
./scripts/start.sh                 # 有桌面开窗口
HEADLESS=1 ./scripts/start.sh      # 强制无界面
```

### 3. systemd 常驻：两个单元

现场机器上跑两个服务，职责分开：

| 单元 | 作用 | 重启策略 |
|---|---|---|
| `yukiho-wifi.service` | 把无线关联到目标 SSID，掉线就循环重连 | `always`，永不放弃 |
| `daoan-medintel.service` | 主程序（采集 + 推理 + HTTP 服务） | `always`，5 秒后重试 |

主程序依赖网络但不强绑：

```ini
[Unit]
After=network-online.target yukiho-wifi.service
Wants=network-online.target yukiho-wifi.service
StartLimitIntervalSec=0
```

`StartLimitIntervalSec` 必须写在 `[Unit]` 段。写进 `[Service]` 会被 systemd 静默忽略，掉电反复重启时还是会被判死。

安装：

```bash
sudo cp deploy/daoan-medintel.service deploy/yukiho-wifi.service /etc/systemd/system/
sudo install -m 755 deploy/yukiho-wifi.sh /usr/local/sbin/yukiho-wifi-connect.sh
sudo nano /etc/systemd/system/daoan-medintel.service
#   User=xwj
#   WorkingDirectory=/home/xwj/DaoAn-MedIntel
#   ExecStart=/home/xwj/DaoAn-MedIntel/.venv/bin/python /home/xwj/DaoAn-MedIntel/main.py --no-window --host 0.0.0.0 --port 8000

sudo systemctl daemon-reload
sudo systemctl enable --now yukiho-wifi daoan-medintel
```

验证：

```bash
systemctl is-enabled yukiho-wifi daoan-medintel     # enabled enabled
systemctl is-active  yukiho-wifi daoan-medintel     # active active
sudo journalctl -u yukiho-wifi -b -o cat | head     # 本次开机连上用的哪个配置
curl -s http://127.0.0.1:8000/live/status | python3 -m json.tool | head -12
```

#### 无线守护为什么需要单独一个服务

开机连不上通常是两个原因叠在一起，NetworkManager 自己不会修：

1. **同名 SSID 存了两份配置**（`Yukiho` 和 `Yukiho 1`），`autoconnect-priority` 都是 0，开机随机挑一份。
2. **开放网络的配置里残留了 `key-mgmt=wpa-psk` 却没有密码**，关联必然失败。

`nmcli` 不允许把 `key-mgmt` 清空（会报 `property is missing`），只能直接改 keyfile：

```bash
F=/etc/NetworkManager/system-connections/Yukiho.nmconnection
sudo awk '/^\[wifi-security\]/ {skip=1; next} /^\[/ {skip=0} skip!=1' "$F" | sudo tee "$F.new" >/dev/null
sudo mv "$F.new" "$F" && sudo chmod 600 "$F"
sudo nmcli connection reload
```

同时把 `Yukiho` 的优先级提到 20，另一份降到 10。

守护脚本 `deploy/yukiho-wifi.sh` 是个死循环：每 20 秒检查一次关联的 SSID，不在目标上就按顺序 `nmcli con up`，失败 10 秒后再来。**判断当前 SSID 必须过滤 `yes:` 那一行**：

```bash
nmcli -t -f ACTIVE,SSID dev wifi list --rescan no | awk -F: '$1=="yes"{print $2;exit}'
```

直接 `head -1` 取到的是信号最强的那行，不一定是已连上的，会在断线时误判成「还连着」。

#### 环境文件

```bash
sudo cp deploy/env.example /etc/daoan-medintel.env
sudo chmod 600 /etc/daoan-medintel.env
sudo nano /etc/daoan-medintel.env       # 填 LLM_API_KEY 等
sudo systemctl restart daoan-medintel
```

前缀 `-` 表示文件不存在也不报错。

### 4. 实时链路的部署检查

主程序起来后，按这个顺序确认 `/live` 真的在工作：

```bash
# 1. 管线有没有起、模型有没有加载
curl -s http://127.0.0.1:8000/live/status | python3 -c "
import json,sys; d=json.load(sys.stdin)
print('running', d['running'], '| segmenter', d['segmenter'])
print('推流', d['stream_fps'], 'fps | 推理', d['infer_fps'], 'fps | 单帧', d['infer_ms_median'], 'ms')
print('帧大小', round(d['jpeg_bytes']/1024), 'KB | 清晰度', d['sharpness'])"

# 2. 取一帧看画面
curl -s http://127.0.0.1:8000/live/snapshot -o /tmp/snap.jpg && ls -lh /tmp/snap.jpg

# 3. 从局域网另一台机器验证（模拟手机）
curl -s --max-time 6 http://<树莓派IP>:8000/live/stream -o /tmp/s.bin
python3 -c "d=open('/tmp/s.bin','rb').read(); print('帧数', d.count(b'\xff\xd8\xff'))"
```

第 3 步很关键。本机 curl 通不代表手机能连，反过来也一样——CORS 与监听地址是两个独立问题。

现场分辨率建议 1280×720（`CAMERA_WIDTH` / `CAMERA_HEIGHT`）。1080p 下单帧 JPEG 约 150–160 KB，Pi 的编码开销和客户端解码开销都要翻倍；720p 降到 40–50 KB，实测推理帧率反而从 2.93 升到 3.35（编码让出的 CPU 给了推理）。

### 5. 摄像头调色与对焦

这颗 IMX219 有两个必须先处理的现场问题：

**红蓝通道反了。** `picamera2` 申请 `main={"format": "BGR888"}` 在 Pi 5 的 PiSP 上不报错，但实际给的是反序数组，表现为手指拍出来发蓝紫、白纸发青。开 `CAMERA_BGR_SWAP=1` 修掉。

判断方法：拿画面里的已知中性色（白纸、白边）算三通道均值，正常应接近相等；或者拍手，肤色必然 R > G > B，蓝最高就是通道反了。**不要用整帧均值判断**——绿叶占满画面时结论会完全反过来。

**不能自动对焦。** `rpicam-hello --list-cameras` 报 `imx219`，固定焦距模组，`camera_controls` 里没有 `AfMode` 这类项。只能物理拧镜筒，目标距镜头 30–50 cm。用 `/live/status` 的 `sharpness` 找合焦点：失焦时个位数，合焦到 250 以上（中心 60% 区域、缩 1/4 口径）。

```bash
while :; do curl -s http://127.0.0.1:8000/live/status \
  | python3 -c "import json,sys;print(round(json.load(sys.stdin)['sharpness'],1))"; sleep 1; done
```

### 6. 云端模型 Key

```bash
sudo nano /etc/daoan-medintel.env       # LLM_API_KEY / LLM_MODEL
sudo systemctl restart daoan-medintel
```

验证：

```bash
curl -s http://127.0.0.1:8000/api/health | python3 -m json.tool
curl -s -X POST http://127.0.0.1:8000/live/llm/test -H "Content-Type: application/json" -d '{}'
```

看 `modules.llm`：`enabled` 为 `true` 且 `chain` 非空才算生效。`enabled` 仍是 `false` 说明 Key 没读到，先查 `/etc/daoan-medintel.env` 权限和 `EnvironmentFile` 那行。

手机端也能配：设置 → 文本模型，填完点「保存并生效」即热更新，不重启服务。写入 `data/llm.json`（0600），优先级高于环境变量。要在手机上改，得先设 `LIVE_TOKEN` 并把同一串口令填到「设备连接 → 访问口令」；没设口令时只允许树莓派本机改，否则同网段谁能改 `base_url`，谁就能把已存的 Key 收到自己服务器上。

**推理型模型（`deepseek-flash`）的预算不能给太小。** `reasoning_content` 和正文共用 `max_tokens`，700 会让正文一个字都出不来，表现是每次拍照都静默降级成规则模板。拍摄解读已固定用 1600 起。

**`VLM_API_KEY` 建议等离线分类上了深度模型再填。** 灰区是 `0.40–0.60`，规则基线的置信度经常落进来，一填几乎每张图都会下云端（单张 2–3 秒、两三分钱）。

### 7. 桌面图标

```bash
cp deploy/daoan-medintel.desktop ~/Desktop/
chmod +x ~/Desktop/daoan-medintel.desktop
cp deploy/daoan-medintel.desktop ~/.local/share/applications/
```

`scripts/launch.sh` 做四件事：

1. 探 `/api/health`，服务在跑就只开窗口接上去（`main.py --attach`）
2. 没跑才完整启动
3. 套 `flock`，防止连点起两份后端抢 8000 端口
4. 日志写 `data/desktop.log`，失败弹桌面通知

---

## 三、环境变量

| 变量 | 默认 | 说明 |
|---|---|---|
| `HOST` / `PORT` | `0.0.0.0` / `8000` | 监听地址与端口 |
| `DEBUG` | `0` | 打开调试日志 |
| `HEADLESS` | `0` | `1` 时 `start.sh` 强制无窗口 |
| `VENV_DIR` | `<root>/.venv` | 虚拟环境路径 |
| `MODEL_PATH` | `backend/models/rice_cls.onnx` | 视觉权重路径 |
| `VISION_MODE` | `auto` | `auto` / `onnx` / `heuristic` / `mock` |
| `CONFIDENCE_THRESHOLD` | `0.60` | 低于此值判拒识 |
| `REVIEW_LOW` / `REVIEW_HIGH` | `0.40` / `0.60` | 灰区，落在区间内才送云端复核 |
| `MAX_UPLOAD_MB` | `8` | 上传大小上限 |
| `CAMERA_MODE` | `auto` | `auto` / `picamera2` / `cli` / `mock` / `off` |
| `CAMERA_INDEX` | `0` | 双目 0=左 1=右 |
| `CAMERA_WIDTH` / `CAMERA_HEIGHT` | `1920` / `1080` | 采集分辨率 |
| `CAMERA_BGR_SWAP` | `0` | 画面红蓝反了才开。Pi 5 + PiSP 上申请 BGR888 通常要给 `1` |
| `CAMERA_AWB` | `auto` | 白平衡：`auto` / `indoor` / `daylight` / `fluorescent` / `tungsten` / `cloudy` / `off` |
| `CAMERA_COLOUR_GAINS` | 空 | 手动增益 `"R,B"`，填了自动关闭自动白平衡 |
| `LIVE_ENABLED` | `1` | `0` 时完全不挂 `/live` 路由 |
| `LIVE_MODEL_PATH` | `backend/models/rice_seg.onnx` | 分割权重路径 |
| `LIVE_MODEL_KIND` | `auto` | `auto` / `ultralytics` / `onnx` / `mock` |
| `LIVE_CONF` / `LIVE_IOU` | `0.25` / `0.45` | 置信度与 NMS 阈值 |
| `LIVE_IMGSZ` | `640` | 固定值，改小会报维度不匹配（导出时 `dynamic=False`） |
| `LIVE_STREAM_FPS` | `20` | 推流帧率上限 |
| `LIVE_INFER_FPS` | `6` | 推理频率上限。Pi 5 实际到不了 6，设再高也没用 |
| `LIVE_JPEG_QUALITY` | `78` | MJPEG 质量 |
| `LIVE_MAX_INSTANCES` | `20` | 单帧最多返回多少个实例 |
| `LIVE_TOKEN` | 空 | 实时接口口令；空则 `stream`/`ws` 也不校验，对外暴露前必须设 |
| `LIVE_DEMO_IMAGE` | 空 | 无摄像头时的演示图，留空用 `public/demo/demo-leaf.jpg` |
| `LLM_API_KEY` | 空 | 云端主供应商 Key，空则整层不启用 |
| `LLM_PROVIDER` / `LLM_BASE_URL` / `LLM_MODEL` | `qwen` / 百炼兼容端点 / `qwen-plus` | 主供应商 |
| `LLM_BACKUP_PROVIDER` / `_BASE_URL` / `_MODEL` / `_API_KEY` | DeepSeek | 备用供应商 |
| `LLM_TIMEOUT` | `8` | 单次请求超时（秒） |
| `VLM_API_KEY` / `VLM_MODEL` | 空 / `qwen3-vl-plus` | 灰区复核用 |
| `AUTH_REQUIRED` | `0` | `1` 时未带 token 一律 401 |
| `AUTH_SECRET` | 开发默认值 | **上线必须改**，否则 token 可伪造 |
| `AUTH_TTL` | `28800` | token 有效期（秒） |
| `RATE_LIMIT_PER_MIN` | `120` | 普通接口限流 |
| `LOGIN_RATE_LIMIT_PER_MIN` | `10` | 登录限流 |

---

## 四、故障排查

### 摄像头拍不出图

按顺序查，能覆盖九成情况：

```bash
rpicam-still --list-cameras          # 1. 硬件认没认到
groups | grep video                  # 2. 权限
sudo systemctl stop daoan-medintel   # 3. 有没有进程占着
rpicam-still -n -t 1000 -o /tmp/t.jpg && ls -l /tmp/t.jpg
sudo systemctl start daoan-medintel
```

**Pi 5 不支持 CSI 带电插拔。** 线插好后必须重启，`camera_auto_detect` 只在开机时扫一遍。插着线热重启也不一定认，断电再上电最稳。

`rpicam-still` 和 `picamera2` 不能同时占用。服务在跑的时候命令行拍照失败是正常的。

### 能拍但画面全黑

先排除环境因素：夜间无光、镜头对着桌面。用长曝光验证 sensor 本身：

```bash
rpicam-still -n -t 5000 --shutter 200000 -o /tmp/long.jpg
```

能出图说明 sensor 没坏，问题在曝光或对焦。

### 诊断返回 400「画面模糊」

`blurVariance` 低于 55 判糊。用调焦工具区分「没对上焦」和「镜头根本不能调」：

```bash
.venv/bin/python scripts/focus_assist.py --image /tmp/t.jpg
.venv/bin/python scripts/focus_sweep.py --seconds 30
```

分块锐度里最锐的一块都低（实测 64，合格叶片 779），说明是光学失焦，不是构图问题。检查镜头保护膜是否撕掉；imx219 没有对焦马达，23 项控制里没有一项跟 focus 相关，只能手拧或换 Camera Module 3（带 AF，代码不用改）。

### 摄像头静默降级成命令行

日志里出现 `picamera2 不可用（numpy.dtype size changed）`，或者 `/live/status` 的 `stream.backend` 是 `cli` 而不是 `picamera2`，先查 numpy 版本：

```bash
cd ~/DaoAn-MedIntel && .venv/bin/python -c "import numpy,cv2,picamera2;print(numpy.__version__)"
```

被其他包装到 2.x 时，`import cv2` 会直接崩，`picamera2` 报 ABI 错误，摄像头自动落到 `rpicam` 命令行兜底——不报错、能出图，只是每次拍照要起一个子进程，慢且不能连续取帧。

```bash
.venv/bin/pip install "numpy>=1.26,<2"
sudo systemctl restart daoan-medintel
```

`requirements.txt` 里明写了 `<2`（simplejpeg 按 numpy 1.x ABI 编译），装依赖时别用 `--upgrade` 把其他包带上去。

### 本机 curl 正常，手机连不上

分两个原因查：

1. **CORS。** Flutter Web 版的页面可能托管在另一台机器上，请求 `http://<pi>:8000` 属于跨源。只放行 `localhost` 时，浏览器会拦掉所有请求，而 `curl` 不受 CORS 约束，看起来就像「后端是好的」。`build.py` 已用正则放行私网三段（`10/8`、`192.168/16`、`172.16/12`）。
2. **地址指错。** 客户端默认从 `Uri.base.host` 推地址，页面在笔记本上就会连笔记本的 8000。构建时用 `--dart-define=API_BASE_URL=http://<pi>:8000` 覆盖。

### 推流正常但一个病斑都不报

按这个顺序排除，不要先怀疑模型：

```bash
# 1. 画面本身能不能用：亮度、清晰度
curl -s http://127.0.0.1:8000/live/snapshot?overlay=0 -o /tmp/f.jpg
.venv/bin/python -c "
import cv2
im=cv2.imread('/tmp/f.jpg'); g=cv2.cvtColor(im,cv2.COLOR_BGR2GRAY)
print('亮度', round(float(g.mean()),1), '清晰度', round(float(cv2.Laplacian(g,cv2.CV_64F).var()),1))"
```

亮度低于 20 是没光，清晰度低于 100 是失焦。这两个不解决，模型看到的就是一片色块。

```bash
# 2. 模型本身有没有问题：用同一张病叶图直连
.venv/bin/python -c "
import sys; sys.path.insert(0,'.')
import cv2
from backend.live.segmenter import build_segmenter
img=cv2.imread('public/demo/demo-blast.jpg')
s=build_segmenter('onnx','backend/models/rice_seg.onnx',0.35,0.45,640)
for i in sorted(s.infer(img).instances, key=lambda x:-x.conf)[:3]:
    print(i.name, round(i.conf,2), round(i.area,3))"
```

能报出 3 处稻瘟病（0.78 / 0.70 / 0.50）说明模型和权重都正常，问题在镜头前的画面。

```bash
# 3. 推理真的在跑吗
curl -s http://127.0.0.1:8000/live/status | python3 -c "
import json,sys;d=json.load(sys.stdin);print(d['infer_fps'],'fps',d['infer_ms_median'],'ms',d['errors'],'errors')"
```

Pi 5 上 2.9–3.4 fps、295–350 ms 是正常水平，不是故障。如果看到 0.0x fps，那是旧版本的指标口径 bug（用样本数除以开机秒数），升级到当前版本即可。

### 画面卡、客户端 CPU 高

先确认推理在不在跑本机：

```bash
ps -Ao pcpu,pid,command -r | head -5          # 谁在吃 CPU
lsof -nP -iTCP:8000 -sTCP:LISTEN              # 8000 端口是本机还是远端
```

如果这台机器上同时留着一份后端（比如调试时起的 `uvicorn backend.app:app`），它会自己开着摄像头跑完整管线，白吃一个核。杀掉它，只留树莓派那一份。

分辨率也会直接影响客户端：1080p/20fps 的 MJPEG 解码要 40% 左右的 CPU，720p 降到 11–17%。

### 窗口创建成功但不显示

pywebview 在某些环境下默认后端选错，现象是「点了没反应」，`wmctrl -l` 里查不到窗口。

代码里已显式指定 `gui="gtk"`。如果还是不行，手动验证：

```bash
export DISPLAY=:0 XAUTHORITY=$HOME/.Xauthority
.venv/bin/python -c "
import webview
webview.create_window('T', 'http://127.0.0.1:8000/', width=800, height=600)
webview.start(gui='gtk')
"
```

同时开一个终端跑 `DISPLAY=:0 wmctrl -l` 看窗口有没有进列表。

### 窗口尺寸不对

`main.py` 通过 gi Gdk 取主屏尺寸，按屏幕减边距取小值。如果 `xrandr` 里只有一个 `320x480` 的虚拟输出，说明当前没接显示器（或走的是 VNC 默认分辨率），窗口会被挤变形。接 HDMI 显示器后重新打开即可。

### 端口被占

```bash
ss -ltnp | grep 8000
```

`main.py` 启动前会用 `connect_ex` 探端口，被占时给出提示而不是直接抛栈。桌面图标连点两次时，`launch.sh` 的 flock 会拦住第二次，只开窗口不开新后端。

### systemctl stop 卡住

窗口模式不接管信号。如果服务是在有 `DISPLAY` 的环境下用窗口模式起的，`systemctl stop` 要等 `TimeoutStopSec`（20s）才退。systemd 场景下 `start.sh` 会加 `--no-window`，正常应该秒退。

### 中文显示成方块

```bash
sudo apt install fonts-noto-cjk
fc-list :lang=zh | head
```

前端字体栈里已经带 `"Noto Sans CJK SC"`，缺字体时才会退到方块。

---

## 五、升级与回滚

### 从开发机推一份新版本

仓库里不含 `.onnx`，模型要单独传；`data/` 也不能被覆盖（里面有数据库和手机端填的模型配置）。

```bash
# 1. 先在树莓派上停服务并备份
ssh xwj@<pi> 'sudo systemctl stop daoan-medintel && cp -a ~/DaoAn-MedIntel ~/DaoAn-MedIntel.bak-$(date +%Y%m%d-%H%M)'

# 2. 只同步代码与静态资源，排除运行期数据
rsync -az --exclude '.git' --exclude '.venv' --exclude 'data/' --exclude 'datasets/' \
  --exclude '__pycache__' --exclude '*.pyc' --exclude 'node_modules' --exclude 'build/' \
  backend public scripts main.py requirements-train.txt deploy docs \
  xwj@<pi>:/home/xwj/DaoAn-MedIntel/

# 3. 权重单独传（13 MB，不走 git）
scp backend/models/rice_seg.onnx backend/models/rice_seg.json xwj@<pi>:/home/xwj/DaoAn-MedIntel/backend/models/

# 4. 起服务并验证
ssh xwj@<pi> 'sudo systemctl start daoan-medintel && sleep 12 && curl -s http://127.0.0.1:8000/live/status'
```

### 在树莓派上原地更新

```bash
cd ~/DaoAn-MedIntel
git pull --ff-only
source .venv/bin/activate && pip install -r backend/requirements.txt
# 前端有改动才需要
rsync -az <dev>:<path>/dist/ ./dist/
sudo systemctl restart daoan-medintel
curl -s http://127.0.0.1:8000/api/health | python3 -m json.tool
```

数据库是 SQLite，升级不会清表。真要回滚：

```bash
git log --oneline -10        # 找到目标提交
git checkout <sha>
sudo systemctl restart daoan-medintel
```

或者直接回退到备份目录：

```bash
sudo systemctl stop daoan-medintel
mv ~/DaoAn-MedIntel ~/DaoAn-MedIntel.broken
mv ~/DaoAn-MedIntel.bak-<时间戳> ~/DaoAn-MedIntel
sudo systemctl start daoan-medintel
```

`data/daoan.db` 不在版本控制里，回滚代码不影响已有诊断记录。要重置就停服务后删掉 `data/daoan.db`，下次启动会重新建表并写入种子数据。

---

## 六、备份

需要备份的有四样：

| 路径 | 内容 |
|---|---|
| `data/daoan.db` | 诊断记录、用户、审计日志 |
| `data/llm.json` | 手机端填的文本模型配置（含 Key） |
| `/etc/daoan-medintel.env` | 环境变量与 Key |
| `/etc/systemd/system/*.service` | 两个自启单元（仓库里有副本） |

```bash
sqlite3 data/daoan.db ".backup '/tmp/daoan-$(date +%F).db'"
```

SQLite 开的是 WAL 模式，直接 `cp` 可能拿到不一致的快照，用 `.backup` 或先停服务。

---

## 七、树莓派展示端（Flutter Linux 原生应用）

屏幕是 3.5 寸 SPI 屏，X11 下固定 320×480。桌面入口与开机自启都指向
Flutter 原生应用，不再用浏览器窗口套 Web 版。

### 首次构建

Flutter 官方 Linux SDK 只有 x64，树莓派是 arm64，要在 Pi 本机装社区版框架源码：

```bash
# 系统依赖
sudo apt install clang cmake ninja-build pkg-config libgtk-3-dev \
  liblzma-dev libstdc++-12-dev libglu1-mesa xz-utils unzip zip \
  fonts-noto-cjk fonts-wqy-zenhei
sudo sed -i 's/^# *zh_CN.UTF-8 UTF-8/zh_CN.UTF-8 UTF-8/' /etc/locale.gen
sudo locale-gen

# 一键构建 + 安装自启（脚本在 deploy/ 里）
bash deploy/build_kiosk_pi.sh
```

脚本做四件事：从清华镜像克隆 3.47.7 框架源码（首次约 5 分钟）、
`flutter precache --linux` 拉 arm64 engine、`flutter build linux --release`
并注入 `API_BASE_URL=http://127.0.0.1:8000`、安装 `daoan-kiosk-app.service`。

国内镜像环境变量写在脚本里，不要删：`FLUTTER_STORAGE_BASE_URL` 指向
`storage.flutter-io.cn`，`PUB_HOSTED_URL` 指向 `pub.flutter-io.cn`，
Pi 直连 `storage.googleapis.com` 与 GitHub 不通。

### 关键适配

| 问题 | 处理 |
|---|---|
| 卡片超出屏幕右侧 | `home_page.dart` 把外层算好的 `contentWidth` 传给 `_CardGrid`，不再用 `Column` 放松后的 1060 宽 |
| 汉字显示成方块 | Linux 下主题指定 `fontFamily: 'Noto Sans CJK SC'`；仅装字体不够，Flutter 不会自动回退 |
| 底部用户条挤成竖排 | 宽度 < 400 时只留设置图标，问候语保持一行 |
| 标题栏吃掉高度 | `my_application.cc` 去掉装饰并 `gtk_window_fullscreen` |

### 日常使用

```bash
systemctl status daoan-kiosk-app     # 展示端
sudo systemctl restart daoan-kiosk-app
```

桌面图标 `~/Desktop/daoan-medintel.desktop` 直接指向
`build/linux/arm64/release/bundle/daoan_live`，`StartupWMClass` 是
`com.daoan.daoan_live`。后端、Wi-Fi、展示端三个服务都设为开机自启，
重启后Pi 会自己连 Yukiho、起后端、全屏进首页。
