import 'dart:async';

import 'package:daoan_live/models/capture.dart';
import 'package:daoan_live/pages/analysis_page.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

/// 快门改成了「先跳页、页里等结果」，这里守住三条：
/// 等待态先出来、结果回来能换正文、失败能重试。
CaptureResult _result() => CaptureResult.fromJson({
      'id': 'D20261202-ab2b',
      'label': '稻瘟病',
      'ts': 1796133922.9,
      'seq': 253,
      'summary': {
        'label': '稻瘟病',
        'kind': '真菌性',
        'conf': 0.77,
        'coverage': 0.0286,
        'severity': '轻',
        'count': 1,
        'advice': '控制氮肥',
      },
      'objects': [
        {
          'cls': 0,
          'name': '稻瘟病',
          'kind': '真菌性',
          'conf': 0.77,
          'bbox': [0.3, 0.3, 0.5, 0.5],
          'area': 0.0286,
          'polygon': <List<double>>[],
        }
      ],
      'model': 'rice_seg.onnx',
      'infer_ms': 42.0,
      'frame': {'w': 1280, 'h': 720},
      'report': '第一段。\n第二段。',
      'provider': 'cloud',
      'degraded': false,
      // 测试环境没有真正的 JPEG 解码器，给空串让它走「没有取到定格图」分支
      'image': '',
      'image_raw': '',
    });

void main() {
  // 等待态有循环动画，不能用 pumpAndSettle，只能按帧推进
  testWidgets('任务未完成时先显示推理动画，完成后换正文', (tester) async {
    final completer = Completer<CaptureResult>();
    await tester.pumpWidget(
      MaterialApp(home: AnalysisPage(task: () => completer.future)),
    );
    await tester.pump();

    expect(find.text('正在分析这一帧'), findsOneWidget);
    expect(find.text('生成诊断说明'), findsOneWidget);
    expect(find.text('稻瘟病'), findsNothing);

    completer.complete(_result());
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 60));

    expect(find.text('正在分析这一帧'), findsNothing);
    expect(find.text('稻瘟病'), findsWidgets);
    // AppBar 上的存档号来自服务端返回的 id，等于确认走的是真结果而不是空壳页面
    expect(find.textContaining('已存档 D20261202-ab2b'), findsOneWidget);
  });

  testWidgets('已有结果直接排版，不再走动画', (tester) async {
    await tester.pumpWidget(MaterialApp(home: AnalysisPage(result: _result())));
    await tester.pump();

    expect(find.text('正在分析这一帧'), findsNothing);
    expect(find.text('稻瘟病'), findsWidgets);
  });

  testWidgets('失败给出原因与重试，重试后能出结果', (tester) async {
    var calls = 0;
    await tester.pumpWidget(
      MaterialApp(
        home: AnalysisPage(
          task: () async {
            calls += 1;
            if (calls == 1) throw Exception('拍摄分析失败：500');
            return _result();
          },
        ),
      ),
    );
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 60));

    expect(find.text('这一趟没拍成'), findsOneWidget);
    expect(find.textContaining('500'), findsOneWidget);

    await tester.tap(find.text('重新拍一次'));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 60));

    expect(calls, 2);
    expect(find.text('这一趟没拍成'), findsNothing);
    expect(find.text('稻瘟病'), findsWidgets);
  });
}
