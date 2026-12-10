import 'dart:math' as math;
import 'dart:typed_data';

import 'package:flutter/material.dart';

import '../models/capture.dart';
import '../models/detection.dart';
import '../theme.dart';
import 'chat_page.dart';

/// 拍摄后的详细分析页。
///
/// 这一页只展示服务端算完的结果，不在本地再判一次：图、结论、报告都来自
/// 同一帧（同一个 seq），客户端如果自己重算，很容易出现「图上没框、文字说有斑」。
///
/// 两种进法：
/// - `AnalysisPage(result: shot)`：结果已经在手，直接排版
/// - `AnalysisPage(task: () => api.capture())`：请求才发出去，先把刚才那一帧摆上来
///   配推理动画，结果回来原地替换
class AnalysisPage extends StatefulWidget {
  const AnalysisPage({super.key, this.result, this.task, this.placeholder})
      : assert(result != null || task != null, '结果和任务至少要给一个');

  final CaptureResult? result;

  /// 传函数而不是 Future：失败之后要能重试，同一个 Future 不能重听
  final Future<CaptureResult> Function()? task;

  /// 等待期间垫在画面上的那一帧，一般是实时画面的最后一帧
  final Uint8List? placeholder;

  @override
  State<AnalysisPage> createState() => _AnalysisPageState();
}

class _AnalysisPageState extends State<AnalysisPage> {
  /// 默认看标注图；有些细节（病斑边缘颜色）要看原图才准
  bool _showRaw = false;
  CaptureResult? _result;
  String? _error;

  @override
  void initState() {
    super.initState();
    _result = widget.result;
    if (_result == null) _start();
  }

  // 跑一趟拍摄分析。成功换正文、失败进错误页，两种情况都留在本页，不弹回上一页。
  Future<void> _start() async {
    final run = widget.task;
    if (run == null) return;
    try {
      final r = await run();
      if (!mounted) return;
      setState(() {
        _result = r;
        _error = null;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = e.toString().replaceFirst('Exception: ', ''));
    }
  }

  // 重试会重新定格一帧，拿到的是当下画面，不是上次那张
  void _retry() {
    setState(() => _error = null);
    _start();
  }

  @override
  Widget build(BuildContext context) {
    final id = _result?.id ?? '';
    return Scaffold(
      backgroundColor: AppColors.bgBottom,
      appBar: AppBar(
        title: const Text('详细分析', style: TextStyle(fontWeight: FontWeight.w700)),
        backgroundColor: Colors.white,
        surfaceTintColor: Colors.white,
        actions: [
          if (id.isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(right: 14),
              child: Center(child: _Tag(text: '已存档 $id', color: AppColors.inkSoft)),
            ),
        ],
      ),
      body: Center(
        // 宽屏上别让一张照片撑满整屏：正文固定在一栏宽度内，读起来才不散
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 720),
          child: _buildBody(),
        ),
      ),
    );
  }

  Widget _buildBody() {
    final r = _result;
    if (r != null) return _content(r);
    final err = _error;
    if (err != null) {
      return _FailedView(message: err, onRetry: widget.task == null ? null : _retry);
    }
    return _AnalyzingView(placeholder: widget.placeholder);
  }

  Widget _content(CaptureResult r) {
    final s = r.summary;
    final accent = _severityColor(s.severity);

    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 12, 16, 28),
      children: [
        _PhotoCard(
          result: r,
          showRaw: _showRaw,
          onToggle: () => setState(() => _showRaw = !_showRaw),
        ),
        const SizedBox(height: 14),
        _ConclusionCard(summary: s, accent: accent),
        const SizedBox(height: 14),
        _ReportCard(result: r),
        if (r.objects.isNotEmpty) ...[
          const SizedBox(height: 14),
          _ObjectList(objects: r.objects),
        ],
        const SizedBox(height: 14),
        _Metrics(result: r),
        const SizedBox(height: 20),
        FilledButton.icon(
          onPressed: () => Navigator.of(context).push(
            MaterialPageRoute(builder: (_) => ChatPage(seedSummary: s)),
          ),
          icon: const Icon(Icons.chat_bubble_outline_rounded, size: 18),
          label: const Text('就这张图继续追问'),
        ),
        const SizedBox(height: 10),
        OutlinedButton.icon(
          onPressed: () => Navigator.of(context).pop(),
          icon: const Icon(Icons.photo_camera_outlined, size: 18),
          label: const Text('回去再拍一张'),
          style: OutlinedButton.styleFrom(
            foregroundColor: AppColors.green,
            padding: const EdgeInsets.symmetric(vertical: 14),
            side: const BorderSide(color: Color(0xFFCFE3D5)),
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
          ),
        ),
      ],
    );
  }

  Color _severityColor(String severity) => switch (severity) {
        '轻' => AppColors.green,
        '中' => AppColors.yellow,
        '重' => AppColors.danger,
        _ => AppColors.inkSoft,
      };
}

/// 等待态：定格帧 + 扫描光带 + 取景角框 + 骨架文案。
///
/// 后端是一趟请求，中间没有阶段回调，所以这里不做百分比进度——只给「在动」的反馈。
/// 编一条假进度条比转圈更骗人，用户看到 80% 卡住反而更慌。
class _AnalyzingView extends StatefulWidget {
  const _AnalyzingView({required this.placeholder});

  final Uint8List? placeholder;

  @override
  State<_AnalyzingView> createState() => _AnalyzingViewState();
}

class _AnalyzingViewState extends State<_AnalyzingView>
    with SingleTickerProviderStateMixin {
  late final AnimationController _controller = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 2400),
  )..repeat();

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 12, 16, 28),
      children: [
        _ScanStage(controller: _controller, placeholder: widget.placeholder),
        const SizedBox(height: 14),
        _PendingCard(controller: _controller),
      ],
    );
  }
}

/// 定格画面：底图压暗，光带上下往复，四角框呼吸
class _ScanStage extends StatelessWidget {
  const _ScanStage({required this.controller, required this.placeholder});

  final Animation<double> controller;
  final Uint8List? placeholder;

  @override
  Widget build(BuildContext context) {
    final img = placeholder;
    return ClipRRect(
      borderRadius: BorderRadius.circular(20),
      child: ColoredBox(
        color: const Color(0xFF11170F),
        child: AspectRatio(
          aspectRatio: 4 / 3,
          child: Stack(
            fit: StackFit.expand,
            children: [
              if (img != null && img.isNotEmpty)
                Image.memory(img, fit: BoxFit.contain, gaplessPlayback: true)
              else
                const Center(
                  child: Icon(Icons.photo_camera_outlined, size: 40, color: Colors.white24),
                ),
              // 压暗一层，光带与角框才看得清
              ColoredBox(color: Colors.black.withValues(alpha: 0.26)),
              AnimatedBuilder(
                animation: controller,
                builder: (context, _) {
                  // 正弦映射到 0→1→0，光带自上而下再折回
                  final wave = (math.sin(controller.value * 2 * math.pi - math.pi / 2) + 1) / 2;
                  return Align(
                    alignment: Alignment(0, Curves.easeInOut.transform(wave) * 2 - 1),
                    child: Container(
                      height: 96,
                      decoration: BoxDecoration(
                        gradient: LinearGradient(
                          begin: Alignment.topCenter,
                          end: Alignment.bottomCenter,
                          colors: [
                            AppColors.greenLight.withValues(alpha: 0),
                            AppColors.greenLight.withValues(alpha: 0.22),
                            AppColors.greenLight.withValues(alpha: 0.48),
                            AppColors.greenLight.withValues(alpha: 0.22),
                            AppColors.greenLight.withValues(alpha: 0),
                          ],
                          stops: const [0, 0.25, 0.5, 0.75, 1],
                        ),
                      ),
                    ),
                  );
                },
              ),
              IgnorePointer(child: CustomPaint(painter: _CornersPainter(progress: controller))),
              Positioned(
                top: 14,
                left: 0,
                right: 0,
                child: Center(
                  child: Container(
                    padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                    decoration: BoxDecoration(
                      color: Colors.black.withValues(alpha: 0.55),
                      borderRadius: BorderRadius.circular(AppShape.chipRadius),
                    ),
                    child: const Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        SizedBox(
                          width: 12,
                          height: 12,
                          child: CircularProgressIndicator(strokeWidth: 1.8, color: Colors.white),
                        ),
                        SizedBox(width: 8),
                        Text('正在分析这一帧',
                            style: TextStyle(color: Colors.white, fontSize: 11.5)),
                      ],
                    ),
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// 四角取景框，透明度跟着动画呼吸
class _CornersPainter extends CustomPainter {
  _CornersPainter({required this.progress}) : super(repaint: progress);

  final Animation<double> progress;

  @override
  void paint(Canvas canvas, Size size) {
    final pulse = 0.4 + 0.35 * (1 - (progress.value * 2 - 1).abs());
    final paint = Paint()
      ..color = Colors.white.withValues(alpha: pulse)
      ..strokeWidth = 2.4
      ..strokeCap = StrokeCap.round
      ..style = PaintingStyle.stroke;

    const inset = 14.0;
    const len = 26.0;
    final l = inset, t = inset;
    final r = size.width - inset, b = size.height - inset;

    final path = Path()
      ..moveTo(l, t + len)
      ..lineTo(l, t)
      ..lineTo(l + len, t)
      ..moveTo(r - len, t)
      ..lineTo(r, t)
      ..lineTo(r, t + len)
      ..moveTo(r, b - len)
      ..lineTo(r, b)
      ..lineTo(r - len, b)
      ..moveTo(l + len, b)
      ..lineTo(l, b)
      ..lineTo(l, b - len);
    canvas.drawPath(path, paint);
  }

  // 重绘由 super(repaint: progress) 驱动，实例比较没有意义
  @override
  bool shouldRepaint(covariant _CornersPainter old) => false;
}

/// 等待卡片：三个跳动的点 + 三条起伏的骨架
class _PendingCard extends StatelessWidget {
  const _PendingCard({required this.controller});

  final Animation<double> controller;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(20),
        boxShadow: AppShape.cardShadow,
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Text('生成诊断说明',
                  style: TextStyle(fontSize: 16, fontWeight: FontWeight.w800)),
              const SizedBox(width: 8),
              AnimatedBuilder(
                animation: controller,
                builder: (context, _) => Row(
                  children: [
                    for (var i = 0; i < 3; i++)
                      _Dot(phase: (controller.value + i / 3) % 1),
                  ],
                ),
              ),
            ],
          ),
          const SizedBox(height: 6),
          const Text(
            '模型推理与报告生成通常需要 5–20 秒',
            style: TextStyle(fontSize: 12, color: AppColors.inkSoft),
          ),
          const SizedBox(height: 16),
          AnimatedBuilder(
            animation: controller,
            builder: (context, _) => Column(
              children: [
                for (var i = 0; i < 3; i++)
                  Padding(
                    padding: EdgeInsets.only(bottom: i == 2 ? 0 : 10),
                    child: FractionallySizedBox(
                      widthFactor: [1.0, 0.94, 0.62][i],
                      alignment: Alignment.centerLeft,
                      child: Container(
                        height: 10,
                        decoration: BoxDecoration(
                          color: const Color(0xFFE8EFEA).withValues(
                            alpha: 0.5 +
                                0.5 *
                                    (0.5 +
                                        0.5 *
                                            math.sin(controller.value * 2 * math.pi - i * 1.1)),
                          ),
                          borderRadius: BorderRadius.circular(6),
                        ),
                      ),
                    ),
                  ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

/// 一个跳动的点：相位接近 0.5 时最亮、微微上抬
class _Dot extends StatelessWidget {
  const _Dot({required this.phase});

  final double phase;

  @override
  Widget build(BuildContext context) {
    final lift = 1 - (phase * 2 - 1).abs();
    return Padding(
      padding: const EdgeInsets.only(right: 4),
      child: Transform.translate(
        offset: Offset(0, -3 * lift),
        child: Container(
          width: 6,
          height: 6,
          decoration: BoxDecoration(
            shape: BoxShape.circle,
            color: AppColors.green.withValues(alpha: 0.3 + 0.6 * lift),
          ),
        ),
      ),
    );
  }
}

/// 失败态：把服务端的话原样带出来，给一条重试
class _FailedView extends StatelessWidget {
  const _FailedView({required this.message, this.onRetry});

  final String message;
  final VoidCallback? onRetry;

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.fromLTRB(20, 48, 20, 28),
      children: [
        const Icon(Icons.cloud_off_rounded, size: 44, color: AppColors.inkSoft),
        const SizedBox(height: 14),
        const Text(
          '这一趟没拍成',
          textAlign: TextAlign.center,
          style: TextStyle(fontSize: 17, fontWeight: FontWeight.w800),
        ),
        const SizedBox(height: 8),
        Text(
          message,
          textAlign: TextAlign.center,
          style: const TextStyle(fontSize: 12.5, height: 1.6, color: AppColors.inkSoft),
        ),
        const SizedBox(height: 22),
        if (onRetry != null)
          FilledButton.icon(
            onPressed: onRetry,
            icon: const Icon(Icons.refresh_rounded, size: 18),
            label: const Text('重新拍一次'),
          ),
        const SizedBox(height: 10),
        OutlinedButton(
          onPressed: () => Navigator.of(context).pop(),
          child: const Text('返回'),
        ),
      ],
    );
  }
}

/// 定格图卡：点右上角在「标注」与「原图」之间切换，点图本身进全屏。
class _PhotoCard extends StatelessWidget {
  const _PhotoCard({required this.result, required this.showRaw, required this.onToggle});

  final CaptureResult result;
  final bool showRaw;
  final VoidCallback onToggle;

  @override
  Widget build(BuildContext context) {
    final bytes = showRaw ? result.imageRaw : result.image;
    final ratio = (result.frameW > 0 && result.frameH > 0)
        ? result.frameW / result.frameH
        : 4 / 3;

    // 手机竖屏上一张 16:9 的图只有巴掌大，病斑边缘颜色根本分不出来，
    // 所以整张图可点，进全屏后能双指放大到 6 倍。
    void open() {
      Navigator.of(context).push(
        PageRouteBuilder(
          opaque: true,
          transitionDuration: const Duration(milliseconds: 180),
          pageBuilder: (_, _, _) => _PhotoViewer(result: result, initialRaw: showRaw),
          transitionsBuilder: (_, anim, _, child) => FadeTransition(opacity: anim, child: child),
        ),
      );
    }

    return ClipRRect(
      borderRadius: BorderRadius.circular(20),
      child: GestureDetector(
        onTap: open,
        child: ColoredBox(
          color: const Color(0xFF11170F),
          child: AspectRatio(
            aspectRatio: ratio,
            child: Stack(
              fit: StackFit.expand,
              children: [
                if (bytes.isEmpty)
                  const Center(
                    child: Text('没有取到定格图',
                        style: TextStyle(color: Colors.white54, fontSize: 13)),
                  )
                else
                  Image.memory(bytes, fit: BoxFit.contain, gaplessPlayback: true),
                Positioned(
                  top: 10,
                  right: 10,
                  child: GestureDetector(
                    onTap: onToggle,
                    child: _Pill(
                      icon: showRaw ? Icons.visibility_rounded : Icons.visibility_off_rounded,
                      text: showRaw ? '看标注' : '看原图',
                    ),
                  ),
                ),
                Positioned(
                  bottom: 10,
                  right: 10,
                  child: _Pill(icon: Icons.zoom_out_map_rounded, text: '点击放大'),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// 图上的小胶囊标签
class _Pill extends StatelessWidget {
  const _Pill({required this.icon, required this.text});
  final IconData icon;
  final String text;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
      decoration: BoxDecoration(
        color: Colors.black.withValues(alpha: 0.58),
        borderRadius: BorderRadius.circular(AppShape.chipRadius),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 15, color: Colors.white),
          const SizedBox(width: 6),
          Text(text, style: const TextStyle(color: Colors.white, fontSize: 12)),
        ],
      ),
    );
  }
}

/// 全屏看图：黑底、双指缩放，「填充」把图放大到铺满屏幕。
///
/// 手机竖屏看横图，完整显示只有一窄条；要认病斑边缘就得放大。
/// 填充模式不裁掉图本身（Image 用 cover 只影响显示区域），配合缩放够用。
class _PhotoViewer extends StatefulWidget {
  const _PhotoViewer({required this.result, required this.initialRaw});

  final CaptureResult result;
  final bool initialRaw;

  @override
  State<_PhotoViewer> createState() => _PhotoViewerState();
}

class _PhotoViewerState extends State<_PhotoViewer> {
  late bool _raw = widget.initialRaw;
  bool _fill = false;

  @override
  Widget build(BuildContext context) {
    final bytes = _raw ? widget.result.imageRaw : widget.result.image;
    return Scaffold(
      backgroundColor: Colors.black,
      body: SafeArea(
        child: Stack(
          children: [
            Positioned.fill(
              child: bytes.isEmpty
                  ? const Center(
                      child: Text('没有取到定格图', style: TextStyle(color: Colors.white54)),
                    )
                  : _fill
                      ? Image.memory(bytes, fit: BoxFit.cover, gaplessPlayback: true)
                      : InteractiveViewer(
                          minScale: 1,
                          maxScale: 6,
                          child: Center(
                            child: Image.memory(bytes,
                                fit: BoxFit.contain, gaplessPlayback: true),
                          ),
                        ),
            ),
            Positioned(
              top: 6,
              left: 6,
              right: 6,
              child: Row(
                children: [
                  _GhostButton(
                    icon: Icons.close_rounded,
                    onTap: () => Navigator.of(context).pop(),
                  ),
                  const Spacer(),
                  _GhostButton(
                    icon: _fill ? Icons.fit_screen_rounded : Icons.crop_free_rounded,
                    text: _fill ? '完整' : '填充',
                    onTap: () => setState(() => _fill = !_fill),
                  ),
                  const SizedBox(width: 8),
                  _GhostButton(
                    text: _raw ? '看标注' : '看原图',
                    onTap: () => setState(() => _raw = !_raw),
                  ),
                ],
              ),
            ),
            if (!_fill)
              const Positioned(
                bottom: 16,
                left: 0,
                right: 0,
                child: Center(
                  child: Text('双指放大看细节',
                      style: TextStyle(color: Colors.white38, fontSize: 11.5)),
                ),
              ),
          ],
        ),
      ),
    );
  }
}

/// 全屏页顶部的半透明按钮
class _GhostButton extends StatelessWidget {
  const _GhostButton({this.icon, this.text, required this.onTap});

  final IconData? icon;
  final String? text;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return GestureDetector(
      onTap: onTap,
      child: Container(
        padding: EdgeInsets.symmetric(horizontal: icon != null && text == null ? 10 : 13, vertical: 9),
        decoration: BoxDecoration(
          color: Colors.white.withValues(alpha: 0.14),
          borderRadius: BorderRadius.circular(AppShape.chipRadius),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            if (icon != null) Icon(icon, size: 17, color: Colors.white),
            if (icon != null && text != null) const SizedBox(width: 6),
            if (text != null)
              Text(text!, style: const TextStyle(color: Colors.white, fontSize: 12.5)),
          ],
        ),
      ),
    );
  }
}

/// 结论卡：类别、严重度、三档指标
class _ConclusionCard extends StatelessWidget {
  const _ConclusionCard({required this.summary, required this.accent});

  final DetectionSummary summary;
  final Color accent;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(20),
        boxShadow: AppShape.cardShadow,
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  summary.label,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(fontSize: 22, fontWeight: FontWeight.w800, color: accent),
                ),
              ),
              _Tag(text: summary.severity, color: accent),
            ],
          ),
          if (summary.kind.isNotEmpty) ...[
            const SizedBox(height: 6),
            Text(summary.kind, style: const TextStyle(fontSize: 12.5, color: AppColors.inkSoft)),
          ],
          const SizedBox(height: 14),
          Row(
            children: [
              _Metric(label: '置信度', value: '${(summary.conf * 100).toStringAsFixed(0)}%'),
              _Metric(label: '病斑覆盖', value: '${(summary.coverage * 100).toStringAsFixed(1)}%'),
              _Metric(label: '检出', value: '${summary.count} 处'),
            ],
          ),
        ],
      ),
    );
  }
}

/// 报告卡：四段说明，逐段留白；来源是本地规则时明确标出来
class _ReportCard extends StatelessWidget {
  const _ReportCard({required this.result});
  final CaptureResult result;

  @override
  Widget build(BuildContext context) {
    final cloud = result.provider == 'cloud';
    return Container(
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(20),
        boxShadow: AppShape.cardShadow,
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Text('诊断说明', style: TextStyle(fontSize: 16, fontWeight: FontWeight.w800)),
              const Spacer(),
              _Tag(
                text: cloud ? '云端模型' : '本地规则',
                color: cloud ? AppColors.blue : AppColors.inkSoft,
              ),
            ],
          ),
          const SizedBox(height: 12),
          if (result.paragraphs.isEmpty)
            const Text('这次没有生成说明。', style: TextStyle(fontSize: 13, color: AppColors.inkSoft))
          else
            for (var i = 0; i < result.paragraphs.length; i++)
              Padding(
                padding: EdgeInsets.only(bottom: i == result.paragraphs.length - 1 ? 0 : 12),
                child: Text(
                  result.paragraphs[i],
                  style: const TextStyle(fontSize: 13.5, height: 1.75, color: AppColors.ink),
                ),
              ),
          if (!cloud) ...[
            const SizedBox(height: 12),
            const Text(
              '云端模型当前不可用，这份说明由本地规则按检测结果拼接，未经过语义生成。',
              style: TextStyle(fontSize: 11.5, height: 1.5, color: AppColors.inkSoft),
            ),
          ],
        ],
      ),
    );
  }
}

/// 逐处明细：哪里、多可信、占多大
class _ObjectList extends StatelessWidget {
  const _ObjectList({required this.objects});
  final List<DetectedObject> objects;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(20),
        boxShadow: AppShape.cardShadow,
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('检出明细（${objects.length} 处）',
              style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w800)),
          const SizedBox(height: 12),
          for (var i = 0; i < objects.length; i++)
            Padding(
              padding: EdgeInsets.only(bottom: i == objects.length - 1 ? 0 : 10),
              child: Row(
                children: [
                  Container(
                    width: 22,
                    height: 22,
                    alignment: Alignment.center,
                    decoration: const BoxDecoration(
                      color: Color(0xFFEDF5EF),
                      shape: BoxShape.circle,
                    ),
                    child: Text('${i + 1}',
                        style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w700)),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Text(
                      '${objects[i].name} · ${_position(objects[i].bbox)}',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(fontSize: 13),
                    ),
                  ),
                  Text(
                    '${(objects[i].conf * 100).toStringAsFixed(0)}%  ·  '
                    '${(objects[i].area * 100).toStringAsFixed(1)}%',
                    style: const TextStyle(fontSize: 12, color: AppColors.inkSoft),
                  ),
                ],
              ),
            ),
        ],
      ),
    );
  }
}

/// 底部技术指标：这一帧是谁算的、花了多久
class _Metrics extends StatelessWidget {
  const _Metrics({required this.result});
  final CaptureResult result;

  @override
  Widget build(BuildContext context) {
    final items = <(IconData, String)>[
      (Icons.memory_rounded, result.model.isEmpty ? '模型未知' : result.model),
      (Icons.timer_outlined, '${result.inferMs.toStringAsFixed(0)} ms'),
      (Icons.tag_rounded, '帧 ${result.seq}'),
    ];
    return Wrap(
      spacing: 8,
      runSpacing: 8,
      children: [
        for (final (icon, text) in items)
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
            decoration: BoxDecoration(
              color: const Color(0xFFF0F4F1),
              borderRadius: BorderRadius.circular(AppShape.chipRadius),
            ),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(icon, size: 14, color: AppColors.inkSoft),
                const SizedBox(width: 5),
                Text(text, style: const TextStyle(fontSize: 11.5, color: AppColors.inkSoft)),
              ],
            ),
          ),
      ],
    );
  }
}

class _Metric extends StatelessWidget {
  const _Metric({required this.label, required this.value});
  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(label, style: const TextStyle(fontSize: 11.5, color: AppColors.inkSoft)),
          const SizedBox(height: 3),
          Text(value, style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w700)),
        ],
      ),
    );
  }
}

class _Tag extends StatelessWidget {
  const _Tag({required this.text, required this.color});
  final String text;
  final Color color;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(AppShape.chipRadius),
      ),
      child: Text(text,
          style: TextStyle(color: color, fontSize: 11.5, fontWeight: FontWeight.w700)),
    );
  }
}

/// bbox 中心点 → 左/中/右 + 上/中/下，和后端报告里的说法保持一致
String _position(List<double> bbox) {
  if (bbox.length < 4) return '中部';
  final x = (bbox[0] + bbox[2]) / 2;
  final y = (bbox[1] + bbox[3]) / 2;
  final col = x < 0.34 ? '左' : (x > 0.66 ? '右' : '');
  final row = y < 0.34 ? '上' : (y > 0.66 ? '下' : '');
  if (col.isEmpty && row.isEmpty) return '中部';
  return '$row$col部';
}
