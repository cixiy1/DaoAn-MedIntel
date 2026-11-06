# 部署与运维

## 三种形态

| 形态 | 启动方式 | 窗口 | 适用 |
|---|---|---|---|
| 开发机 | `python main.py --dev` | 有 | 改前端，vite 热更新 |
| 桌面现场 | 双击桌面图标 / `python main.py --kiosk` | 有，可全屏 | 触摸屏、演示 |
| 无头服务 | `scripts/start.sh`（`HEADLESS=1`）/ systemd | 无 | 树莓派常驻 |

三者共用同一份代码，差别只在启动参数和环境变量。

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

### 3. systemd 常驻

仓库里的 `deploy/daoan-medintel.service` 是模板，`User` 和 `WorkingDirectory` 必须改成实际值：

```bash
sudo cp deploy/daoan-medintel.service /etc/systemd/system/
sudo nano /etc/systemd/system/daoan-medintel.service
#   User=xwj
#   WorkingDirectory=/home/xwj/DaoAn-MedIntel
#   ExecStart=/home/xwj/DaoAn-MedIntel/scripts/start.sh

sudo systemctl daemon-reload
sudo systemctl enable --now daoan-medintel
```

**模板里没有 `EnvironmentFile`。** 要用环境变量（云端 Key、阈值等）必须自己加：

```bash
sudo systemctl edit --full daoan-medintel
# 在 [Service] 段加一行：
# EnvironmentFile=-/etc/daoan-medintel.env
```

前面的 `-` 表示文件不存在也不报错。加完 `daemon-reload` 再重启。

### 4. 云端模型 Key

```bash
sudo cp deploy/env.example /etc/daoan-medintel.env
sudo chmod 600 /etc/daoan-medintel.env
sudo nano /etc/daoan-medintel.env       # 填 LLM_API_KEY / VLM_API_KEY
sudo systemctl restart daoan-medintel
```

验证：

```bash
curl -s http://127.0.0.1:8000/api/health | python3 -m json.tool
```

看 `modules.llm`：`enabled` 为 `true` 且 `chain` 非空才算生效。`enabled` 仍是 `false` 说明 Key 没读到，先查 `/etc/daoan-medintel.env` 权限和 `EnvironmentFile` 那行。

**`VLM_API_KEY` 建议等本地视觉模型上了再填。** 灰区是 `0.40–0.60`，规则基线的置信度经常落进来，一填几乎每张图都会下云端（单张 2–3 秒、两三分钱）。

### 5. 桌面图标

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
| `CAMERA_BGR_SWAP` | `0` | 画面红蓝反了才开 |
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

`data/daoan.db` 不在版本控制里，回滚代码不影响已有诊断记录。要重置就停服务后删掉 `data/daoan.db`，下次启动会重新建表并写入种子数据。

---

## 六、备份

需要备份的只有两样：

| 路径 | 内容 |
|---|---|
| `data/daoan.db` | 诊断记录、用户、审计日志 |
| `/etc/daoan-medintel.env` | 云端 Key 与配置 |

```bash
sqlite3 data/daoan.db ".backup '/tmp/daoan-$(date +%F).db'"
```

SQLite 开的是 WAL 模式，直接 `cp` 可能拿到不一致的快照，用 `.backup` 或先停服务。
