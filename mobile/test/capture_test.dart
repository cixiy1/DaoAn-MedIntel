import 'dart:convert';

import 'package:daoan_live/models/capture.dart';
import 'package:flutter_test/flutter_test.dart';

/// 拍摄结果里的图是 base64 字符串，解错或不合法都不该让整页崩掉，
/// 所以这里重点测「解不出来时给空数组」和「报告按段落切」。
void main() {
  test('解析拍摄结果：图片解码、结论、报告分段', () {
    final jpeg = base64Encode([0xFF, 0xD8, 0xFF, 0xD9]);
    final json = {
      'id': 'D20261201-ab2b',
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
      'report': '第一段。\n第二段。\n\n第三段。',
      'provider': 'cloud',
      'degraded': false,
      'image': jpeg,
      'image_raw': jpeg,
    };

    final r = CaptureResult.fromJson(json);
    expect(r.id, 'D20261201-ab2b');
    expect(r.seq, 253);
    expect(r.objects.single.name, '稻瘟病');
    expect(r.summary.severity, '轻');
    expect(r.frameW, 1280);
    expect(r.image.length, 4);
    expect(r.provider, 'cloud');
    expect(r.degraded, isFalse);
    // 空行不产生空段落
    expect(r.paragraphs, ['第一段。', '第二段。', '第三段。']);
  });

  test('图片字段缺失或不是合法 base64 时给空数组', () {
    final missing = CaptureResult.fromJson({'id': 'x', 'report': ''});
    expect(missing.image, isEmpty);
    expect(missing.imageRaw, isEmpty);
    expect(missing.paragraphs, isEmpty);

    final broken = CaptureResult.fromJson({'image': '这不是base64'});
    expect(broken.image, isEmpty);
  });
}
