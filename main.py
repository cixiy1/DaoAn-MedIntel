#!/usr/bin/env python3
"""稻安智医 · 程序入口。

一条命令拉起整套系统：
  1. 装配后端模块（视觉 / 知识 / 数据 / 安全）→ 生成 FastAPI 应用
  2. 起 HTTP 服务；`--dev` 时另起一个 vite 前端进程，否则直接托管 dist/
  3. 开窗口：装了 pywebview 用原生窗口，没装回落系统浏览器
  4. 窗口关闭或 Ctrl+C 时，按序回收前端进程与后端服务

用法：
  python main.py                  # 生产：托管 dist/ + 原生窗口（无 pywebview 则开浏览器）
  python main.py --dev            # 开发：起 vite 热更新 + 窗口指向 5173
  python main.py --no-window      # 无界面：树莓派 systemd / 只做后端服务
  python main.py --kiosk          # 全屏窗口（现场演示、触摸屏）
  python main.py --port 8011      # 换端口（8000 被占用时）
  python main.py --check          # 只装配并打印模块信息，不起服务
  python main.py --doctor         # 环境自检（Python/依赖/窗口/摄像头/目录/端口）
  python main.py --shot a.jpg     # 用 CSI 摄像头拍一张存盘后退出（验硬件用）
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.build import create_app  # noqa: E402
from backend.config import Settings, load_settings  # noqa: E402
from backend.container import Container, build_container  # noqa: E402

APP_TITLE = "稻安智医 · DaoAn MedIntel"
log = logging.getLogger("daoan")

_STOP = threading.Event()


def install_signal_handlers() -> None:
    """SIGTERM（systemd / kill）也走正常退出流程，否则前端子进程会残留。"""
    import signal

    def handler(signum, _frame):
        log.info("收到信号 %s，开始退出", signum)
        _STOP.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, handler)
        except (ValueError, AttributeError):  # 非主线程 / 平台不支持
            pass


# ---------------------------------------------------------------------------
# 启动步骤
# ---------------------------------------------------------------------------
def port_available(port: int) -> bool:
    """先连一下判断有没有人在听，再尝试绑定兜底。

    不能只靠 bind + SO_REUSEADDR：macOS 上已有监听 socket 时绑定依然成功，
    会把冲突漏过去。
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(0.3)
        if probe.connect_ex(("127.0.0.1", port)) == 0:
            return False
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        # 这一步只兜底：TIME_WAIT 不该算占用，所以照样开 REUSEADDR；
        # 真正的“有人在听”由上一步 connect_ex 判断。
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("0.0.0.0", port))
            return True
        except OSError:
            return False


def start_backend(settings: Settings, container: Container):
    """在后台线程里跑 uvicorn，主线程留给窗口。"""
    import uvicorn

    app = create_app(container)
    config = uvicorn.Config(
        app,
        host=settings.host,
        port=settings.port,
        log_level="info" if settings.debug else "warning",
        access_log=False,
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, name="uvicorn", daemon=True)
    thread.start()

    deadline = time.time() + 15
    while time.time() < deadline:
        if getattr(server, "started", False):
            return server, thread
        if not thread.is_alive():
            raise RuntimeError("后端线程已退出，检查依赖是否装全、端口是否被占")
        time.sleep(0.05)
    raise RuntimeError("后端启动超时（15s）")


def start_frontend(settings: Settings) -> subprocess.Popen:
    """起 vite 开发服务器进程。前端进程独立，退出时一并回收。"""
    if not (Path(settings.frontend_dir) / "package.json").is_file():
        raise RuntimeError(f"前端工程不存在：{settings.frontend_dir}")
    manager = shutil.which("pnpm") or shutil.which("npm")
    if not manager:
        raise RuntimeError("未找到 pnpm / npm，--dev 需要 Node 环境；生产模式不需要")

    env = {
        **os.environ,
        "API_TARGET": f"http://127.0.0.1:{settings.port}",
    }
    cmd = [
        manager, "exec", "vite",
        "--host", "127.0.0.1",  # 显式绑 IPv4：macOS 的 localhost 可能落到 ::1，窗口会连不上
        "--port", str(settings.dev_server_port),
        "--strictPort",
    ]
    log.info("启动前端进程：%s", " ".join(cmd))
    return subprocess.Popen(cmd, cwd=settings.frontend_dir, env=env)


def stop_frontend(proc: Optional[subprocess.Popen]) -> None:
    if proc is None or proc.poll() is not None:
        return
    log.info("回收前端进程 PID=%s", proc.pid)
    proc.terminate()
    try:
        proc.wait(timeout=8)
    except subprocess.TimeoutExpired:
        proc.kill()


def wait_http(url: str, timeout: float = 15.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1.5) as resp:
                if resp.status < 500:
                    return True
        except (urllib.error.URLError, OSError):
            pass
        time.sleep(0.2)
    return False


def detect_webview() -> tuple[bool, str]:
    """判断能不能真的开窗口，返回 (可用, 原因)。

    只 import 成功不够：Linux 上 pywebview 还要 PyGObject(gi) + WebKit2，
    而且 venv 不带 --system-site-packages 时看不到系统装的 gi。这些都要提前查，
    否则会在 create_window 阶段才炸。
    """
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY") or sys.platform == "darwin"):
        return False, "无图形环境（DISPLAY / WAYLAND_DISPLAY 均为空）"
    try:
        import webview  # noqa: F401
    except Exception as exc:
        return False, f"pywebview 不可用（{exc.__class__.__name__}: {exc}）"
    if sys.platform.startswith("linux"):
        try:
            import gi  # noqa: F401
        except Exception:
            return False, (
                "缺少 PyGObject(gi)：先 apt install python3-gi gir1.2-webkit2-4.1，"
                "并用 python3 -m venv --system-site-packages 建环境"
            )
        try:
            gi.require_version("WebKit2", "4.1")
            from gi.repository import WebKit2  # noqa: F401
        except Exception:
            return False, "缺少 WebKit2 4.1 运行库（apt install gir1.2-webkit2-4.1）"
    return True, "ok"


def screen_size() -> tuple[int, int] | None:
    """取主显示器分辨率。树莓派上接了不同尺寸的屏，窗口写死 1280x880 会溢出。"""
    if not sys.platform.startswith("linux"):
        return None
    try:
        import gi

        gi.require_version("Gdk", "3.0")
        from gi.repository import Gdk

        display = Gdk.Display.get_default()
        if display is None:
            return None
        monitor = display.get_primary_monitor() or display.get_monitor(0)
        if monitor is None:
            return None
        geo = monitor.get_geometry()
        if geo.width < 200 or geo.height < 200:
            return None
        return int(geo.width), int(geo.height)
    except Exception:
        return None


def window_size() -> tuple[int, int]:
    """按屏幕留出边框与任务栏空间，最大不超过设计尺寸 1280x880。"""
    size = screen_size()
    if not size:
        return 1280, 880
    sw, sh = size
    return min(1280, max(480, sw - 24)), min(880, max(420, sh - 76))


def open_window(url: str, kiosk: bool = False) -> str:
    """优先原生窗口；不可用时退回系统浏览器。返回 'window' / 'browser'。

    注意：原生窗口跑在 Cocoa/GTK 的原生事件循环里，主线程被占住，Python 的
    信号处理函数要等循环退出才会执行。所以带窗口运行时**不能**接管 SIGTERM，
    否则 kill 会一直挂到 systemd 的 TimeoutStopSec。这里保持默认信号行为：
    收到信号进程立即终止，窗口随之关闭。
    """
    ok, reason = detect_webview()
    if not ok:
        return _open_browser(url, reason)

    try:
        import webview  # type: ignore

        width, height = window_size()
        webview.create_window(APP_TITLE, url, width=width, height=height, fullscreen=kiosk)
        if sys.platform.startswith("linux"):
            # Linux 上 pywebview 会按已安装的绑定自选后端。实测这台 Pi 上默认后端
            # 能 create_window 却不把窗口映射出去（wmctrl 里查不到），显式指定
            # GTK 才有窗口。是 GTK 可用性在 detect_webview 里已经查过了。
            webview.start(gui="gtk")  # 阻塞，直到窗口关闭
        else:
            webview.start()  # 阻塞，直到窗口关闭
        return "window"
    except Exception as exc:  # 后端初始化失败（缺 GTK、驱动异常等）不该拖垮整个服务
        return _open_browser(url, f"窗口初始化失败（{exc.__class__.__name__}: {exc}）")


def _open_browser(url: str, reason: str) -> str:
    log.warning("%s；改用系统浏览器打开 %s", reason, url)
    install_signal_handlers()  # 浏览器模式主线程空闲，可以正常走优雅退出
    import webbrowser

    if not webbrowser.open(url):
        log.warning("系统浏览器也打不开（多为无桌面环境），服务仍在运行：%s", url)
    return "browser"


def webview_available() -> bool:
    return detect_webview()[0]


def wait_until_stopped(server) -> None:
    """无窗口 / 浏览器模式下的阻塞点：收到信号或服务停掉才返回。"""
    while not _STOP.is_set() and not getattr(server, "should_exit", False):
        time.sleep(0.3)


# ---------------------------------------------------------------------------
# 环境自检（树莓派上先跑这个，缺什么一眼看到）
# ---------------------------------------------------------------------------
def _pkg_version(name: str) -> str:
    from importlib.metadata import PackageNotFoundError, version

    try:
        return version(name)
    except PackageNotFoundError:
        return "未安装"


def _pad(text: str, width: int) -> str:
    """按显示宽度补齐（中日韩字符占两列），让自检表格对齐。"""
    shown = sum(2 if ord(ch) > 127 else 1 for ch in text)
    return text + " " * max(1, width - shown)


def _camera_service(settings: Settings):
    from backend.services.camera import build_camera

    return build_camera(
        settings.camera_mode,
        settings.camera_width,
        settings.camera_height,
        demo_path=settings.demo_image_path,
        bgr_swap=settings.camera_bgr_swap,
    )


def take_photo(settings: Settings, path: str, index: int) -> int:
    """命令行拍一张：树莓派上不动界面就能验证 CSI 模组是否真的能用。"""
    from backend.services.camera import CameraUnavailable

    camera = _camera_service(settings)
    status = camera.status()
    if not status["available"]:
        print(f"[!!] 摄像头不可用：{status['hint']}")
        return 1
    try:
        shot = camera.capture(index)
    except CameraUnavailable as exc:
        print(f"[!!] 拍照失败：{exc}\n     {exc.hint}".rstrip())
        return 1

    out = Path(path).expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(shot.data)
    note = "（演示图，未检测到 CSI 硬件）" if shot.synthetic else ""
    print(
        f"[ok] {out} · {shot.width}x{shot.height} · {len(shot.data) // 1024} KB · "
        f"{shot.elapsed_ms} ms · {shot.backend} cam{shot.index} {shot.model}{note}"
    )
    return 0


def doctor(settings: Settings) -> int:
    import platform
    import sqlite3

    checks: list[tuple[str, bool, str]] = []

    py = platform.python_version()
    bits = platform.architecture()[0]
    machine = platform.machine()
    checks.append(("Python", sys.version_info >= (3, 11), f"{py} ({bits})"))
    checks.append(("平台", True, f"{platform.system()} {machine}"))

    # 32 位系统上 onnxruntime / numpy 没有轮子，装了也用不了，先把话说清楚
    if machine in ("armv7l", "armv6l", "i386", "i686"):
        checks.append(
            ("系统位数", False, f"{machine}：必须用 64 位系统（树莓派装 Raspberry Pi OS 64-bit）")
        )
    elif bits != "64bit":
        checks.append(("系统位数", False, f"{bits}：需要 64 位"))
    else:
        checks.append(("系统位数", True, bits))

    ok, reason = detect_webview()
    headless = not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))
    checks.append(("图形窗口", ok, reason if not ok else "可用"))
    if headless and not ok:
        checks.append(("提示", True, "无桌面环境，用 --no-window（systemd 场景正常）"))

    for pkg, label in (
        ("fastapi", "FastAPI"),
        ("uvicorn", "uvicorn"),
        ("python-multipart", "python-multipart"),
        ("pywebview", "pywebview"),
        ("numpy", "numpy"),
        ("pillow", "Pillow"),
        ("onnxruntime", "onnxruntime"),
    ):
        v = _pkg_version(pkg)
        checks.append((label, v != "未安装", v))

    dist_ok = os.path.isfile(os.path.join(settings.dist_dir, "index.html"))
    checks.append(("前端 dist/", dist_ok, settings.dist_dir if dist_ok else "缺 index.html，先 pnpm build"))

    try:
        os.makedirs(settings.data_dir, exist_ok=True)
        probe = os.path.join(settings.data_dir, ".write_test")
        with open(probe, "w", encoding="utf-8") as fh:
            fh.write("ok")
        os.remove(probe)
        writable = True
    except OSError as exc:
        writable = False
        checks.append(("数据目录", False, f"{settings.data_dir} 不可写：{exc}"))
    if writable:
        checks.append(("数据目录", True, settings.data_dir))
    checks.append(("SQLite", True, sqlite3.sqlite_version))

    from backend.services.vision import build_vision

    vision = build_vision(settings.model_path, settings.confidence_threshold, settings.vision_mode)
    vision_name = getattr(vision, "name", type(vision).__name__)
    if vision_name.startswith("onnx"):
        checks.append(("视觉层", True, f"ONNX 权重 · {settings.model_path}"))
    else:
        checks.append(("视觉层", True, f"{vision_name}（未加载深度权重，颜色+形态基线）"))

    checks.append(
        (
            "鉴权",
            True,
            "开启，/api/* 需登录" if settings.auth_required else "关闭（演示态；AUTH_REQUIRED=1 开启）",
        )
    )

    if settings.llm_api_key:
        detail = f"{settings.llm_model}"
        if settings.llm_backup_api_key:
            detail += f" + 备 {settings.llm_backup_model}"
        if settings.vlm_api_key:
            detail += f" + 复核 {settings.vlm_model}"
        checks.append(("云端模型", True, detail))
    else:
        checks.append(("云端模型", True, "未配 Key → 问答走本地模板（不影响诊断）"))

    cam_status = _camera_service(settings).status()
    if cam_status["available"]:
        detail = f"{cam_status['backend']} · {len(cam_status['cameras'])} 路 · {cam_status['resolution']}"
        if cam_status["synthetic"]:
            detail = f"{detail}（演示图，未检测到 CSI 硬件）"
        checks.append(("摄像头", True, detail))
    else:
        checks.append(("摄像头", False, cam_status["hint"] or "不可用"))

    port_ok = port_available(settings.port)
    checks.append((f"端口 {settings.port}", port_ok, "可用" if port_ok else "被占用，用 --port 换"))

    manager = shutil.which("pnpm") or shutil.which("npm")
    checks.append(("Node/pnpm", True, manager or "未安装（仅 --dev 需要）"))

    print(f"\n{APP_TITLE} · 环境自检\n" + "=" * 52)
    for label, passed, detail in checks:
        print(f"{'[ok]  ' if passed else '[!!]  '}{_pad(label, 18)}{detail}")
    print("=" * 52)

    blocking = [c for c in checks if not c[1]]
    if blocking:
        print(f"发现 {len(blocking)} 项问题，按上面提示处理。")
        return 1
    print("全部通过，可以 python main.py 启动。")
    return 0


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def run(args: argparse.Namespace) -> int:
    settings = load_settings(host=args.host, port=args.port, debug=True if args.debug else None)

    if args.doctor:
        return doctor(settings)

    if args.check:
        container = build_container(settings)
        print(json.dumps(container.describe(), ensure_ascii=False, indent=2))
        return 0

    if args.shot:
        index = settings.camera_index if args.camera_index is None else args.camera_index
        return take_photo(settings, args.shot, index)

    # 只开窗口，接上已经在跑的服务。桌面图标二次点击时走这条路，
    # 不会再起第二份后端、也不会撞端口。
    if args.attach:
        if not wait_http(settings.window_url, timeout=3):
            log.error("没有检测到正在运行的服务：%s", settings.window_url)
            return 2
        # 只开窗口，服务仍由已有进程负责，浏览器模式下直接返回（页面已交给浏览器）
        open_window(settings.window_url, kiosk=args.kiosk)
        return 0

    if not port_available(settings.port):
        log.error("端口 %s 被占用。换个端口：python main.py --port 8011", settings.port)
        return 2

    # 带原生窗口时主线程交给原生事件循环，信号处理不可靠（详见 open_window 注释）
    if args.no_window or not webview_available():
        install_signal_handlers()

    container = build_container(settings)
    log.info("后端模块：%s", container.describe())

    server, thread = start_backend(settings, container)
    frontend: Optional[subprocess.Popen] = None

    try:
        if args.dev:
            frontend = start_frontend(settings)
            url = f"http://127.0.0.1:{settings.dev_server_port}/"
            ready = wait_http(url, timeout=settings.dev_server_wait)
        else:
            url = settings.window_url
            ready = wait_http(url, timeout=15)

        if not ready:
            raise RuntimeError(f"页面未就绪：{url}（--dev 时检查前端进程输出 / 是否装了依赖）")

        log.info("%s 已启动 → %s", APP_TITLE, url)

        if args.no_window:
            wait_until_stopped(server)
        else:
            mode = open_window(url, kiosk=args.kiosk)
            if mode == "browser":
                wait_until_stopped(server)
        return 0
    except RuntimeError as exc:
        log.error("%s", exc)
        return 1
    finally:
        stop_frontend(frontend)
        server.should_exit = True
        thread.join(timeout=5)
        log.info("已退出")


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="稻安智医启动器", formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--host", default=None, help="监听地址，默认 0.0.0.0")
    parser.add_argument("--port", type=int, default=None, help="后端端口，默认 8000")
    parser.add_argument("--dev", action="store_true", help="起 vite 开发进程并使用热更新")
    parser.add_argument("--no-window", action="store_true", help="不开窗口，仅提供服务")
    parser.add_argument("--attach", action="store_true", help="只开窗口接上已有服务（桌面图标二次点击用）")
    parser.add_argument("--kiosk", action="store_true", help="窗口全屏（现场/触摸屏）")
    parser.add_argument("--debug", action="store_true", help="打开调试日志")
    parser.add_argument("--check", action="store_true", help="只装配模块并打印信息")
    parser.add_argument("--doctor", action="store_true", help="环境自检：Python/依赖/窗口/摄像头/目录/端口逐项检查")
    parser.add_argument("--shot", metavar="PATH", help="用 CSI 摄像头拍一张保存到 PATH 后退出（验证硬件）")
    parser.add_argument("--camera-index", type=int, default=None, help="使用哪一路摄像头（双目 0=左 1=右）")
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    verbose = bool(argv and "--debug" in argv)
    quiet = bool(argv and ("--doctor" in argv or "--check" in argv))
    logging.basicConfig(
        level=logging.WARNING if quiet and not verbose else (logging.DEBUG if verbose else logging.INFO),
        format="[%(levelname)s] %(message)s",
    )
    return run(parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
