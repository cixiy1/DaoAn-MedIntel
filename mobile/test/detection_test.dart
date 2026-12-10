import 'package:daoan_live/models/detection.dart';
import 'package:flutter_test/flutter_test.dart';

/// 只测纯逻辑：解析这类不依赖网络和界面的部分。
/// 界面靠真机/模拟器看，不为它写脆弱的 widget 断言。
void main() {
  test('解析一帧检测结果', () {
    final json = {
      'type': 'detection',
      'seq': 12,
      'ts': 1764600000.0,
      'model': 'yolov8n-seg',
      'infer_ms': 210.4,
      'frame': {'w': 1280, 'h': 720},
      'objects': [
        {
          'cls': 1,
          'name': '稻瘟病',
          'kind': '真菌性',
          'conf': 0.87,
          'bbox': [0.1, 0.2, 0.4, 0.5],
          'area': 0.08,
          'polygon': [
            [0.1, 0.2],
            [0.4, 0.2],
            [0.4, 0.5],
          ],
        }
      ],
      'summary': {
        'label': '稻瘟病',
        'kind': '真菌性',
        'conf': 0.87,
        'coverage': 0.08,
        'severity': '中',
        'count': 1,
        'advice': '控制氮肥',
      },
      'ok': true,
    };

    final d = Detection.fromJson(json);
    expect(d.seq, 12);
    expect(d.frameW, 1280);
    expect(d.objects.single.name, '稻瘟病');
    expect(d.objects.single.polygon.length, 3);
    expect(d.summary.severity, '中');
    expect(d.ok, isTrue);
  });

  test('字段缺失时退回默认值，不抛异常', () {
    final d = Detection.fromJson({'type': 'detection'});
    expect(d.seq, 0);
    expect(d.objects, isEmpty);
    expect(d.summary.label, '未知');
    expect(d.ok, isFalse);
  });
}
