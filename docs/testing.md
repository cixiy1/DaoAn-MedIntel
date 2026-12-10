# 测试与验收

## 一、怎么跑

```bash
python scripts/selftest.py             # 只打印失败的用例
python scripts/selftest.py --verbose   # 打印全部 29 条
```

退出码 0 表示全通过。不依赖摄像头、不依赖网络、不依赖云端 Key，任何机器上都能跑。

```bash
# 树莓派上同样跑
ssh <pi> 'cd ~/DaoAn-MedIntel && .venv/bin/python scripts/selftest.py'
```

最近一次实测：Mac（Python 3.13）与树莓派（Python 3.11.2）均 **29/29 通过**。

客户端测试是另一套：

```bash
cd mobile && flutter test
```

六个测试文件、共 19 个用例，最近一次 **19/19 通过**。覆盖：分析页三种状态（等结果 / 有结果 / 失败重试）、设置页窄屏不溢出、模型已接入时显示模型名与 Key 尾号、拍摄结果与检测帧解析、历史与安全数据解析（含旧版服务端缺字段）、历史页点开详情、安全中心窄屏渲染与兼容来源回退。

`AUTH_REQUIRED=1` 但 `AUTH_SECRET` 还是默认值时，启动会打警告。这是预期行为，测试里也会触发一次。

---

## 二、覆盖了什么

四组，29 项。

### vision（7 项）

合成四张典型画面，检验分类器走的分支对不对：

| 样本 | 构造 | 期望 |
|---|---|---|
| 正常叶片 | 带噪声的绿色底 | 正常叶片 |
| 稻瘟病 | 60 个小梭形褐斑，个体小、数量多 | 稻瘟病 |
| 白叶枯 | 叶缘大片灰白连片 | 白叶枯病 |
| 纹枯病 | 云纹黄斑 + 褐色边缘 | 纹枯病 |

样本是程序画的，不是真实照片。它验证的是「分类器能不能区分形态差异」，不验证真实病害准确率——那需要独立测试集，见 [model.md](model.md) 第九节。

质量闸三项：

| 用例 | 构造 | 期望 |
|---|---|---|
| 模糊拦截 | 高斯模糊 | 拒绝，`blur` |
| 过暗拦截 | 压暗到均值 < 38 | 拒绝，`dark` |
| 非叶片拦截 | 灰白纯色 | 拒绝，`no_leaf` |

### dosage_guard（2 项）

用量拦截是这条链路最危险的地方——模型编一个剂量，用户照着打药，后果比诊断错更严重。

测 7 种写法，要求全命中：

```
每亩用 100 克
100 克，兑水 50 公斤
用量 75g/亩
按 20 毫升每亩喷施
稀释 1500 倍
每公顷施用 2.5 千克
兑水 30kg 后喷雾
```

再测 7 条正常表述，要求零误杀：

```
请按当地植保部门推荐剂量使用
注意轮换用药，避免抗性
建议在破口期前施药
施药后遇雨需要补喷
具体用量请咨询农技员
注意安全间隔期
优先采用农业防治与生物防治
```

关键在最后两条：含「用量」二字但不带具体数值，不能误杀。

正则是手写的，改之前先跑这两组。原实现只认 `100克/亩` 这一种格式，`100 克，兑水 50 公斤` 能直接穿过去。

### auth（6 项）

| 用例 | 验证点 |
|---|---|
| 口令正确 | PBKDF2 校验通过 |
| 口令错误 | 校验拒绝 |
| token 校验 | 解出的 `sub` 与签发时一致 |
| 篡改拒绝 | 改一位签名后验签失败 |
| 过期拒绝 | TTL 设负数，验签失败 |
| 限流 | 3 次放行、第 4 次拒绝 |

### http（14 项）

用 FastAPI TestClient 跑完整链路，不启真实端口。

| 用例 | 验证点 |
|---|---|
| 健康检查 | 200，`status=ok` |
| 图像诊断 | 200，返回 `category` |
| 返回模型标识 | 响应含 `llm` 字段（区分模板与云端） |
| 问答 | 200，`answer` 非空 |
| 注入拦截 | `refused=true` |
| 非法上传拦截 | 400（不是图片的字节流） |
| 摄像头状态 | 200，含 `cameras` 数组 |
| 未鉴权 401 | `AUTH_REQUIRED=1` 且无 token |
| 登录 | 返回 `role` |
| 带 token 访问 | 200 |
| 农技员可看全部 | 历史记录 ≥ 1 条 |
| 错误口令拒绝 | 401 |
| 越权隔离 | 农户 C 只看到自己的记录 |
| 限流 429 | 连续请求后出现 429 |

越权那条是关键：它检查返回的每一条记录 `user` 字段都等于当前 token 的用户名。前端隐藏不算数，必须在后端拿掉。

---

## 三、实时链路手工验收

`selftest.py` 不覆盖 `/live`——它依赖真实摄像头、13 MB 权重和云端 Key，没法放进无人值守的测试里。这部分只能现场逐条看。

### 1. 状态基线

```bash
curl -s http://127.0.0.1:8000/live/status | python3 -m json.tool
```

Pi 5 + 720p 的正常区间：

| 指标 | 正常区间 | 异常说明 |
|---|---|---|
| `running` | `true` | false 看 `open_error` |
| `stream.backend` | `picamera2` | 是 `cli` 说明 numpy ABI 出问题，静默降级了 |
| `stream.size` | `[1280, 720]` | 1080p 不是故障，但会拖慢编码 |
| `stream_fps` | 18–20 | 明显偏低查 USB 供电与 CPU 抢占 |
| `infer_fps` | 2.9–3.4 | 0.0x 是旧版本的指标口径 bug |
| `infer_ms_median` | 295–350 ms | 600 ms 以上查 ORT 线程是否被封顶到 4 |
| `jpeg_bytes` | 40–50 KB | 150 KB 说明还是 1080p |
| `sharpness` | 合焦 250 以上 | 个位数是失焦 |

### 2. 推流真的出帧

```bash
curl -s --max-time 6 http://<host>:8000/live/stream -o /tmp/s.bin
python3 -c "d=open('/tmp/s.bin','rb').read(); n=d.count(b'\xff\xd8\xff'); print('帧数',n,'平均',round(len(d)/n/1024,1),'KB')"
```

6 秒内应收到 100 帧以上（约 18–20 fps）。收到 0 帧但接口不报错，通常是客户端 `Content-Type` 没按 `multipart/x-mixed-replace` 处理。

### 3. 后处理没把小斑点说成整片

这是最容易错的地方，必须人工看一眼：

```bash
curl -s "http://<host>:8000/live/snapshot?overlay=1" -o /tmp/ov.jpg
```

把 `objects[*].area` 与 `objects[*].bbox` 对上：单个实例的面积不应超过它自己框的面积。

```bash
python3 - <<'PY'
import json, urllib.request
req = urllib.request.Request("http://127.0.0.1:8000/live/capture",
                             data=b"{}", headers={"Content-Type": "application/json"})
d = json.loads(urllib.request.urlopen(req, timeout=90).read())
for o in d["objects"]:
    x1, y1, x2, y2 = o["bbox"]
    box = (x2 - x1) * (y2 - y1)
    ratio = o["area"] / box if box else 0
    print(f'{o["name"]:<8} conf={o["conf"]:.2f} area={o["area"]:.4f} '
          f'box={box:.4f} 掩膜/框={ratio:.2f}')
PY
```

掩膜面积与框面积之比合理区间是 **0.29–1.00**。出现接近 1.00 且框很小，或者比值大于 1，说明掩膜没按框裁剪，回到 `live/segmenter.py` 检查第三节那段顺序。

### 4. 快门端到端

```bash
time curl -s -X POST http://<host>:8000/live/capture -H "Content-Type: application/json" -d '{}' -o /tmp/cap.json
python3 -c "
import json; d=json.load(open('/tmp/cap.json'))
print(d['label'], d['provider'], 'degraded=', d['degraded'])
print('报告字数', len(d['report']), '| 检出', len(d['objects']))"
```

| 项 | 期望 |
|---|---|
| 耗时 | 5–20 秒（云端），云端不通时 1 秒内返回规则报告 |
| `provider` | `cloud`；`rule` 说明降级了 |
| `degraded` | 与 `provider != "cloud"` 一致 |
| `report` | 300 字以上，含类别性质、覆盖率、严重度、处置建议 |
| `image` / `image_raw` | 都能 base64 解出 JPEG |

`provider` 长期是 `rule` 时，先查 1) Key 是否读到、2) `max_tokens` 是否被推理内容吃光（见 [model.md](model.md) 第五节）。

### 5. 客户端能连上

```bash
cd mobile
flutter build web --release --dart-define=API_BASE_URL=http://<host>:8000
```

浏览器打开后看三个地方：右上角连接状态、`stream_fps`/`infer_ms` 数字、底部「未检测到病斑」。三者都有值才算通。只显示「未连接」时先看浏览器控制台的 CORS 报错，再看地址是否指到了本机。

---

## 四、质量闸判据

`services/quality.py`，六个阈值。改任何一个都要同步 `docs/api.md` 的常量表。

| 判据 | 常量 | 值 | 触发后返回 |
|---|---|---|---|
| 分辨率 | `MIN_SHORT_SIDE` | 320px | 400「分辨率过低」 |
| 过暗 | `DARK_MEAN` | 38 | 400「画面过暗」 |
| 过曝 | `BRIGHT_MEAN` / `OVEREXPOSED_RATIO` | 210 / 0.22 | 400「画面过曝」 |
| 非叶片 | `LEAF_RATIO` | 0.06 | 400「未检测到水稻叶片」 |
| 模糊 | `BLUR_VAR` | 55 | 400「画面模糊」 |

**顺序有讲究**，不能随便调：

1. 曝光排在模糊前面——过曝画面本身没有高频细节，先判模糊会报错原因
2. 非叶片排在模糊前面——白墙、桌面两个条件都满足，但用户更需要知道「画面里没有叶子」

分析时会把长边缩到 640 再算指标，保证不同分辨率下的判据可比。

---

## 五、真机实测

树莓派 Pi 5 Model B（8GB，aarch64，Python 3.11.2，Bookworm）。

### 离线链路

| 项 | 结果 | 备注 |
|---|---|---|
| systemd 常驻 | 正常 | `daoan-medintel` + `yukiho-wifi` |
| `/api/health` | 200 | `vision=heuristic-v1`、`camera=picamera2` |
| 上传诊断 | 200，**131ms** | 含质量闸 + 分类 + 检索 + 落库 |
| 摄像头采集 | 485ms | 1920×1080，imx219 |

### 实时链路

| 项 | 结果 | 备注 |
|---|---|---|
| 推流 | **19.5 fps** | 720p，单帧 40–50 KB；局域网取 6 秒收到 111 帧 |
| 推理 | **2.9–3.4 fps**，295–350 ms | 与推流并行；Mac 同口径 26–39 ms |
| `/live/capture` | **5.5 秒** | 云端生成 480 字报告，带知识库引用 |
| 快门到出正文 | 1.2 s 进等待页，16 s 出正文 | 客户端实测 |
| 模型直连 | 3 处稻瘟病，0.78 / 0.70 / 0.50 | 同一张 `demo-blast.jpg` |
| 验证集抽检 | 37/40 = **92.5%** | 3 张把胡麻斑认成稻瘟 |

### 摄像头那段为什么被拦（历史记录）

早期现场画面分块测锐度，最锐的一块只有 **64**，合格叶片样本是 **779**。关掉 ISP 降噪后从 11 升到 21，仍然远远不够。1:1 裁剪看是柔和渐变、没有重影，判定为光学失焦，不是构图问题。

这颗 imx219 一共 23 个控制项，没有一项跟 focus 相关——没有对焦马达，软件调焦这条路不存在。只能物理拧镜筒，用 `sharpness` 指标找合焦点（见 [deployment.md](deployment.md) 第 5 节）。

同一颗传感器还有过红蓝通道反序的问题：拍手会发蓝紫。开 `CAMERA_BGR_SWAP=1` 修正，判据是白点 `R/G`、`B/G` 都接近 1。

---

## 六、已知空白

诚实列出来，别在评审时被问住：

| 空白 | 影响 | 补法 |
|---|---|---|
| 测试集 65 张从未使用 | 现有 0.7732 是验证集数字，val 参与过调参，有乐观偏差 | 用 `datasets/rice_seg/test/` 重跑一次 `model.val(split="test")` |
| `/live/*` 没有自动化测试 | 每次改动靠手工验收 | 用 `CAMERA_MODE=mock` + mock 分割器把状态接口纳入 selftest |
| 没有并发测试 | 多客户端同时看流的表现未知 | locust 或 ab 压测 `/live/stream` |
| 前端只有 widget 测试 | 真实浏览器里的布局回归靠手点 | Playwright |
| 摄像头测试依赖硬件 | CI 上跑不了 | 用 `LIVE_MODEL_KIND=mock` 走演示图 |
| 限流是进程内实现 | 多 worker 部署会失效 | 换 Redis |
| 用自建 check 而非 pytest | 没有 fixture、参数化、报告 | 迁移成本不高，但当前够用 |

## 七、提交前检查

```bash
python scripts/selftest.py          # 必须 29/29
cd mobile && flutter test           # 必须 19/19
python main.py --check              # 模块装配无异常
python main.py --doctor             # 换了机器才需要
pnpm build                          # 改了前端才需要
```

`--check` 会打印每一层实际用的是哪个实现。看到 `vision=heuristic-v1` 是正常的（离线链路没有权重），看到 `vision=mock` 说明显式设了 `VISION_MODE=mock`，别把这种状态提交上去。`/live/status` 的 `segmenter` 字段同理：正常是 `yolov8-seg-onnx:rice_seg.onnx`，变成 `mock` 说明权重没读到。
