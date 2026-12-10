import 'dart:typed_data';

import 'package:flutter/material.dart';

import '../models/detection.dart';
import '../theme.dart';
import 'detection_overlay.dart';

/// 实时画面：MJPEG 帧 + 检测叠加。
///
/// 没有帧时不留黑块，给一段提示——田里断网的时候占位比黑屏有用。
class CameraView extends StatelessWidget {
  const CameraView({
    super.key,
    required this.frames,
    required this.detection,
    this.showOverlay = true,
    this.borderRadius = 22,
    this.fit = BoxFit.contain,
  });

  final Stream<Uint8List>? frames;
  final Detection detection;
  final bool showOverlay;
  final double borderRadius;

  /// contain 保留整幅画面（四周留黑），cover 铺满容器（裁掉两边）。
  /// 手机竖屏看横置摄像头时用 cover，画面才占得住地方。
  final BoxFit fit;

  @override
  Widget build(BuildContext context) {
    final w = detection.frameW;
    final h = detection.frameH;
    final ratio = (w > 0 && h > 0) ? w / h : 16 / 9;

    final content = StreamBuilder<Uint8List>(
      stream: frames,
      builder: (context, snapshot) {
        final frame = snapshot.data;
        if (frame == null) {
          return const _Placeholder();
        }
        // 外层已按帧比例定了画布尺寸，这里直接铺满，避免再算一次 fit
        return Image.memory(
          frame,
          gaplessPlayback: true,
          fit: BoxFit.fill,
          filterQuality: FilterQuality.low,
        );
      },
    );

    // 画面与叠加层画在同一块固定比例的画布上，再由 FittedBox 统一缩放。
    // 这样 cover 裁边时框和掩膜跟着一起裁，不会出现「图裁了、框没裁」的错位。
    final stage = SizedBox(
      width: 640,
      height: 640 / ratio,
      child: showOverlay
          ? DetectionOverlay(detection: detection, child: content)
          : content,
    );

    return ClipRRect(
      borderRadius: BorderRadius.circular(borderRadius),
      child: ColoredBox(
        color: const Color(0xFF11170F),
        child: SizedBox.expand(
          child: FittedBox(
            fit: fit,
            clipBehavior: Clip.hardEdge,
            child: stage,
          ),
        ),
      ),
    );
  }
}

class _Placeholder extends StatelessWidget {
  const _Placeholder();

  @override
  Widget build(BuildContext context) {
    return const Center(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          SizedBox(
            width: 26,
            height: 26,
            child: CircularProgressIndicator(strokeWidth: 2.4, color: AppColors.greenLight),
          ),
          SizedBox(height: 12),
          Text('等待树莓派画面…', style: TextStyle(color: Colors.white70, fontSize: 13)),
          SizedBox(height: 4),
          Text('检查设置页里的服务器地址', style: TextStyle(color: Colors.white38, fontSize: 11)),
        ],
      ),
    );
  }
}
