import 'dart:async';
import 'dart:typed_data';

import 'package:http/http.dart' as http;

/// MJPEG 取流。
///
/// 服务端返回 `multipart/x-mixed-replace`，每帧是一段带头的 JPEG。这里不去严格解析
/// multipart 头，而是直接扫 JPEG 的起止标记（FFD8FF … FFD9）——头字段各实现不一，
/// 标记是稳定的，省得因为少一个字段就整条流读不出来。
///
/// 断线自动重连：田间 Wi-Fi 抖一下就断很常见，界面不该因此停住。
class MjpegStream {
  MjpegStream({required this.baseUrl, this.token = '', this.reconnect = true});

  final String baseUrl;
  final String token;
  final bool reconnect;

  final _frames = StreamController<Uint8List>.broadcast();
  http.Client? _client;
  StreamSubscription<List<int>>? _sub;
  Timer? _retry;
  bool _closed = false;
  bool _connecting = false;

  Stream<Uint8List> get frames => _frames.stream;

  Uri get _uri {
    final q = <String, String>{if (token.isNotEmpty) 'token': token};
    return Uri.parse('$baseUrl/live/stream').replace(queryParameters: q.isEmpty ? null : q);
  }

  /// 开始取流。重复调用无副作用。
  Future<void> start() async {
    if (_closed || _connecting) return;
    _connecting = true;
    try {
      _client = http.Client();
      final resp = await _client!.send(http.Request('GET', _uri));
      if (resp.statusCode != 200) {
        throw Exception('取流失败：HTTP ${resp.statusCode}');
      }
      final pending = <int>[];
      _sub = resp.stream.listen(
        (chunk) {
          pending.addAll(chunk);
          _drain(pending);
        },
        onError: (_) => _scheduleRetry(),
        onDone: _scheduleRetry,
        cancelOnError: true,
      );
    } catch (_) {
      _scheduleRetry();
    } finally {
      _connecting = false;
    }
  }

  /// 从缓冲区里切出完整的 JPEG。切走的部分立刻丢弃，缓冲不会越积越大。
  void _drain(List<int> pending) {
    while (true) {
      final start = _indexOf(pending, const [0xFF, 0xD8, 0xFF], 0);
      if (start < 0) {
        // 还没见到图像起点，前面的字节全是分隔符与头字段
        if (pending.length > 64) pending.clear();
        return;
      }
      final end = _indexOf(pending, const [0xFF, 0xD9], start + 3);
      if (end < 0) {
        if (start > 0) pending.removeRange(0, start);
        return;
      }
      final frame = Uint8List.fromList(pending.sublist(start, end + 2));
      pending.removeRange(0, end + 2);
      if (!_frames.isClosed) _frames.add(frame);
    }
  }

  /// 在 List&lt;int&gt; 里找子序列，返回起始下标，找不到返回 -1。
  int _indexOf(List<int> data, List<int> pattern, int from) {
    final last = data.length - pattern.length;
    for (var i = from; i <= last; i++) {
      var hit = true;
      for (var j = 0; j < pattern.length; j++) {
        if (data[i + j] != pattern[j]) {
          hit = false;
          break;
        }
      }
      if (hit) return i;
    }
    return -1;
  }

  /// 2 秒后重连；已关闭就不重连。
  void _scheduleRetry() {
    _sub?.cancel();
    _sub = null;
    _client?.close();
    _client = null;
    if (_closed || !reconnect) return;
    _retry?.cancel();
    _retry = Timer(const Duration(seconds: 2), () {
      if (!_closed) start();
    });
  }

  /// 主动断开，不再重连。
  Future<void> stop() async {
    _closed = true;
    _retry?.cancel();
    await _sub?.cancel();
    _sub = null;
    _client?.close();
    _client = null;
    await _frames.close();
  }
}
