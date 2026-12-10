import 'package:daoan_live/models/detection.dart';
import 'package:daoan_live/models/security.dart';
import 'package:flutter_test/flutter_test.dart';

/// 历史与安全两个页面都靠 JSON 解析吃饭：服务端加字段、旧版服务端缺字段，
/// 这两种情况都不能让页面崩。这里只测解析，不测布局。
void main() {
  test('历史记录带出报告全文、来源与低置信标记', () {
    final r = DiagnosisRecord.fromJson({
      'id': 'D20261202-abcd',
      'category': '稻瘟病',
      'confidence': 0.78,
      'isUnknown': false,
      'fileName': 'capture-1764600000.jpg',
      'explanation': '第一段。\n第二段。',
      'user': '农户A',
      'createdAt': '2026-12-02 03:11',
      'risk': '高于阈值 · 正常出具',
    });

    expect(r.fromCapture, isTrue);
    expect(r.sourceLabel, '定格分析');
    expect(r.explanation.split('\n').length, 2);
    expect(r.isUnknown, isFalse);
    expect(r.confidence, 0.78);
  });

  test('旧版服务端只给 risk 时，低置信记录仍被标出来', () {
    final old = DiagnosisRecord.fromJson({
      'id': 'D20260925',
      'category': '未知/需复核',
      'confidence': 0.42,
      'user': '农技员B',
      'createdAt': '2026-09-25 11:05',
      'risk': '低置信已拒识',
    });

    expect(old.isUnknown, isTrue);
    expect(old.fromCapture, isFalse);
    expect(old.sourceLabel, '实时结论');
    expect(old.explanation, isEmpty);
  });

  test('字段全缺时解析不抛异常', () {
    final r = DiagnosisRecord.fromJson({});
    expect(r.category, '未知');
    expect(r.confidence, 0);
    expect(r.isUnknown, isFalse);

    final s = SecurityOverview.fromJson({});
    expect(s.layers, isEmpty);
    expect(s.audits, isEmpty);
    expect(s.runtime.running, isFalse);
  });

  test('兼容来源会打标记，且不改动其它字段', () {
    final s = SecurityOverview.fromJson({'stats': {'稻瘟病': 2}});
    expect(s.fromFallback, isFalse);
    final fallback = s.asFallback;
    expect(fallback.fromFallback, isTrue);
    expect(fallback.categoryCounts['稻瘟病'], 2);
  });

  test('安全概览：三层防护、审计日志、统计与运行态', () {
    final s = SecurityOverview.fromJson({
      'layers': [
        {
          'key': 'model',
          'name': '模型安全',
          'items': [
            {
              'attack': '提示词注入',
              'action': '检索文档视为不可信',
              'response': '拦截并拒答',
              'audit': 'audit_inject_202',
            },
          ],
        },
      ],
      'auditLogs': [
        {
          'time': '2026-12-02 03:11',
          'type': '用药兜底',
          'actor': 'system',
          'result': '拦截',
          'detail': '报告含具体用量，已替换',
        },
        {
          'time': '2026-12-02 03:10',
          'type': '问答',
          'actor': '农户A',
          'result': '通过',
          'detail': '稻瘟病怎么防治',
        },
      ],
      'stats': {'稻瘟病': 3, '白叶枯病': 1},
      'auditCounts': {'拦截': 2, '通过': 5},
      'runtime': {
        'liveToken': true,
        'running': true,
        'streamBackend': 'picamera2',
        'segmenter': 'rice_seg.onnx',
        'streamFps': 19.5,
        'inferFps': 3.1,
        'inferMs': 295.0,
        'sharpness': 15.4,
        'errors': 0,
        'llmEnabled': true,
        'llmModel': 'deepseek-chat',
        'llmSource': 'saved',
      },
    });

    expect(s.layers.single.name, '模型安全');
    expect(s.layers.single.items.single.audit, 'audit_inject_202');
    expect(s.audits.first.blocked, isTrue);
    expect(s.audits.last.blocked, isFalse);
    expect(s.categoryCounts['稻瘟病'], 3);
    expect(s.auditCounts['拦截'], 2);
    expect(s.runtime.liveToken, isTrue);
    expect(s.runtime.streamFps, 19.5);
    expect(s.runtime.llmModel, 'deepseek-chat');
  });
}
