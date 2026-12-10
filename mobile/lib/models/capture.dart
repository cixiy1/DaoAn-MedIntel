import 'dart:convert';
import 'dart:typed_data';

import 'detection.dart';

/// 一次拍摄的完整结果，对应后端 `POST /live/capture`。
///
/// 图与结论来自同一帧（seq 对得上），客户端不再自己拼：定格之后画面会继续走，
/// 拿实时结果去做"详情"会对不上图。
class CaptureResult {
  final String id;
  final String label;
  final double ts;
  final int seq;
  final DetectionSummary summary;
  final List<DetectedObject> objects;
  final String model;
  final double inferMs;
  final int frameW;
  final int frameH;

  /// 四段式诊断说明，段间用换行分隔
  final String report;

  /// cloud = 云端模型生成；rule = 本地规则兜底
  final String provider;
  final bool degraded;

  /// 带检测框与掩膜的定格图
  final Uint8List image;

  /// 原始定格图，用于"看原图"
  final Uint8List imageRaw;

  const CaptureResult({
    required this.id,
    required this.label,
    required this.ts,
    required this.seq,
    required this.summary,
    required this.objects,
    required this.model,
    required this.inferMs,
    required this.frameW,
    required this.frameH,
    required this.report,
    required this.provider,
    required this.degraded,
    required this.image,
    required this.imageRaw,
  });

  factory CaptureResult.fromJson(Map<String, dynamic> json) {
    final frame = (json['frame'] as Map?) ?? const {};
    final objs = (json['objects'] as List?) ?? const [];
    return CaptureResult(
      id: json['id'] as String? ?? '',
      label: json['label'] as String? ?? '未知',
      ts: (json['ts'] as num?)?.toDouble() ?? 0,
      seq: (json['seq'] as num?)?.toInt() ?? 0,
      summary: DetectionSummary.fromJson(
          ((json['summary'] as Map?) ?? const {}).cast<String, dynamic>()),
      objects: objs
          .whereType<Map>()
          .map((e) => DetectedObject.fromJson(e.cast<String, dynamic>()))
          .toList(),
      model: json['model'] as String? ?? '',
      inferMs: (json['infer_ms'] as num?)?.toDouble() ?? 0,
      frameW: (frame['w'] as num?)?.toInt() ?? 0,
      frameH: (frame['h'] as num?)?.toInt() ?? 0,
      report: json['report'] as String? ?? '',
      provider: json['provider'] as String? ?? 'rule',
      degraded: json['degraded'] as bool? ?? false,
      image: _decode(json['image']),
      imageRaw: _decode(json['image_raw']),
    );
  }

  /// 报告按空行/换行切成段落，逐段排版比整块 Text 好读
  List<String> get paragraphs => report
      .split('\n')
      .map((p) => p.trim())
      .where((p) => p.isNotEmpty)
      .toList();

  static Uint8List _decode(Object? raw) {
    if (raw is! String || raw.isEmpty) return Uint8List(0);
    try {
      return base64Decode(raw);
    } on FormatException {
      return Uint8List(0);
    }
  }
}
