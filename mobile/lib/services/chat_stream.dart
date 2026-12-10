import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

import '../models/detection.dart';

/// 问答流里的一个事件。
///
/// `delta` 逐段追加、`replace` 整段替换（后端发现回答里带具体用量时会这么干）、
/// `done` 收尾、`error` 表示云端模型不可用。
class ChatEvent {
  const ChatEvent({required this.type, this.text = '', this.message = '', this.sources = const []});

  final String type;
  final String text;
  final String message;
  final List<String> sources;
}

/// 接 Pi 端 `/live/chat` 的 SSE。
///
/// 为什么走服务端代理而不是客户端直连大模型：API Key 只放在树莓派上，
/// 手机端拿不到，也不会随 APK 一起被反编译出来。
class ChatStream {
  ChatStream({required this.baseUrl, this.token = ''});

  final String baseUrl;
  final String token;

  /// 发一条消息，返回事件流。调用方负责按 type 更新界面。
  Stream<ChatEvent> send(String message, DetectionSummary? summary) async* {
    final client = http.Client();
    try {
      final req = http.Request('POST', Uri.parse('$baseUrl/live/chat'))
        ..headers['Content-Type'] = 'application/json'
        ..body = jsonEncode({
          'message': message,
          if (summary != null) 'summary': summary.toContextJson(),
        });
      if (token.isNotEmpty) req.headers['X-Live-Token'] = token;

      final resp = await client.send(req).timeout(const Duration(seconds: 10));
      if (resp.statusCode != 200) {
        yield ChatEvent(type: 'error', message: '服务端返回 ${resp.statusCode}');
        yield const ChatEvent(type: 'done');
        return;
      }

      var event = '';
      await for (final line in resp.stream.transform(utf8.decoder).transform(const LineSplitter())) {
        if (line.startsWith('event:')) {
          event = line.substring(6).trim();
          continue;
        }
        if (!line.startsWith('data:')) continue;
        final raw = line.substring(5).trim();
        if (raw.isEmpty) continue;
        Map<String, dynamic> data;
        try {
          data = jsonDecode(raw) as Map<String, dynamic>;
        } catch (_) {
          continue;
        }
        switch (event) {
          case 'delta':
            yield ChatEvent(type: 'delta', text: data['t'] as String? ?? '');
          case 'replace':
            yield ChatEvent(type: 'replace', text: data['text'] as String? ?? '');
          case 'error':
            yield ChatEvent(type: 'error', message: data['message'] as String? ?? '模型不可用');
          case 'done':
            final src = (data['sources'] as List?) ?? const [];
            yield ChatEvent(
              type: 'done',
              sources: src
                  .whereType<Map>()
                  .map((e) => '${e['ref'] ?? ''} ${e['title'] ?? ''}'.trim())
                  .toList(),
            );
        }
      }
    } catch (e) {
      yield ChatEvent(type: 'error', message: '连接中断：$e');
      yield const ChatEvent(type: 'done');
    } finally {
      client.close();
    }
  }
}
