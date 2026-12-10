import 'dart:async';
import 'dart:convert';

import 'package:web_socket_channel/web_socket_channel.dart';

import '../models/detection.dart';

/// 检测结果的 WebSocket 通道。
///
/// 服务端只在结果变化时推，另有 5 秒一次心跳。断线后按退避重连：1、2、4、8 秒，
/// 上限 8 秒——田间网络恢复通常是渐进的，固定间隔重连容易一直撞在没网的空档上。
class LiveSocket {
  LiveSocket({required this.baseUrl, this.token = ''});

  final String baseUrl;
  final String token;

  final _detections = StreamController<Detection>.broadcast();
  final _connection = StreamController<bool>.broadcast();
  WebSocketChannel? _channel;
  StreamSubscription? _sub;
  Timer? _retry;
  int _attempt = 0;
  bool _closed = false;

  Stream<Detection> get detections => _detections.stream;
  Stream<bool> get connection => _connection.stream;

  Uri get _uri {
    final ws = baseUrl.replaceFirst(RegExp(r'^http'), 'ws');
    final q = <String, String>{if (token.isNotEmpty) 'token': token};
    return Uri.parse('$ws/live/ws').replace(queryParameters: q.isEmpty ? null : q);
  }

  /// 建立连接。重复调用会先断开旧的。
  void connect() {
    if (_closed) return;
    _sub?.cancel();
    try {
      _channel = WebSocketChannel.connect(_uri);
      _sub = _channel!.stream.listen(
        (raw) {
          _attempt = 0;
          _connection.add(true);
          if (raw is! String) return;
          final data = jsonDecode(raw);
          if (data is! Map) return;
          if (data['type'] == 'detection') {
            _detections.add(Detection.fromJson(data.cast<String, dynamic>()));
          }
        },
        onError: (_) => _scheduleRetry(),
        onDone: _scheduleRetry,
        cancelOnError: true,
      );
    } catch (_) {
      _scheduleRetry();
    }
  }

  /// 退避重连，最长 8 秒一次。
  void _scheduleRetry() {
    _connection.add(false);
    _sub?.cancel();
    _sub = null;
    _channel = null;
    if (_closed) return;
    final delay = Duration(seconds: [1, 2, 4, 8][_attempt.clamp(0, 3)]);
    _attempt++;
    _retry?.cancel();
    _retry = Timer(delay, () {
      if (!_closed) connect();
    });
  }

  /// 主动关闭。
  Future<void> close() async {
    _closed = true;
    _retry?.cancel();
    await _sub?.cancel();
    await _channel?.sink.close();
    await _detections.close();
    await _connection.close();
  }
}
