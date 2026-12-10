import 'package:daoan_live/models/detection.dart';
import 'package:daoan_live/models/security.dart';
import 'package:daoan_live/pages/history_page.dart';
import 'package:daoan_live/pages/security_page.dart';
import 'package:daoan_live/services/api_client.dart';
import 'package:daoan_live/state/app_state.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';

/// 两个页面都从网络取数，这里用假的 AppState 把数据喂进去，
/// 只验证窄屏下能渲染、历史记录能点开，不依赖树莓派开机。
class _FakeApi extends ApiClient {
  _FakeApi({this.fallback = false}) : super(baseUrl: 'http://127.0.0.1:8000');
  final bool fallback;

  @override
  Future<List<DiagnosisRecord>> history({int limit = 30}) async => [
        DiagnosisRecord.fromJson({
          'id': 'D20261202-abcd',
          'category': '稻瘟病',
          'confidence': 0.78,
          'isUnknown': false,
          'fileName': 'capture-1764600000.jpg',
          'explanation': '画面中检出 1 处病斑。\n接下来三天先做标记。',
          'user': '农户A',
          'createdAt': '2026-12-02 03:11',
          'risk': '高于阈值 · 正常出具',
        }),
        DiagnosisRecord.fromJson({
          'id': 'D20260925',
          'category': '未知/需复核',
          'confidence': 0.42,
          'isUnknown': true,
          'fileName': 'live-1764600001.jpg',
          'explanation': '',
          'user': '农技员B',
          'createdAt': '2026-09-25 11:05',
          'risk': '低置信 · 建议复核',
        }),
      ];

  @override
  Future<SecurityOverview> security() async {
    final data = SecurityOverview.fromJson({
        'layers': [
          {
            'key': 'model',
            'name': '模型安全',
            'items': [
              {
                'attack': '提示词注入',
                'action': '指令约束',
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
        ],
        'stats': {'稻瘟病': 1},
        'auditCounts': {'拦截': 1},
        'runtime': {
          'liveToken': true,
          'running': true,
          'streamBackend': 'picamera2',
          'segmenter': 'rice_seg.onnx',
          'streamFps': 19.5,
          'inferFps': 3.1,
          'inferMs': 295,
          'sharpness': 15.4,
          'errors': 0,
          'llmEnabled': true,
          'llmModel': 'deepseek-chat',
          'llmSource': 'saved',
        },
    });
    return fallback ? data.asFallback : data;
  }
}

class _FakeState extends AppState {
  _FakeState({bool fallback = false}) {
    wsConnected = true;
    _fake = _FakeApi(fallback: fallback);
  }
  late final _FakeApi _fake;

  @override
  ApiClient get api => _fake;

  @override
  Future<void> refreshStatus() async {}
}

Widget _wrap(Widget page, {bool fallback = false}) => ChangeNotifierProvider<AppState>(
      create: (_) => _FakeState(fallback: fallback),
      child: MaterialApp(home: page),
    );

void main() {
  testWidgets('历史页窄屏渲染，点开记录能看到报告全文', (tester) async {
    await tester.binding.setSurfaceSize(const Size(390, 844));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    await tester.pumpWidget(_wrap(const HistoryPage()));
    await tester.pumpAndSettle();

    expect(tester.takeException(), isNull);
    expect(find.text('稻瘟病'), findsOneWidget);
    expect(find.textContaining('定格分析'), findsWidgets);
    expect(find.textContaining('共 2 条记录'), findsOneWidget);

    await tester.tap(find.text('稻瘟病'));
    await tester.pumpAndSettle();

    expect(find.text('诊断详情'), findsOneWidget);
    expect(find.text('画面中检出 1 处病斑。'), findsOneWidget);
    expect(find.text('接下来三天先做标记。'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  testWidgets('安全中心窄屏渲染，标题与三层防护齐全', (tester) async {
    await tester.binding.setSurfaceSize(const Size(390, 844));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    await tester.pumpWidget(_wrap(const SecurityPage()));
    await tester.pumpAndSettle();

    expect(tester.takeException(), isNull);
    expect(find.text('安全中心'), findsOneWidget);
    expect(find.text('三层防护'), findsOneWidget);
    expect(find.text('模型安全'), findsOneWidget);
    expect(find.text('链路正常'), findsOneWidget);
  });

  testWidgets('服务端未更新时显示兼容提示，不显示空的运行态', (tester) async {
    await tester.binding.setSurfaceSize(const Size(390, 844));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    await tester.pumpWidget(_wrap(const SecurityPage(), fallback: true));
    await tester.pumpAndSettle();

    expect(tester.takeException(), isNull);
    expect(find.textContaining('服务端还没有 /live/security'), findsOneWidget);
    expect(find.text('运行态'), findsNothing);
    expect(find.textContaining('未知（服务端未更新）'), findsOneWidget);
  });
}
