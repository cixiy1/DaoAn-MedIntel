/// 一帧的检测结果。字段与 Pi 端 `/live/ws` 推的 JSON 一一对应。
class Detection {
  final int seq;
  final double ts;
  final String model;
  final double inferMs;
  final int frameW;
  final int frameH;
  final List<DetectedObject> objects;
  final DetectionSummary summary;
  final bool ok;

  const Detection({
    required this.seq,
    required this.ts,
    required this.model,
    required this.inferMs,
    required this.frameW,
    required this.frameH,
    required this.objects,
    required this.summary,
    required this.ok,
  });

  factory Detection.empty() => const Detection(
        seq: 0,
        ts: 0,
        model: '',
        inferMs: 0,
        frameW: 0,
        frameH: 0,
        objects: [],
        summary: DetectionSummary.empty,
        ok: false,
      );

  factory Detection.fromJson(Map<String, dynamic> json) {
    final frame = (json['frame'] as Map?) ?? const {};
    final objs = (json['objects'] as List?) ?? const [];
    return Detection(
      seq: (json['seq'] as num?)?.toInt() ?? 0,
      ts: (json['ts'] as num?)?.toDouble() ?? 0,
      model: json['model'] as String? ?? '',
      inferMs: (json['infer_ms'] as num?)?.toDouble() ?? 0,
      frameW: (frame['w'] as num?)?.toInt() ?? 0,
      frameH: (frame['h'] as num?)?.toInt() ?? 0,
      objects: objs
          .whereType<Map>()
          .map((e) => DetectedObject.fromJson(e.cast<String, dynamic>()))
          .toList(),
      summary: DetectionSummary.fromJson(
          ((json['summary'] as Map?) ?? const {}).cast<String, dynamic>()),
      ok: json['ok'] as bool? ?? false,
    );
  }

  bool get isEmpty => objects.isEmpty;
}

/// 单个病害实例。坐标是 0–1 归一化，绘制时乘控件尺寸。
class DetectedObject {
  final int cls;
  final String name;
  final String kind;
  final double conf;
  final List<double> bbox; // x1 y1 x2 y2
  final double area;
  final List<List<double>> polygon;

  const DetectedObject({
    required this.cls,
    required this.name,
    required this.kind,
    required this.conf,
    required this.bbox,
    required this.area,
    required this.polygon,
  });

  factory DetectedObject.fromJson(Map<String, dynamic> json) {
    final rawBox = (json['bbox'] as List?) ?? const [0, 0, 1, 1];
    final rawPoly = (json['polygon'] as List?) ?? const [];
    return DetectedObject(
      cls: (json['cls'] as num?)?.toInt() ?? 0,
      name: json['name'] as String? ?? '未知',
      kind: json['kind'] as String? ?? '',
      conf: (json['conf'] as num?)?.toDouble() ?? 0,
      bbox: rawBox.map((e) => (e as num).toDouble()).toList(),
      area: (json['area'] as num?)?.toDouble() ?? 0,
      polygon: rawPoly
          .whereType<List>()
          .map((p) => p.map((e) => (e as num).toDouble()).toList())
          .toList(),
    );
  }
}

/// 整帧结论：取面积最大的实例，附严重度与处置建议。
class DetectionSummary {
  final String label;
  final String kind;
  final double conf;
  final double coverage;
  final String severity;
  final int count;
  final String advice;

  const DetectionSummary({
    required this.label,
    required this.kind,
    required this.conf,
    required this.coverage,
    required this.severity,
    required this.count,
    required this.advice,
  });

  static const empty = DetectionSummary(
    label: '等待首帧',
    kind: '',
    conf: 0,
    coverage: 0,
    severity: '-',
    count: 0,
    advice: '',
  );

  factory DetectionSummary.fromJson(Map<String, dynamic> json) => DetectionSummary(
        label: json['label'] as String? ?? '未知',
        kind: json['kind'] as String? ?? '',
        conf: (json['conf'] as num?)?.toDouble() ?? 0,
        coverage: (json['coverage'] as num?)?.toDouble() ?? 0,
        severity: json['severity'] as String? ?? '-',
        count: (json['count'] as num?)?.toInt() ?? 0,
        advice: json['advice'] as String? ?? '',
      );

  Map<String, dynamic> toContextJson() => {
        'label': label,
        'conf': conf,
        'coverage': coverage,
        'severity': severity,
        'count': count,
      };
}

/// 一条历史记录，来自 `/live/history`。
///
/// `explanation` 是当时落库的那份报告（定格分析为完整四段说明，
/// 只存结论的记录为一句处置建议）。数据库不存原图，fileName 只用来
/// 区分记录来源，别拿它去拼图片 URL。
class DiagnosisRecord {
  final String id;
  final String category;
  final double confidence;
  final bool isUnknown;
  final String fileName;
  final String explanation;
  final String user;
  final String createdAt;
  final String risk;

  const DiagnosisRecord({
    required this.id,
    required this.category,
    required this.confidence,
    required this.isUnknown,
    required this.fileName,
    required this.explanation,
    required this.user,
    required this.createdAt,
    required this.risk,
  });

  /// 服务端给 capture 记录写的是 `capture-<ts>.jpg`，只存结论的是 `live-<ts>.jpg`。
  bool get fromCapture => fileName.startsWith('capture-');

  String get sourceLabel => fromCapture ? '定格分析' : '实时结论';

  factory DiagnosisRecord.fromJson(Map<String, dynamic> json) {
    // 服务端还没更新时只有 risk 文案，拿它兜一下低置信标记，避免旧记录被标成正常。
    final risk = json['risk'] as String? ?? '';
    return DiagnosisRecord(
      id: json['id'] as String? ?? '',
      category: json['category'] as String? ?? '未知',
      confidence: (json['confidence'] as num?)?.toDouble() ?? 0,
      isUnknown: json['isUnknown'] as bool? ?? risk.contains('低置信'),
      fileName: json['fileName'] as String? ?? '',
      explanation: json['explanation'] as String? ?? '',
      user: json['user'] as String? ?? '',
      createdAt: json['createdAt'] as String? ?? '',
      risk: risk,
    );
  }
}

/// 服务端状态，设置页用来判断链路是否正常。
class ServerStatus {
  final bool running;
  final String streamBackend;
  final String segmenter;
  final double streamFps;
  final double inferMs;
  final int errors;
  final String openError;

  const ServerStatus({
    required this.running,
    required this.streamBackend,
    required this.segmenter,
    required this.streamFps,
    required this.inferMs,
    required this.errors,
    required this.openError,
  });

  factory ServerStatus.fromJson(Map<String, dynamic> json) {
    final stream = (json['stream'] as Map?) ?? const {};
    return ServerStatus(
      running: json['running'] as bool? ?? false,
      streamBackend: stream['backend'] as String? ?? '-',
      segmenter: json['segmenter'] as String? ?? '-',
      streamFps: (json['stream_fps'] as num?)?.toDouble() ?? 0,
      inferMs: (json['infer_ms_median'] as num?)?.toDouble() ?? 0,
      errors: (json['errors'] as num?)?.toInt() ?? 0,
      openError: json['open_error'] as String? ?? '',
    );
  }
}
