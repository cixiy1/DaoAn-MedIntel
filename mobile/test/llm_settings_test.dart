import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';

import 'package:daoan_live/models/llm_status.dart';
import 'package:daoan_live/pages/settings_page.dart';
import 'package:daoan_live/state/app_state.dart';

void main() {
  test('解析模型状态：预设、脱敏 Key、来源', () {
    final s = LlmStatus.fromJson({
      'enabled': true,
      'saved': true,
      'source': 'settings',
      'provider': 'qwen',
      'baseUrl': 'https://dashscope.aliyuncs.com/compatible-mode/v1',
      'model': 'qwen-plus',
      'keyHint': '****abcd',
      'timeout': 30.0,
      'presets': {
        'qwen': {'label': '通义千问', 'base_url': 'https://a/v1', 'model': 'qwen-plus'},
      },
    });

    expect(s.enabled, isTrue);
    expect(s.sourceLabel, '设置页配置');
    expect(s.keyHint, '****abcd');
    expect(s.presets.single.id, 'qwen');
    expect(s.presetOf('qwen')?.model, 'qwen-plus');
    expect(s.presetOf('none'), isNull);
  });

  test('字段缺失时退回默认值', () {
    final s = LlmStatus.fromJson(const {});
    expect(s.enabled, isFalse);
    expect(s.saved, isFalse);
    expect(s.source, 'none');
    expect(s.presets, isEmpty);
    expect(s.timeout, 30);
  });

  testWidgets('设置页窄屏渲染不溢出', (tester) async {
    tester.view.physicalSize = const Size(400, 900);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.reset);

    final state = AppState();
    await tester.pumpWidget(
      ChangeNotifierProvider<AppState>.value(
        value: state,
        child: const MaterialApp(home: SettingsPage()),
      ),
    );
    await tester.pump();

    expect(find.text('文本模型'), findsOneWidget);
    expect(find.text('未配置'), findsWidgets);
    expect(tester.takeException(), isNull);
  });

  testWidgets('已接入时显示模型名与 Key 尾号', (tester) async {
    tester.view.physicalSize = const Size(420, 1000);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.reset);

    final state = AppState();
    state.llm = const LlmStatus(
      enabled: true,
      saved: true,
      source: 'settings',
      provider: 'qwen',
      baseUrl: 'https://dashscope.aliyuncs.com/compatible-mode/v1',
      model: 'qwen-plus',
      keyHint: '****abcd',
      timeout: 30,
      lastError: '',
      presets: [],
    );

    await tester.pumpWidget(
      ChangeNotifierProvider<AppState>.value(
        value: state,
        child: const MaterialApp(home: SettingsPage()),
      ),
    );
    await tester.pump();

    expect(find.text('已接入'), findsOneWidget);
    expect(find.text('qwen-plus'), findsWidgets);
    expect(find.text('****abcd'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });
}
