import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../models/detection.dart';
import '../state/app_state.dart';
import '../theme.dart';
import '../widgets/camera_view.dart';
import 'analysis_page.dart';
import 'chat_page.dart';

/// 实时诊断：树莓派画面 + 掩膜叠加 + 本帧结论。
///
/// 这一页不做任何推理，只负责把 Pi 推过来的画面和结果摆出来。手机上算力有限，
/// 也不该在客户端重跑一遍模型——两边判据不一致比慢更麻烦。
///
/// 快门走 `/live/capture`：服务端定格当前帧、生成详细说明并落一条记录，
/// 客户端拿到的图与结论同源，不会出现「图是这一刻、结论文案是上一刻」的错位。
class ScanPage extends StatefulWidget {
  const ScanPage({super.key});

  @override
  State<ScanPage> createState() => _ScanPageState();
}

class _ScanPageState extends State<ScanPage> {
  bool _saving = false;
  bool _capturing = false;
  String? _savedId;

  @override
  Widget build(BuildContext context) {
    final state = context.watch<AppState>();
    final d = state.detection;

    // 宽屏用 contain（左栏够宽，别裁病斑）；手机竖屏用 cover，
    // 否则 16:9 的横置画面锁在 4:3 里只有巴掌大，病斑根本看不清。
    Widget buildPreview(BoxFit fit) => Stack(
          fit: StackFit.expand,
          children: [
            CameraView(frames: state.frames, detection: d, fit: fit),
            Positioned(
              left: 0,
              right: 0,
              bottom: 16,
              child: Center(
                child: _Shutter(busy: _capturing, onTap: _shoot),
              ),
            ),
          ],
        );
    final panel = _ResultPanel(
      detection: d,
      status: state.status,
      saving: _saving,
      savedId: _savedId,
      onSave: () => _save(d.summary),
      onAsk: () => Navigator.of(context).push(
        MaterialPageRoute(builder: (_) => ChatPage(seedSummary: d.summary)),
      ),
    );

    return Scaffold(
      backgroundColor: const Color(0xFF0E1512),
      appBar: AppBar(
        backgroundColor: Colors.transparent,
        foregroundColor: Colors.white,
        title: const Text('实时诊断', style: TextStyle(fontWeight: FontWeight.w700)),
        actions: [
          Padding(
            padding: const EdgeInsets.only(right: 16),
            child: _StatusChip(connected: state.wsConnected),
          ),
        ],
      ),
      body: SafeArea(
        top: false,
        child: LayoutBuilder(
          builder: (context, box) {
            final wide = box.maxWidth >= 900;
            if (wide) {
              return Padding(
                padding: const EdgeInsets.fromLTRB(24, 8, 24, 24),
                child: Row(
                  // 拉伸对齐：左栏要撑满高度，否则画面会按自身比例把容器高度压回 4:3
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Expanded(flex: 3, child: buildPreview(BoxFit.contain)),
                    const SizedBox(width: 20),
                    SizedBox(
                      width: 360,
                      child: SingleChildScrollView(
                        child: Align(alignment: Alignment.topCenter, child: panel),
                      ),
                    ),
                  ],
                ),
              );
            }
            // 手机竖屏：画面吃掉大半高度，本帧结论收进底部可滚动的一块。
            // 之前画面锁 4:3、结论铺满下半屏，画面只占四成，等于把屏幕大半让给了文字。
            final panelMax = math.min(360.0, box.maxHeight * 0.38);
            return Column(
              children: [
                Expanded(
                  child: Padding(
                    padding: const EdgeInsets.fromLTRB(12, 4, 12, 0),
                    child: buildPreview(BoxFit.cover),
                  ),
                ),
                ConstrainedBox(
                  constraints: BoxConstraints(maxHeight: panelMax),
                  child: SingleChildScrollView(
                    padding: const EdgeInsets.fromLTRB(16, 14, 16, 16),
                    child: panel,
                  ),
                ),
              ],
            );
          },
        ),
      ),
    );
  }

  /// 点快门：立刻进详情页，请求在那一页跑。
  ///
  /// 以前要等 `/live/capture` 整个回来才跳页，服务端还要调云端模型写说明，
  /// 用户对着快门转十几秒看不到任何反应。现在把等待搬进详情页：先把刚看到的
  /// 这一帧垫上去、配上推理动画，结果回来原地替换。
  Future<void> _shoot() async {
    if (_capturing) return;
    final state = context.read<AppState>();
    final nav = Navigator.of(context);
    final preview = state.lastFrame;
    setState(() => _capturing = true);
    await nav.push(
      MaterialPageRoute(
        builder: (_) => AnalysisPage(
          placeholder: preview,
          task: () => state.api.capture(),
        ),
      ),
    );
    if (mounted) setState(() => _capturing = false);
  }

  /// 把当前结论写进数据库，按钮上给出结果
  Future<void> _save(DetectionSummary summary) async {
    if (_saving) return;
    setState(() {
      _saving = true;
      _savedId = null;
    });
    try {
      final id = await context.read<AppState>().api.record(summary);
      if (!mounted) return;
      setState(() => _savedId = id);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('已保存：$id'), behavior: SnackBarBehavior.floating),
      );
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('保存失败：$e'), backgroundColor: AppColors.danger, behavior: SnackBarBehavior.floating),
      );
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }
}

/// 快门：白圈 + 内圆，处理中转成进度环并禁点
class _Shutter extends StatelessWidget {
  const _Shutter({required this.busy, required this.onTap});
  final bool busy;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        GestureDetector(
          onTap: busy ? null : onTap,
          child: Container(
            width: 68,
            height: 68,
            decoration: BoxDecoration(
              shape: BoxShape.circle,
              border: Border.all(color: Colors.white.withValues(alpha: 0.9), width: 3),
              color: Colors.black.withValues(alpha: 0.22),
            ),
            child: Center(
              child: busy
                  ? const SizedBox(
                      width: 26,
                      height: 26,
                      child: CircularProgressIndicator(strokeWidth: 2.6, color: Colors.white),
                    )
                  : Container(
                      width: 50,
                      height: 50,
                      decoration: const BoxDecoration(color: Colors.white, shape: BoxShape.circle),
                    ),
            ),
          ),
        ),
        const SizedBox(height: 8),
        Container(
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 5),
          decoration: BoxDecoration(
            color: Colors.black.withValues(alpha: 0.45),
            borderRadius: BorderRadius.circular(AppShape.chipRadius),
          ),
          child: const Text(
            '拍摄并详细分析',
            style: TextStyle(color: Colors.white, fontSize: 11.5),
          ),
        ),
      ],
    );
  }
}

class _StatusChip extends StatelessWidget {
  const _StatusChip({required this.connected});
  final bool connected;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
      decoration: BoxDecoration(
        color: Colors.white.withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(AppShape.chipRadius),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Container(
            width: 7,
            height: 7,
            decoration: BoxDecoration(
              color: connected ? AppColors.greenLight : AppColors.yellow,
              shape: BoxShape.circle,
            ),
          ),
          const SizedBox(width: 7),
          Text(
            connected ? '已连接' : '重连中',
            style: const TextStyle(color: Colors.white70, fontSize: 12),
          ),
        ],
      ),
    );
  }
}

/// 结果面板：本帧结论、处置建议、指标与操作按钮
class _ResultPanel extends StatelessWidget {
  const _ResultPanel({
    required this.detection,
    required this.status,
    required this.saving,
    required this.savedId,
    required this.onSave,
    required this.onAsk,
  });

  final Detection detection;
  final ServerStatus? status;
  final bool saving;
  final String? savedId;
  final Future<void> Function() onSave;
  final VoidCallback onAsk;

  @override
  Widget build(BuildContext context) {
    final s = detection.summary;
    final hasResult = detection.objects.isNotEmpty;
    final accent = hasResult ? _severityColor(s.severity) : AppColors.inkSoft;

    return Container(
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(20),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  s.label,
                  style: TextStyle(fontSize: 21, fontWeight: FontWeight.w800, color: accent),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
              ),
              _Badge(text: s.severity, color: accent),
            ],
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              _Metric(label: '置信度', value: '${(s.conf * 100).toStringAsFixed(0)}%'),
              _Metric(label: '病斑覆盖', value: '${(s.coverage * 100).toStringAsFixed(1)}%'),
              _Metric(label: '实例数', value: '${s.count}'),
            ],
          ),
          if (s.advice.isNotEmpty) ...[
            const SizedBox(height: 14),
            Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: const Color(0xFFF4F9F5),
                borderRadius: BorderRadius.circular(12),
              ),
              child: Text(s.advice, style: const TextStyle(fontSize: 12.8, height: 1.6, color: AppColors.inkSoft)),
            ),
          ],
          const SizedBox(height: 14),
          Wrap(
            spacing: 10,
            runSpacing: 8,
            children: [
              _Chip(icon: Icons.memory_rounded, text: detection.model.isEmpty ? '模型待载入' : detection.model),
              _Chip(icon: Icons.timer_outlined, text: '${detection.inferMs.toStringAsFixed(0)} ms'),
              if (status != null) _Chip(icon: Icons.speed_rounded, text: '画面 ${status!.streamFps.toStringAsFixed(1)} fps'),
            ],
          ),
          const SizedBox(height: 16),
          Row(
            children: [
              Expanded(
                child: FilledButton.icon(
                  onPressed: hasResult && !saving ? onSave : null,
                  icon: saving
                      ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                      : const Icon(Icons.save_alt_rounded, size: 18),
                  label: Text(savedId == null ? '保存本次结论' : '已保存 $savedId'),
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: OutlinedButton.icon(
                  onPressed: onAsk,
                  icon: const Icon(Icons.chat_bubble_outline_rounded, size: 18),
                  label: const Text('问 AI'),
                  style: OutlinedButton.styleFrom(
                    foregroundColor: AppColors.green,
                    padding: const EdgeInsets.symmetric(vertical: 14),
                    side: const BorderSide(color: Color(0xFFCFE3D5)),
                    shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
                  ),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }

  Color _severityColor(String severity) => switch (severity) {
        '轻' => AppColors.green,
        '中' => AppColors.yellow,
        '重' => AppColors.danger,
        _ => AppColors.inkSoft,
      };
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
          const SizedBox(height: 2),
          Text(value, style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w700)),
        ],
      ),
    );
  }
}

class _Chip extends StatelessWidget {
  const _Chip({required this.icon, required this.text});
  final IconData icon;
  final String text;

  @override
  Widget build(BuildContext context) {
    return Container(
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
    );
  }
}

class _Badge extends StatelessWidget {
  const _Badge({required this.text, required this.color});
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
      child: Text(text, style: TextStyle(color: color, fontSize: 12, fontWeight: FontWeight.w700)),
    );
  }
}
