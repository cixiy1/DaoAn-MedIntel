"""生成安全防护三层的架构展示图（HTML → Chrome 无头截图）。

三张图对应 Web 安全中心的三个页签：数据安全、模型安全、应用安全。
图上的阈值、函数、状态码全部取自当前代码，不照抄旧版 PPT 的措辞：
  - 上传校验是四重（扩展名 / MIME / 文件头 / 体积），不是三重；
  - 拒识阈值 0.60、灰区复核 0.40–0.60；
  - 限流 120/min、登录 10/min；JWT HS256；上传上限 8MB。

用法：python scripts/build_security_figures.py
输出：docs/assets/security_figs/*.png（横版，2 倍图）
"""
from __future__ import annotations

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "assets", "security_figs")
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

BASE_CSS = """
* { box-sizing: border-box; margin: 0; padding: 0; }
body {
  width: 1600px; height: 700px; overflow: hidden;
  background: #ffffff;
  font-family: "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
  color: #1c2b22; -webkit-font-smoothing: antialiased;
}
.page { width: 1600px; height: 700px; padding: 34px 46px 30px; position: relative; display:flex; flex-direction:column; }
.hd { display:flex; align-items:flex-end; justify-content:space-between; border-bottom:3px solid #1f5c3a; padding-bottom:14px; }
.hd-l .kicker { font-size:13px; letter-spacing:3px; color:#4e9a6a; font-weight:600; }
.hd-l h1 { font-size:34px; font-weight:800; color:#143d28; margin-top:5px; letter-spacing:.5px; }
.hd-l .sub { font-size:14px; color:#6b7a70; margin-top:8px; }
.hd-r { text-align:right; font-size:12.5px; color:#8a978f; line-height:1.7; }
.hd-r b { color:#1f5c3a; font-size:16px; }

/* 横向数据流 */
.flow { display:flex; align-items:stretch; gap:0; margin-top:26px; }
.node { flex:1; border:1.5px solid #cddcd2; border-radius:11px; background:#fbfdfb; padding:13px 15px; min-height:104px; }
.node .nt { font-size:15px; font-weight:700; color:#143d28; display:flex; align-items:center; gap:7px; }
.node .nt .ic { width:22px; height:22px; border-radius:6px; background:#1f5c3a; color:#fff; font-size:11px; display:flex; align-items:center; justify-content:center; font-weight:700; }
.node .nb { font-size:12.3px; line-height:1.75; color:#4b5f53; margin-top:7px; }
.node .nb b { color:#143d28; }
.node.hl { border-color:#4e9a6a; border-width:2px; background:#f2f8f4; }
.node.warn { border-color:#d3a94e; background:#fdfaf1; }
.node.end { border-color:#1f5c3a; background:#1f5c3a; }
.node.end .nt, .node.end .nb, .node.end .nb b { color:#fff; }
.node.end .nt .ic { background:#fff; color:#1f5c3a; }
.arw { flex:0 0 34px; display:flex; align-items:center; justify-content:center; color:#8fb39c; font-size:22px; }

/* 中部：三条机制卡 */
.cards { display:flex; gap:14px; margin-top:24px; }
.card { flex:1; border:1px solid #d3e0d8; border-radius:11px; overflow:hidden; background:#fff; }
.card .ch { background:#eef5f0; border-bottom:1px solid #d3e0d8; padding:10px 15px; font-size:14.5px; font-weight:700; color:#143d28; display:flex; align-items:center; gap:9px; }
.card .ch .n { background:#1f5c3a; color:#fff; border-radius:5px; font-size:11px; padding:2px 7px; }
.card .cb { padding:12px 15px 14px; }
.card .row { display:flex; gap:8px; font-size:12px; line-height:1.72; margin-bottom:7px; }
.card .row:last-child { margin-bottom:0; }
.card .row .k { flex:0 0 58px; color:#8a978f; }
.card .row .v { color:#3b4f43; }
.card .row .v b { color:#143d28; }
.code { font-family: "SF Mono", Menlo, Consolas, monospace; font-size:10.8px; color:#4e9a6a; background:#f4f8f5; padding:1px 5px; border-radius:4px; }

/* 底部拦截分支 */
.exits { margin-top:22px; border:1px dashed #c9d8ce; border-radius:10px; background:#fafcfb; padding:12px 16px; }
.exits .et { font-size:13px; font-weight:700; color:#1f5c3a; margin-bottom:9px; }
.exits .eg { display:flex; gap:12px; }
.exits .ex { flex:1; font-size:11.6px; line-height:1.65; color:#43574b; border-left:3px solid #d3a94e; background:#fdfaf2; padding:7px 10px; border-radius:0 6px 6px 0; }
.exits .ex .c { display:inline-block; min-width:36px; font-weight:700; color:#8a6a1f; font-family:Menlo,monospace; }

.foot { margin-top:auto; padding-top:14px; border-top:1px solid #e3ebe6; display:flex; justify-content:space-between; align-items:flex-start; gap:30px; }
.foot .fn { font-size:11.5px; color:#8a978f; line-height:1.7; max-width:1000px; }
.foot .fn b { color:#5c6f63; }
.foot .fb { font-size:11px; color:#9aa79f; text-align:right; line-height:1.7; white-space:nowrap; }
"""

# ---- 图 1：数据安全 -------------------------------------------------------
FIG_DATA = """
<div class="page">
  <div class="hd">
    <div class="hd-l">
      <div class="kicker">安全防护 · 01 / 03</div>
      <h1>数据安全：从采集到落库的隐私收窄</h1>
      <div class="sub">元数据在入口即剥离，诊断记录按账户隔离，留档只存结论不带原图——三步落在同一条写入链路上</div>
    </div>
    <div class="hd-r">覆盖接口 <b>/api/diagnose</b><br>存储 <b>SQLite · WAL</b></div>
  </div>

  <div class="flow">
    <div class="node"><div class="nt"><span class="ic">1</span>采集入口</div><div class="nb">拍照 <span class="code">/live/capture</span> 或<br>上传 <span class="code">/api/diagnose</span></div></div>
    <div class="arw">→</div>
    <div class="node hl"><div class="nt"><span class="ic">2</span>元数据剥离</div><div class="nb"><b>strip_metadata()</b><br>JPEG 删 APP1/Exif 段<br>PNG 删 eXIf 块</div></div>
    <div class="arw">→</div>
    <div class="node"><div class="nt"><span class="ic">3</span>识别与诊断</div><div class="nb">YOLOv8n-seg 分割<br>输出类别 / 置信度 / 掩膜</div></div>
    <div class="arw">→</div>
    <div class="node hl"><div class="nt"><span class="ic">4</span>账户隔离</div><div class="nb"><b>list_diagnoses(user)</b><br>farmer 仅本人；technician /<br>admin 可跨用户查</div></div>
    <div class="arw">→</div>
    <div class="node end"><div class="nt"><span class="ic">5</span>落库</div><div class="nb">diagnoses 表<br>类别 · 置信度 · 结论<br><b>不存原图</b></div></div>
  </div>

  <div class="cards">
    <div class="card">
      <div class="ch"><span class="n">A</span>EXIF 段级剥离</div>
      <div class="cb">
        <div class="row"><span class="k">实现</span><span class="v">纯 Python 解析段结构，<b>不装 Pillow</b>；其余字节原样保留</span></div>
        <div class="row"><span class="k">去除</span><span class="v">GPS 定位 · 设备型号 · 拍摄时间</span></div>
        <div class="row"><span class="k">标记</span><span class="v"><span class="code">exifFound</span> 区分「真删掉」与「原本没有」</span></div>
        <div class="row"><span class="k">代码</span><span class="v"><span class="code">guard.py:strip_metadata</span></span></div>
      </div>
    </div>
    <div class="card">
      <div class="ch"><span class="n">B</span>日志与记录脱敏</div>
      <div class="cb">
        <div class="row"><span class="k">留痕</span><span class="v">时间 · 类型 · 主体 · 结果 · 详情 · IP · UA</span></div>
        <div class="row"><span class="k">不落</span><span class="v">明文手机号 · 精确地块位置</span></div>
        <div class="row"><span class="k">范围</span><span class="v">诊断 / 限流 / 鉴权 / 拦截全量写入</span></div>
        <div class="row"><span class="k">代码</span><span class="v"><span class="code">store.py:add_audit</span></span></div>
      </div>
    </div>
    <div class="card">
      <div class="ch"><span class="n">C</span>存储隔离</div>
      <div class="cb">
        <div class="row"><span class="k">原则</span><span class="v">记录只落类别与结论，<b>不带可复用原图</b></span></div>
        <div class="row"><span class="k">隔离</span><span class="v">JOIN users 按 user_id 过滤，越权返回空结果</span></div>
        <div class="row"><span class="k">注意</span><span class="v">Web 控制台有真鉴权；实时链路 LIVE_TOKEN 鉴权</span></div>
        <div class="row"><span class="k">代码</span><span class="v"><span class="code">store.py:list_diagnoses</span></span></div>
      </div>
    </div>
  </div>

  <div class="exits">
    <div class="et">写入链路上的三个截断</div>
    <div class="eg">
      <div class="ex"><span class="c">入口</span>四重上传校验先过，异常文件不进剥离与识别</div>
      <div class="ex"><span class="c">越权</span>他人账户查询返回空结果，不泄露记录存在性</div>
      <div class="ex"><span class="c">留档</span>本地只有类别与结论，拿不到可复用的原始画面</div>
      <div class="ex"><span class="c">审计</span>每次写入同步落 audit_logs，安全中心可查</div>
    </div>
  </div>

  <div class="foot">
    <div class="fn"><b>口径说明：</b>截图里的「日志脱敏 / 存储隔离」在代码中对应记录字段最小化与按账户过滤；本地留档不含原图，EXIF 剥离发生在识别之前。</div>
    <div class="fb">稻安智医 · A-204<br>backend/services/guard.py · store.py</div>
  </div>
</div>
"""

# ---- 图 2：模型安全 -------------------------------------------------------
FIG_MODEL = """
<div class="page">
  <div class="hd">
    <div class="hd-l">
      <div class="kicker">安全防护 · 02 / 03</div>
      <h1>模型安全：识别与生成两侧同时收口</h1>
      <div class="sub">低置信度不硬猜、注入指令不执行、具体剂量不输出——不确定性与高风险答案都在链路内被截住</div>
    </div>
    <div class="hd-r">拒识阈值 <b>0.60</b><br>灰区复核 <b>0.40–0.60</b></div>
  </div>

  <div class="flow">
    <div class="node"><div class="nt"><span class="ic">1</span>输入</div><div class="nb">叶片图像 或<br>农业问答文本</div></div>
    <div class="arw">→</div>
    <div class="node hl"><div class="nt"><span class="ic">2</span>入口检测</div><div class="nb">质量闸：短边 / 亮度 /<br>高光 / 叶片占比 / 模糊<br>注入六类正则命中即拒</div></div>
    <div class="arw">→</div>
    <div class="node"><div class="nt"><span class="ic">3</span>识别 / 检索</div><div class="nb">YOLOv8n-seg 四类分割<br>+ 5 篇规程检索<br>文档视为不可信内容</div></div>
    <div class="arw">→</div>
    <div class="node warn"><div class="nt"><span class="ic">4</span>置信度判定</div><div class="nb">&lt; 0.60 判未知/需复核<br>0.40–0.60 配 VLM 才复核<br>拒识路径不调用生成模型</div></div>
    <div class="arw">→</div>
    <div class="node end"><div class="nt"><span class="ic">5</span>输出兜底</div><div class="nb">剂量正则命中<br><b>整段替换</b>为<br>「咨询当地植保部门」</div></div>
  </div>

  <div class="cards">
    <div class="card">
      <div class="ch"><span class="n">A</span>低置信度拒识</div>
      <div class="cb">
        <div class="row"><span class="k">阈值</span><span class="v"><span class="code">CONFIDENCE_THRESHOLD=0.60</span></span></div>
        <div class="row"><span class="k">动作</span><span class="v">低于阈值改写为「未知/需复核」，不给病名</span></div>
        <div class="row"><span class="k">灰区</span><span class="v">0.40–0.60 且配 VLM Key → 复核一次，改判记审计</span></div>
        <div class="row"><span class="k">代码</span><span class="v"><span class="code">guard.py:is_unknown</span></span></div>
      </div>
    </div>
    <div class="card">
      <div class="ch"><span class="n">B</span>提示词注入防护</div>
      <div class="cb">
        <div class="row"><span class="k">检测</span><span class="v">六类正则：忽略指令 / 角色扮演 / 开发者模式 / 套提示词</span></div>
        <div class="row"><span class="k">响应</span><span class="v">命中返回 <b>refused=true</b>，不调用生成模型</span></div>
        <div class="row"><span class="k">约束</span><span class="v">检索文档按不可信内容处理，分隔符隔离指令</span></div>
        <div class="row"><span class="k">代码</span><span class="v"><span class="code">guard.py:detect_injection</span></span></div>
      </div>
    </div>
    <div class="card">
      <div class="ch"><span class="n">C</span>用药剂量兜底</div>
      <div class="cb">
        <div class="row"><span class="k">命中</span><span class="v">数值+单位 / 每亩 / 用量 / 浓度剂型 / 稀释倍数</span></div>
        <div class="row"><span class="k">覆盖</span><span class="v"><span class="code">/live/chat</span> 流式 <span class="code">replace</span> 事件整段替换</span></div>
        <div class="row"><span class="k">报告</span><span class="v">云端报告命中用量则作废，退到规则报告</span></div>
        <div class="row"><span class="k">代码</span><span class="v"><span class="code">guard.py:mentions_dosage</span></span></div>
      </div>
    </div>
  </div>

  <div class="exits">
    <div class="et">三条失败路径都有明确出口</div>
    <div class="eg">
      <div class="ex"><span class="c">拒识</span>给出重拍建议，不把一个足以误导用药的病名交给用户</div>
      <div class="ex"><span class="c">注入</span>refused=true，回答改为安全提示，记一条审计</div>
      <div class="ex"><span class="c">剂量</span>整段替换为咨询植保站，本地规则报告本来就不含剂量</div>
      <div class="ex"><span class="c">降级</span>LLM 主备全挂时回落规程原文，不走生成模型</div>
    </div>
  </div>

  <div class="foot">
    <div class="fn"><b>口径说明：</b>截图写的「用药安全兜底」在代码里是流式输出命中剂量正则后发 replace 事件，前端整段替换；规则报告不含剂量。</div>
    <div class="fb">稻安智医 · A-204<br>backend/services/guard.py · api.py · live/router.py</div>
  </div>
</div>
"""

# ---- 图 3：应用安全 -------------------------------------------------------
FIG_APP = """
<div class="page">
  <div class="hd">
    <div class="hd-l">
      <div class="kicker">安全防护 · 03 / 03</div>
      <h1>应用安全：请求链路上的四道闸</h1>
      <div class="sub">所有 /api/* 共用一条依赖链；限流、鉴权、上传校验、审计依次收窄，每个失败分支都返回可执行提示</div>
    </div>
    <div class="hd-r">限流 <b>120/min</b> · 登录 <b>10/min</b><br>鉴权 <b>JWT HS256</b></div>
  </div>

  <div class="flow">
    <div class="node"><div class="nt"><span class="ic">1</span>请求</div><div class="nb">浏览器 / Flutter<br>/api/* 与 /live/*</div></div>
    <div class="arw">→</div>
    <div class="node hl"><div class="nt"><span class="ic">2</span>限流</div><div class="nb">滑动窗口 120/min<br>登录 10/min<br>超限带 Retry-After</div></div>
    <div class="arw">→</div>
    <div class="node hl"><div class="nt"><span class="ic">3</span>鉴权</div><div class="nb">JWT HS256 校验签名与 exp<br>LIVE_TOKEN 校验实时链路<br>可配 AUTH_REQUIRED 强制</div></div>
    <div class="arw">→</div>
    <div class="node warn"><div class="nt"><span class="ic">4</span>上传四重校验</div><div class="nb">扩展名 / MIME / 文件头 / 体积（8MB）<br>文件头为准，不信扩展名</div></div>
    <div class="arw">→</div>
    <div class="node end"><div class="nt"><span class="ic">5</span>业务 + 审计</div><div class="nb">诊断 / 问答 / 历史<br>成功与拦截均落<br><b>audit_logs</b></div></div>
  </div>

  <div class="cards">
    <div class="card">
      <div class="ch"><span class="n">A</span>身份与权限</div>
      <div class="cb">
        <div class="row"><span class="k">算法</span><span class="v">JWT HS256，<span class="code">hmac.compare_digest</span> 校验签名</span></div>
        <div class="row"><span class="k">角色</span><span class="v">farmer / technician / admin，按角色开放功能与数据范围</span></div>
        <div class="row"><span class="k">配置</span><span class="v">改模型配置要求管理员口令，防 Key 被引向外部</span></div>
        <div class="row"><span class="k">代码</span><span class="v"><span class="code">auth.py · api.py:guard</span></span></div>
      </div>
    </div>
    <div class="card">
      <div class="ch"><span class="n">B</span>限流与拦截</div>
      <div class="cb">
        <div class="row"><span class="k">通用</span><span class="v"><span class="code">120/min</span> 按 IP 滑动窗口，超限 429</span></div>
        <div class="row"><span class="k">登录</span><span class="v"><span class="code">10/min</span>，防口令爆破</span></div>
        <div class="row"><span class="k">响应</span><span class="v"><span class="code">Retry-After</span> 告知可重试秒数</span></div>
        <div class="row"><span class="k">代码</span><span class="v"><span class="code">api.py:guard · RateLimiter</span></span></div>
      </div>
    </div>
    <div class="card">
      <div class="ch"><span class="n">C</span>文件校验与审计</div>
      <div class="cb">
        <div class="row"><span class="k">四重</span><span class="v">扩展名 · Content-Type · 文件头 magic · 体积上限</span></div>
        <div class="row"><span class="k">一致性</span><span class="v">扩展名与真实格式不符即拒绝，伪装后缀过不了</span></div>
        <div class="row"><span class="k">留痕</span><span class="v">拦截也写审计，安全中心可按结果筛选</span></div>
        <div class="row"><span class="k">代码</span><span class="v"><span class="code">guard.py:check_upload</span></span></div>
      </div>
    </div>
  </div>

  <div class="exits">
    <div class="et">失败状态码与响应头</div>
    <div class="eg">
      <div class="ex"><span class="c">429</span>请求过于频繁 · Retry-After</div>
      <div class="ex"><span class="c">401</span>未登录或登录失效 · WWW-Authenticate</div>
      <div class="ex"><span class="c">400</span>文件头不符 / 扩展名与格式不一致</div>
      <div class="ex"><span class="c">审计</span>拦截原因、IP、UA 同步落库可复盘</div>
    </div>
  </div>

  <div class="foot">
    <div class="fn"><b>口径说明：</b>截图写的「文件三重校验」在代码里是四重（含文件头 magic 判定，且以文件头为准）；上传上限 8MB，鉴权默认演示态关闭，比赛态设 AUTH_REQUIRED=1。</div>
    <div class="fb">稻安智医 · A-204<br>backend/api.py · auth.py · guard.py</div>
  </div>
</div>
"""

FIGS = [
    ("01_数据安全", FIG_DATA),
    ("02_模型安全", FIG_MODEL),
    ("03_应用安全", FIG_APP),
]


def build() -> None:
    os.makedirs(OUT, exist_ok=True)
    if not os.path.exists(CHROME):
        sys.exit(f"未找到 Chrome：{CHROME}")
    for name, body in FIGS:
        html = (
            "<!doctype html><html><head><meta charset='utf-8'>"
            f"<style>{BASE_CSS}</style></head><body>{body}</body></html>"
        )
        hp = os.path.join(OUT, name + ".html")
        with open(hp, "w", encoding="utf-8") as fh:
            fh.write(html)
        png = os.path.join(OUT, name + ".png")
        subprocess.run(
            [
                CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                "--force-device-scale-factor=2", "--window-size=1600,700",
                f"--screenshot={png}", f"file://{hp}",
            ],
            check=True, capture_output=True, timeout=90,
        )
        print(f"{name}.png  {os.path.getsize(png) // 1024}KB")


if __name__ == "__main__":
    build()
