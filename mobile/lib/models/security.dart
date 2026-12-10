/// 安全中心数据，字段与服务端 `/live/security` 一一对应。
///
/// 三层防护清单是静态策略说明，审计日志与统计来自 SQLite，runtime 是
/// 采集/推理/模型的当前运行态——三样东西来源不同，别混成一个列表。
class SecurityOverview {
  final List<SecurityLayer> layers;
  final List<AuditEntry> audits;
  final Map<String, int> categoryCounts;
  final Map<String, int> auditCounts;
  final SecurityRuntime runtime;

  /// 服务端还没部署 `/live/security` 时会回退到 `/api/security/overview`，
  /// 那份数据没有 runtime，页面要把这件事说清楚，别把空值当成正常状态。
  final bool fromFallback;

  const SecurityOverview({
    required this.layers,
    required this.audits,
    required this.categoryCounts,
    required this.auditCounts,
    required this.runtime,
    this.fromFallback = false,
  });

  SecurityOverview get asFallback => SecurityOverview(
        layers: layers,
        audits: audits,
        categoryCounts: categoryCounts,
        auditCounts: auditCounts,
        runtime: runtime,
        fromFallback: true,
      );

  static final empty = SecurityOverview(
    layers: const [],
    audits: const [],
    categoryCounts: const {},
    auditCounts: const {},
    runtime: SecurityRuntime.empty,
  );

  factory SecurityOverview.fromJson(Map<String, dynamic> json) {
    Map<String, int> counts(Map? raw) => (raw ?? const {}).map(
          (k, v) => MapEntry('$k', (v as num?)?.toInt() ?? 0),
        );
    return SecurityOverview(
      layers: ((json['layers'] as List?) ?? const [])
          .whereType<Map>()
          .map((e) => SecurityLayer.fromJson(e.cast<String, dynamic>()))
          .toList(),
      audits: ((json['auditLogs'] as List?) ?? const [])
          .whereType<Map>()
          .map((e) => AuditEntry.fromJson(e.cast<String, dynamic>()))
          .toList(),
      categoryCounts: counts(json['stats'] as Map?),
      auditCounts: counts(json['auditCounts'] as Map?),
      runtime: SecurityRuntime.fromJson(
          ((json['runtime'] as Map?) ?? const {}).cast<String, dynamic>()),
    );
  }
}

/// 一层防护，例如「模型安全」及其下面的若干条措施。
class SecurityLayer {
  final String key;
  final String name;
  final List<SecurityMeasure> items;

  const SecurityLayer({required this.key, required this.name, required this.items});

  factory SecurityLayer.fromJson(Map<String, dynamic> json) => SecurityLayer(
        key: json['key'] as String? ?? '',
        name: json['name'] as String? ?? '',
        items: ((json['items'] as List?) ?? const [])
            .whereType<Map>()
            .map((e) => SecurityMeasure.fromJson(e.cast<String, dynamic>()))
            .toList(),
      );
}

/// 单条措施，按「攻击 → 防护 → 响应 → 审计编号」四段展示。
class SecurityMeasure {
  final String attack;
  final String action;
  final String response;
  final String audit;

  const SecurityMeasure({
    required this.attack,
    required this.action,
    required this.response,
    required this.audit,
  });

  factory SecurityMeasure.fromJson(Map<String, dynamic> json) => SecurityMeasure(
        attack: json['attack'] as String? ?? '',
        action: json['action'] as String? ?? '',
        response: json['response'] as String? ?? '',
        audit: json['audit'] as String? ?? '',
      );
}

/// 一条审计记录。`result` 只有「通过 / 拦截」两类，卡片据此上色。
class AuditEntry {
  final String time;
  final String type;
  final String actor;
  final String result;
  final String detail;

  const AuditEntry({
    required this.time,
    required this.type,
    required this.actor,
    required this.result,
    required this.detail,
  });

  bool get blocked => result == '拦截' || result == '失败';

  factory AuditEntry.fromJson(Map<String, dynamic> json) => AuditEntry(
        time: json['time'] as String? ?? '',
        type: json['type'] as String? ?? '',
        actor: json['actor'] as String? ?? '',
        result: json['result'] as String? ?? '',
        detail: json['detail'] as String? ?? '',
      );
}

/// 安全页顶部的运行态。数值都允许为 0（相机还没出首帧），别拿 0 当异常。
class SecurityRuntime {
  final bool liveToken;
  final bool running;
  final String openError;
  final String streamBackend;
  final String segmenter;
  final double streamFps;
  final double inferFps;
  final double inferMs;
  final double sharpness;
  final int errors;
  final bool llmEnabled;
  final String llmModel;
  final String llmSource;
  final String llmLastError;

  const SecurityRuntime({
    required this.liveToken,
    required this.running,
    required this.openError,
    required this.streamBackend,
    required this.segmenter,
    required this.streamFps,
    required this.inferFps,
    required this.inferMs,
    required this.sharpness,
    required this.errors,
    required this.llmEnabled,
    required this.llmModel,
    required this.llmSource,
    required this.llmLastError,
  });

  static const empty = SecurityRuntime(
    liveToken: false,
    running: false,
    openError: '',
    streamBackend: '-',
    segmenter: '-',
    streamFps: 0,
    inferFps: 0,
    inferMs: 0,
    sharpness: 0,
    errors: 0,
    llmEnabled: false,
    llmModel: '-',
    llmSource: 'none',
    llmLastError: '',
  );

  factory SecurityRuntime.fromJson(Map<String, dynamic> json) => SecurityRuntime(
        liveToken: json['liveToken'] as bool? ?? false,
        running: json['running'] as bool? ?? false,
        openError: json['openError'] as String? ?? '',
        streamBackend: json['streamBackend'] as String? ?? '-',
        segmenter: json['segmenter'] as String? ?? '-',
        streamFps: (json['streamFps'] as num?)?.toDouble() ?? 0,
        inferFps: (json['inferFps'] as num?)?.toDouble() ?? 0,
        inferMs: (json['inferMs'] as num?)?.toDouble() ?? 0,
        sharpness: (json['sharpness'] as num?)?.toDouble() ?? 0,
        errors: (json['errors'] as num?)?.toInt() ?? 0,
        llmEnabled: json['llmEnabled'] as bool? ?? false,
        llmModel: json['llmModel'] as String? ?? '-',
        llmSource: json['llmSource'] as String? ?? 'none',
        llmLastError: json['llmLastError'] as String? ?? '',
      );
}
