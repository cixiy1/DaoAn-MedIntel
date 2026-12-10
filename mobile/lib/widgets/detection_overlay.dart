import 'package:flutter/material.dart';

import '../models/detection.dart';

/// 检测结果叠加层：在画面上画掩膜多边形、框与标签。
///
/// 坐标都是 0–1 归一化，这里乘上实际尺寸。这样画面分辨率变了、控件被拉伸了，
/// 框也不会跑到别处去。
class DetectionOverlay extends StatelessWidget {
  const DetectionOverlay({super.key, required this.detection, required this.child});

  final Detection detection;
  final Widget child;

  @override
  Widget build(BuildContext context) {
    return Stack(
      fit: StackFit.expand,
      children: [
        child,
        if (detection.objects.isNotEmpty)
          Positioned.fill(
            child: CustomPaint(painter: _MaskPainter(detection), isComplex: false),
          ),
      ],
    );
  }
}

/// 每个类别一个固定颜色，同一份画面里颜色不跳。
class _Palette {
  static const colors = [
    Color(0xFFE4572E),
    Color(0xFF17A398),
    Color(0xFFF2B134),
    Color(0xFF8E6FD8),
    Color(0xFF3593E0),
    Color(0xFFD64A8A),
  ];

  static Color of(int index) => colors[index % colors.length];
}

class _MaskPainter extends CustomPainter {
  _MaskPainter(this.detection);

  final Detection detection;

  @override
  void paint(Canvas canvas, Size size) {
    for (var i = 0; i < detection.objects.length; i++) {
      final obj = detection.objects[i];
      final color = _Palette.of(obj.cls + i);

      // 掩膜轮廓：有多边形就用它，没有就退化成框
      if (obj.polygon.length >= 3) {
        final path = Path();
        for (var k = 0; k < obj.polygon.length; k++) {
          final p = obj.polygon[k];
          final dx = p[0] * size.width;
          final dy = p[1] * size.height;
          if (k == 0) {
            path.moveTo(dx, dy);
          } else {
            path.lineTo(dx, dy);
          }
        }
        path.close();
        canvas.drawPath(path, Paint()..color = color.withValues(alpha: 0.22));
        canvas.drawPath(
          path,
          Paint()
            ..color = color
            ..style = PaintingStyle.stroke
            ..strokeWidth = 2.2,
        );
      }

      if (obj.bbox.length == 4) {
        final rect = Rect.fromLTRB(
          obj.bbox[0] * size.width,
          obj.bbox[1] * size.height,
          obj.bbox[2] * size.width,
          obj.bbox[3] * size.height,
        );
        final box = Paint()
          ..color = color.withValues(alpha: 0.9)
          ..style = PaintingStyle.stroke
          ..strokeWidth = 1.6;
        canvas.drawRRect(
          RRect.fromRectAndRadius(rect, const Radius.circular(8)),
          box,
        );
        _drawLabel(canvas, rect, '${obj.name} ${(obj.conf * 100).toStringAsFixed(0)}%', color, size);
      }
    }
  }

  /// 标签画在框上方；贴到画面顶边时翻到框内，避免被裁掉。
  void _drawLabel(Canvas canvas, Rect rect, String text, Color color, Size size) {
    final painter = TextPainter(
      text: TextSpan(
        text: text,
        style: const TextStyle(color: Colors.white, fontSize: 12, fontWeight: FontWeight.w600),
      ),
      textDirection: TextDirection.ltr,
    )..layout(maxWidth: size.width * 0.8);

    const padH = 7.0;
    const padV = 4.0;
    final w = painter.width + padH * 2;
    final h = painter.height + padV * 2;
    var left = rect.left;
    if (left + w > size.width) left = size.width - w;
    var top = rect.top - h - 4;
    if (top < 0) top = rect.top + 4;

    final bg = RRect.fromRectAndRadius(Rect.fromLTWH(left, top, w, h), const Radius.circular(7));
    canvas.drawRRect(bg, Paint()..color = color.withValues(alpha: 0.92));
    painter.paint(canvas, Offset(left + padH, top + padV));
  }

  @override
  bool shouldRepaint(covariant _MaskPainter old) => old.detection.seq != detection.seq;
}
