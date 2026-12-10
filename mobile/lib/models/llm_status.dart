/// 文本模型配置的当前状态，对应服务端 `GET /live/llm`。
///
/// 这里只放展示用的字段。Key 明文不回传，`keyHint` 是服务端打好码的尾四位。
class LlmStatus {
  final bool enabled;
  final bool saved;
  final String source; // settings / env / none
  final String provider;
  final String baseUrl;
  final String model;
  final String keyHint;
  final double timeout;
  final String lastError;
  final List<LlmPreset> presets;

  const LlmStatus({
    required this.enabled,
    required this.saved,
    required this.source,
    required this.provider,
    required this.baseUrl,
    required this.model,
    required this.keyHint,
    required this.timeout,
    required this.lastError,
    required this.presets,
  });

  factory LlmStatus.empty() => const LlmStatus(
        enabled: false,
        saved: false,
        source: 'none',
        provider: '',
        baseUrl: '',
        model: '',
        keyHint: '',
        timeout: 30,
        lastError: '',
        presets: [],
      );

  factory LlmStatus.fromJson(Map<String, dynamic> json) {
    final raw = (json['presets'] as Map?) ?? const {};
    return LlmStatus(
      enabled: json['enabled'] as bool? ?? false,
      saved: json['saved'] as bool? ?? false,
      source: json['source'] as String? ?? 'none',
      provider: json['provider'] as String? ?? '',
      baseUrl: json['baseUrl'] as String? ?? '',
      model: json['model'] as String? ?? '',
      keyHint: json['keyHint'] as String? ?? '',
      timeout: (json['timeout'] as num?)?.toDouble() ?? 30,
      lastError: json['lastError'] as String? ?? '',
      presets: raw.entries
          .where((e) => e.value is Map)
          .map((e) => LlmPreset.fromJson(e.key, (e.value as Map).cast<String, dynamic>()))
          .toList(),
    );
  }

  LlmPreset? presetOf(String id) {
    for (final p in presets) {
      if (p.id == id) return p;
    }
    return null;
  }

  String get sourceLabel => switch (source) {
        'settings' => '设置页配置',
        'env' => '环境变量',
        _ => '未配置',
      };
}

class LlmPreset {
  final String id;
  final String label;
  final String baseUrl;
  final String model;

  const LlmPreset({
    required this.id,
    required this.label,
    required this.baseUrl,
    required this.model,
  });

  factory LlmPreset.fromJson(String id, Map<String, dynamic> json) => LlmPreset(
        id: id,
        label: json['label'] as String? ?? id,
        baseUrl: json['base_url'] as String? ?? '',
        model: json['model'] as String? ?? '',
      );
}
