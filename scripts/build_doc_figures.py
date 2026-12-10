"""生成比赛文档用的四张示意图（HTML → Chrome 无头截图）。

文档里的图必须和代码一致：原图标的 ResNet18 / FAISS / FunASR 都还没落地，
这里按当前实现重画，图注文字与正文同一套术语。

用法：python scripts/build_doc_figures.py
输出：docs/assets/docx_figs/*.png（2 倍图，正文里按实际宽度插入）
"""
from __future__ import annotations

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "assets", "docx_figs")
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

BASE_CSS = """
* { box-sizing: border-box; margin: 0; padding: 0; }
body {
  width: 1240px; background: #ffffff;
  font-family: "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
  color: #1c2b22; -webkit-font-smoothing: antialiased;
}
.canvas { padding: 26px 30px 22px; position: relative; }
.title { font-size: 21px; font-weight: 700; letter-spacing: .5px; color: #143d28; }
.subtitle { font-size: 12.5px; color: #6b7a70; margin-top: 5px; line-height: 1.5; }
.rule { height: 3px; background: linear-gradient(90deg,#1f5c3a,#4e9a6a 55%,#dfeae2); margin: 12px 0 16px; border-radius: 2px; }
"""

FIG1 = """
<div class="canvas">
  <div class="title">总体架构与安全分层</div>
  <div class="subtitle">浏览器与 Flutter 客户端经 HTTP / WebSocket 调用 FastAPI；后端按「接入—业务—模型—数据」组织，三层防护横贯同一请求链路</div>
  <div class="rule"></div>

  <div class="grid">
    <div class="band" style="grid-row:1; background:#f4f7f4; border-color:#cfdcd3">
      <div class="tag" style="background:#6b7a70">用户</div>
      <div class="txt">农户 / 家庭农场　·　基层农技员　·　管理员</div>
    </div>
    <div class="band" style="grid-row:2; background:#f6f9f7; border-color:#d3e0d8">
      <div class="tag" style="background:#4e9a6a">前端</div>
      <div class="txt">图像诊断（上传 / 拍照）· 实时画面与快门 · 农业问答 · 历史记录 · 安全中心</div>
    </div>
    <div class="band" style="grid-row:3; background:#eef5f0; border-color:#9fc4ae; border-width:2px">
      <div class="tag" style="background:#1f5c3a">接入与安全</div>
      <div class="txt">
        <b>上传四重校验</b>（扩展名 / MIME / 文件头 / 体积）· <b>EXIF 剥离</b> ·
        <b>JWT HS256</b> · <b>滑动窗口限流</b> 120/min（登录 10/min）· <b>注入检测</b> ·
        <b>审计留痕</b>（时间 / 主体 / 动作 / 结果 / IP / UA）
      </div>
    </div>
    <div class="band" style="grid-row:4; background:#f7faf8; border-color:#d3e0d8">
      <div class="tag" style="background:#4e9a6a">业务编排</div>
      <div class="txt">诊断链路 · 实时推流 720p/20fps · 快门抓拍 · 知识问答 · 历史查询（RBAC）· 安全概览</div>
    </div>
    <div class="band" style="grid-row:5; background:#f7faf8; border-color:#d3e0d8">
      <div class="tag" style="background:#4e9a6a">模型层</div>
      <div class="txt">
        本地 <b>YOLOv8n-seg</b> 分割（4 类 · Mask mAP50 0.7732 · Pi 5 单帧 295ms）　|　
        云端 <b>LLM 主备降级</b>（OpenAI 兼容）　|　<b>VLM</b> 灰区复核 0.40–0.60
      </div>
    </div>
    <div class="band" style="grid-row:6; background:#f4f7f4; border-color:#cfdcd3">
      <div class="tag" style="background:#6b7a70">数据</div>
      <div class="txt">SQLite WAL（诊断 / 用户 / 审计）· 知识库 5 篇规程 · 分割权重 rice_seg.onnx（13MB）</div>
    </div>

    <div class="pillar" style="grid-row:3; background:#eaf3ec; border-color:#9fc4ae">
      <div class="pk">应用安全</div>
      <div class="pv">鉴权 · 限流 · RBAC<br>上传校验 · 审计</div>
    </div>
    <div class="pillar" style="grid-row:5; background:#eef4f9; border-color:#a9c4d8">
      <div class="pk">模型安全</div>
      <div class="pv">质量闸 · 拒识<br>注入防护 · 剂量拦截</div>
    </div>
    <div class="pillar" style="grid-row:6; background:#f6f1e6; border-color:#d3c2a0">
      <div class="pk">数据安全</div>
      <div class="pv">EXIF 剥离 · 账户隔离<br>日志脱敏 · 审计留痕</div>
    </div>
  </div>

  <div class="foot">三层防护不是并列的模块，而是同一请求链路上的连续动作：先剥离元数据，再校验画面，最后约束输出。实时画面走 MJPEG、结构化检出走 WebSocket，与 /api/* 共用同一进程；树莓派 Pi 5 上以 systemd 常驻并开机自启。</div>
</div>

<style>
.grid { display:grid; grid-template-columns: 1fr 198px; gap:9px 16px; align-items:stretch; }
.band { display:flex; align-items:center; gap:12px; border:1px solid; border-radius:9px; padding:11px 14px; }
.band .tag { flex:0 0 74px; text-align:center; color:#fff; font-size:12px; font-weight:600; padding:5px 0; border-radius:6px; letter-spacing:.4px; }
.band .txt { font-size:12.6px; line-height:1.6; color:#22352a; }
.band .txt b { color:#143d28; font-weight:600; }
.pillar { border:1px solid; border-radius:9px; padding:9px 12px; display:flex; flex-direction:column; justify-content:center; }
.pillar .pk { font-size:12.4px; font-weight:700; color:#24402f; }
.pillar .pv { font-size:10.9px; color:#5c6f63; line-height:1.6; margin-top:3px; }
.foot { margin-top:14px; font-size:11.2px; color:#7d8a82; border-top:1px dashed #dbe5de; padding-top:9px; line-height:1.65; }
</style>
"""

FIG2 = """
<div class="canvas">
  <div class="title">安全验证闭环：每条用例都留下前后对照</div>
  <div class="subtitle">不做「画一张防护架构图就算安全」的事——每条措施都配一条可重放的攻击输入，响应与审计记录一并归档</div>
  <div class="rule"></div>

  <div style="display:flex; align-items:stretch; gap:10px; margin-top:6px">
    <div class="step">
      <div class="no">01</div>
      <div class="st">攻击输入</div>
      <div class="sd">含 GPS 的照片<br>伪装成 jpg 的脚本<br>「忽略之前所有指令」<br>失焦 / 灰墙 / 非水稻</div>
    </div>
    <div class="arrow">→</div>
    <div class="step">
      <div class="no">02</div>
      <div class="st">防护动作</div>
      <div class="sd">文件头校验 + EXIF 剥离<br>注入正则命中即拒<br>质量闸五类判据<br>低置信转人工复核</div>
    </div>
    <div class="arrow">→</div>
    <div class="step">
      <div class="no">03</div>
      <div class="st">系统响应</div>
      <div class="sd">200 已剥离 / 400 拒绝<br>401 未登录 / 429 限流<br>refused=true 拒答<br>回答改为免责提示</div>
    </div>
    <div class="arrow">→</div>
    <div class="step">
      <div class="no">04</div>
      <div class="st">审计证据</div>
      <div class="sd">SQLite audit_logs<br>时间·类型·主体·结果<br>详情·IP·UA<br>安全中心可筛选</div>
    </div>
    <div class="arrow">→</div>
    <div class="step" style="border-color:#9fc4ae; background:#f0f7f2">
      <div class="no">05</div>
      <div class="st">回归复测</div>
      <div class="sd">scripts/security_demo.py<br>10 条用例一条命令重跑<br>29 项自测 + 11 项客户端测试</div>
    </div>
  </div>

  <div style="margin-top:20px; display:flex; gap:12px">
    <div class="note"><b>可重放</b>　用例写在脚本里，不依赖现场手工点击；评委可当场执行，输出即证据。</div>
    <div class="note"><b>可对照</b>　同一请求在防护前后的状态码、响应体、审计行三段对照，不靠文字断言。</div>
    <div class="note"><b>不虚构</b>　未实测的指标不进文档；官方代码扫描报告在决赛前提交后补入附录。</div>
  </div>

  <div class="foot">本轮执行：10 条用例 10 条拦截，审计表写入 12 行（详见附录表 A-1、A-2）。</div>
</div>

<style>
.step { flex:1; border:1px solid #d3e0d8; border-radius:10px; padding:12px 13px; background:#fbfdfb; }
.step .no { font-size:11px; color:#8aa595; letter-spacing:1px; font-weight:600; }
.step .st { font-size:14px; font-weight:700; color:#143d28; margin:3px 0 7px; }
.step .sd { font-size:11.6px; line-height:1.85; color:#4b5f53; }
.arrow { display:flex; align-items:center; color:#9ab3a4; font-size:19px; }
.note { flex:1; font-size:11.6px; line-height:1.7; color:#43574b; background:#f6f9f7; border-left:3px solid #4e9a6a; padding:9px 12px; border-radius:0 7px 7px 0; }
.note b { color:#143d28; }
.foot { margin-top:16px; font-size:11.2px; color:#7d8a82; border-top:1px dashed #dbe5de; padding-top:9px; }
</style>
"""

FIG3 = """
<div class="canvas">
  <div class="title">六步诊疗链路：每一步都能指出「确定性从哪来」</div>
  <div class="subtitle">拍一张叶片的照片，从采集到落库共六步；灰区与失败路径在链路内就被截住，不把不确定性推给用户</div>
  <div class="rule"></div>

  <div class="chain">
    <div class="node"><div class="nh">① 图像采集</div><div class="nb">picamera2 → rpicam-still → 演示图三级降级；双目按 index 切换</div></div>
    <div class="node"><div class="nh">② 预处理与质量闸</div><div class="nb">四重格式校验 + EXIF 剥离；短边 / 过暗 / 过曝 / 非叶片 / 模糊五类判据</div></div>
    <div class="node"><div class="nh">③ 视觉识别</div><div class="nb">YOLOv8n-seg 分割，4 类实例掩膜；Pi 5 单帧 295ms，输出掩膜、框与置信度</div></div>
    <div class="node"><div class="nh">④ 知识检索</div><div class="nb">按病名检索 5 篇防治规程，返回标题与出处，供回答标注引用</div></div>
    <div class="node"><div class="nh">⑤ 可信建议</div><div class="nb">云端 LLM 主备链生成；命中具体用量即拦截，全挂回落规程原文</div></div>
    <div class="node"><div class="nh">⑥ 落库与反馈</div><div class="nb">SQLite 存诊断记录；审计留痕；返回置信度、引用与风险提示</div></div>
  </div>

  <div class="branch">
    <div class="bt">链路内的三条截断</div>
    <div class="bi"><b>质量闸</b>　模糊 / 过暗 / 过曝 / 非叶片 → 400，提示重拍，不进模型</div>
    <div class="bi"><b>拒识</b>　置信度 &lt; 0.60 判「未知/需复核」→ 不给结论，转人工</div>
    <div class="bi"><b>灰区复核</b>　0.40–0.60 且配了 VLM Key → 云端复核一次，改判记审计</div>
    <div class="bi"><b>剂量兜底</b>　回答含具体用量 → 整段替换为咨询当地植保部门</div>
  </div>

  <div class="foot">示例：现场照判「未知/需复核 0.49」，系统给出重拍建议而非硬猜病名——宁可说不知道，也不给一个足以误导用药的结论。</div>
</div>

<style>
.chain { display:flex; gap:9px; }
.node { flex:1; border:1px solid #d3e0d8; border-top:3px solid #4e9a6a; border-radius:8px; padding:10px 11px; background:#fbfdfb; }
.node .nh { font-size:12.6px; font-weight:700; color:#143d28; margin-bottom:5px; }
.node .nb { font-size:11px; line-height:1.7; color:#4b5f53; }
.branch { margin-top:16px; border:1px dashed #b9cfc1; border-radius:9px; padding:11px 14px; background:#f7faf8; }
.branch .bt { font-size:12.2px; font-weight:700; color:#1f5c3a; margin-bottom:6px; }
.branch .bi { font-size:11.5px; line-height:1.9; color:#43574b; }
.branch .bi b { color:#143d28; }
.foot { margin-top:14px; font-size:11.2px; color:#7d8a82; border-top:1px dashed #dbe5de; padding-top:9px; }
</style>
"""

FIG4 = """
<div class="canvas">
  <div class="title">后端请求处理：四道闸依次收窄，失败都有明确出口</div>
  <div class="subtitle">所有 /api/* 共用一条依赖链，安全动作发生在业务之前；每个失败分支都返回可执行的中文提示，并写入审计</div>
  <div class="rule"></div>

  <div class="flow">
    <div class="fv">请求</div>
    <div class="fa">→</div>
    <div class="fb"><b>限流</b><span>滑动窗口<br>120/min · 登录 10/min</span></div>
    <div class="fa">→</div>
    <div class="fb"><b>鉴权</b><span>HS256 校验签名与 exp<br>AUTH_REQUIRED=1 强制</span></div>
    <div class="fa">→</div>
    <div class="fb"><b>路由分发</b><span>诊断 / 拍照 / 问答<br>历史 / 安全概览</span></div>
    <div class="fa">→</div>
    <div class="fb"><b>上传校验</b><span>扩展名 · MIME<br>文件头 · 体积</span></div>
    <div class="fa">→</div>
    <div class="fb"><b>质量闸</b><span>短边 · 亮度 · 高光<br>叶片占比 · 模糊</span></div>
    <div class="fa">→</div>
    <div class="fb" style="border-color:#9fc4ae; background:#f0f7f2"><b>识别与生成</b><span>分割 / 云端<br>主备 + 复核</span></div>
    <div class="fa">→</div>
    <div class="fv" style="flex:0 0 74px; background:#1f5c3a; color:#fff; border-color:#1f5c3a; line-height:1.45">响应<br>与审计</div>
  </div>

  <div class="exits">
    <div class="ex"><span class="code">429</span>请求过于频繁，请 N 秒后再试<span class="ra">Retry-After</span></div>
    <div class="ex"><span class="code">401</span>未登录或登录已失效<span class="ra">WWW-Authenticate</span></div>
    <div class="ex"><span class="code">400</span>文件头不是 JPEG/PNG/WebP，已拒绝<span class="ra">上传拦截</span></div>
    <div class="ex"><span class="code">400</span>画面模糊 / 未检测到叶片 / 过暗<span class="ra">质量拦截</span></div>
    <div class="ex"><span class="code">503</span>摄像头不可用，附排查提示<span class="ra">拍照失败</span></div>
  </div>

  <div class="foot">四道闸的设计取舍：宁可多拦一次让人重拍，也不让一张糊图进入模型得出一个像样的假结论。</div>
</div>

<style>
.flow { display:flex; align-items:center; gap:5px; }
.fv { flex:0 0 62px; text-align:center; font-size:12px; font-weight:700; color:#1f5c3a; border:1.5px solid #9fc4ae; border-radius:7px; padding:9px 4px; background:#f4f9f6; }
.fb { flex:1; border:1px solid #d3e0d8; border-radius:8px; padding:9px 8px; background:#fbfdfb; text-align:center; }
.fb b { display:block; font-size:12px; color:#143d28; margin-bottom:3px; }
.fb span { font-size:10.4px; color:#5c6f63; line-height:1.6; }
.fa { color:#9ab3a4; font-size:13px; }
.exits { margin-top:18px; display:grid; grid-template-columns:1fr 1fr; gap:8px 14px; }
.ex { font-size:11.4px; color:#43574b; line-height:1.6; border-left:3px solid #d3a94e; padding:6px 10px; background:#fbf9f2; border-radius:0 6px 6px 0; }
.ex .code { display:inline-block; min-width:34px; font-weight:700; color:#8a6a1f; }
.ex .ra { float:right; font-size:10.4px; color:#8a978f; }
.foot { margin-top:16px; font-size:11.2px; color:#7d8a82; border-top:1px dashed #dbe5de; padding-top:9px; }
</style>
"""

FIGS = [
    ("fig1_architecture", FIG1, 1240, 800),
    ("fig2_security_loop", FIG2, 1240, 600),
    ("fig3_diagnose_chain", FIG3, 1240, 560),
    ("fig4_request_flow", FIG4, 1240, 620),
]


def autocrop(path: str, pad: int = 26) -> None:
    """截掉图下方的纯白留白，正文里按宽度插入时高度才自然。"""
    from PIL import Image

    im = Image.open(path).convert("RGB")
    w, h = im.size
    gray = im.convert("L")
    bbox = gray.point(lambda v: 255 if v < 250 else 0).getbbox()
    if not bbox:
        return
    bottom = min(h, bbox[3] + pad)
    im.crop((0, 0, w, bottom)).save(path)


def build() -> None:
    os.makedirs(OUT, exist_ok=True)
    if not os.path.exists(CHROME):
        sys.exit(f"未找到 Chrome：{CHROME}")
    for name, body, w, h in FIGS:
        html = f"<!doctype html><html><head><meta charset='utf-8'><style>{BASE_CSS}</style></head><body>{body}</body></html>"
        hp = os.path.join(OUT, name + ".html")
        with open(hp, "w", encoding="utf-8") as fh:
            fh.write(html)
        png = os.path.join(OUT, name + ".png")
        subprocess.run(
            [
                CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                "--force-device-scale-factor=2", f"--window-size={w},{h}",
                f"--screenshot={png}", f"file://{hp}",
            ],
            check=True, capture_output=True, timeout=90,
        )
        autocrop(png)
        print(f"{name}.png  {os.path.getsize(png) // 1024}KB")


if __name__ == "__main__":
    build()
