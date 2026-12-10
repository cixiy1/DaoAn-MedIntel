import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:http/http.dart' as http;

import '../models/capture.dart';
import '../models/detection.dart';
import '../models/llm_status.dart';
import '../models/security.dart';

/// 服务端 REST 接口的薄封装。所有方法都带超时，避免弱网下界面一直转圈。
class ApiClient {
  ApiClient({required this.baseUrl, this.token = ''});

  final String baseUrl;
  final String token;

  Uri _uri(String path, [Map<String, String>? query]) {
    final q = <String, String>{...?query};
    if (token.isNotEmpty) q['token'] = token;
    return Uri.parse('$baseUrl$path').replace(queryParameters: q.isEmpty ? null : q);
  }

  Map<String, String> get _headers => {
        'Content-Type': 'application/json',
        if (token.isNotEmpty) 'X-Live-Token': token,
      };

  /// 服务状态：相机后端、模型名、帧率、推理耗时。
  Future<ServerStatus> status() async {
    final resp = await http
        .get(_uri('/live/status'), headers: _headers)
        .timeout(const Duration(seconds: 5));
    if (resp.statusCode != 200) {
      throw ApiException('状态接口返回 ${resp.statusCode}');
    }
    return ServerStatus.fromJson(jsonDecode(utf8.decode(resp.bodyBytes)) as Map<String, dynamic>);
  }

  /// 历史诊断记录。
  Future<List<DiagnosisRecord>> history({int limit = 30}) async {
    final resp = await http
        .get(_uri('/live/history', {'limit': '$limit'}), headers: _headers)
        .timeout(const Duration(seconds: 5));
    if (resp.statusCode == 401) {
      throw ApiException('服务端已启用访问口令，请先到「系统设置 → 设备连接」填写');
    }
    if (resp.statusCode != 200) {
      throw ApiException('历史接口返回 ${resp.statusCode}');
    }
    final list = jsonDecode(utf8.decode(resp.bodyBytes)) as List;
    return list
        .whereType<Map>()
        .map((e) => DiagnosisRecord.fromJson(e.cast<String, dynamic>()))
        .toList();
  }

  /// 安全中心概览：三层防护清单 + 审计日志 + 运行态。
  ///
  /// 服务端还没部署 `/live/security` 时（404）退回 `/api/security/overview`：
  /// 那份数据一直存在，只是没有运行态。页面会标注这是兼容来源，
  /// 免得把空帧率当成设备正常。
  Future<SecurityOverview> security() async {
    final resp = await http
        .get(_uri('/live/security'), headers: _headers)
        .timeout(const Duration(seconds: 6));
    if (resp.statusCode == 401) {
      throw ApiException('服务端已启用访问口令，请先到「系统设置 → 设备连接」填写');
    }
    if (resp.statusCode == 404) {
      final legacy = await http
          .get(_uri('/api/security/overview'), headers: _headers)
          .timeout(const Duration(seconds: 6));
      if (legacy.statusCode != 200) {
        throw ApiException('安全概览读取失败：${legacy.statusCode}');
      }
      return (SecurityOverview.fromJson(
              jsonDecode(utf8.decode(legacy.bodyBytes)) as Map<String, dynamic>))
          .asFallback;
    }
    if (resp.statusCode != 200) {
      throw ApiException('安全概览返回 ${resp.statusCode}');
    }
    return SecurityOverview.fromJson(
        jsonDecode(utf8.decode(resp.bodyBytes)) as Map<String, dynamic>);
  }

  /// 把当前结论存一条记录，返回记录号。
  Future<String> record(DetectionSummary summary, {String user = '农户A'}) async {
    final resp = await http
        .post(
          _uri('/live/record'),
          headers: _headers,
          body: jsonEncode({'user': user, 'summary': summary.toContextJson()}),
        )
        .timeout(const Duration(seconds: 6));
    if (resp.statusCode != 200) {
      throw ApiException('保存失败：${resp.statusCode}');
    }
    final data = jsonDecode(utf8.decode(resp.bodyBytes)) as Map<String, dynamic>;
    return data['id'] as String? ?? '';
  }

  /// 单帧快照（带检测框），用于结果卡片的缩略图。
  Future<Uint8List> snapshot({bool overlay = true}) async {
    final resp = await http
        .get(_uri('/live/snapshot', {'overlay': overlay ? '1' : '0'}), headers: _headers)
        .timeout(const Duration(seconds: 6));
    if (resp.statusCode != 200) {
      throw ApiException('快照返回 ${resp.statusCode}');
    }
    return resp.bodyBytes;
  }

  /// 定格当前帧并取回完整诊断，含带框图与分析报告。
  ///
  /// 超时给到 40 秒：云端模型生成四段说明通常 5–15 秒，弱网下还要加上传图时间。
  /// 这一趟同时会在服务端落一条诊断记录，返回的 id 就是存档号。
  Future<CaptureResult> capture({String user = '农户A'}) async {
    final resp = await http
        .post(
          _uri('/live/capture'),
          headers: _headers,
          body: jsonEncode({'user': user}),
        )
        .timeout(const Duration(seconds: 40));
    if (resp.statusCode != 200) {
      throw ApiException('拍摄分析失败：${resp.statusCode}');
    }
    return CaptureResult.fromJson(
        jsonDecode(utf8.decode(resp.bodyBytes)) as Map<String, dynamic>);
  }

  /// 读文本模型的当前配置（不含 Key 明文）。
  Future<LlmStatus> llmStatus() async {
    final resp = await http
        .get(_uri('/live/llm'), headers: _headers)
        .timeout(const Duration(seconds: 6));
    if (resp.statusCode != 200) {
      throw ApiException('模型配置读取失败：${resp.statusCode}');
    }
    return LlmStatus.fromJson(jsonDecode(utf8.decode(resp.bodyBytes)) as Map<String, dynamic>);
  }

  /// 提交配置并立即生效。`apiKey` 传空串表示沿用已保存的 Key。
  Future<LlmStatus> saveLlm({
    required String provider,
    required String baseUrl,
    required String model,
    String apiKey = '',
    double timeout = 30,
  }) async {
    final resp = await http
        .post(
          _uri('/live/llm'),
          headers: _headers,
          body: jsonEncode({
            'provider': provider,
            'baseUrl': baseUrl,
            'model': model,
            'apiKey': apiKey,
            'timeout': timeout,
          }),
        )
        .timeout(const Duration(seconds: 10));
    final data = jsonDecode(utf8.decode(resp.bodyBytes)) as Map<String, dynamic>;
    if (resp.statusCode != 200) {
      throw ApiException(data['detail'] as String? ?? '保存失败：${resp.statusCode}');
    }
    return LlmStatus.fromJson(data);
  }

  /// 用给定配置试发一次请求，不落盘。不传参数则用当前生效的配置。
  Future<LlmProbeResult> testLlm({
    String provider = '',
    String baseUrl = '',
    String model = '',
    String apiKey = '',
    double? timeout,
  }) async {
    final body = <String, dynamic>{
      'provider': provider,
      'baseUrl': baseUrl,
      'model': model,
      'apiKey': apiKey,
    };
    if (timeout != null) body['timeout'] = timeout;
    final resp = await http
        .post(_uri('/live/llm/test'), headers: _headers, body: jsonEncode(body))
        .timeout(const Duration(seconds: 40));
    final data = jsonDecode(utf8.decode(resp.bodyBytes)) as Map<String, dynamic>;
    if (resp.statusCode != 200) {
      throw ApiException(data['detail'] as String? ?? '测试失败：${resp.statusCode}');
    }
    return LlmProbeResult(
      ok: data['ok'] as bool? ?? false,
      message: data['message'] as String? ?? '',
    );
  }

  /// 清除设置页配置，回落到服务端环境变量。
  Future<LlmStatus> resetLlm() async {
    final resp = await http
        .delete(_uri('/live/llm'), headers: _headers)
        .timeout(const Duration(seconds: 8));
    if (resp.statusCode != 200) {
      throw ApiException('清除失败：${resp.statusCode}');
    }
    return LlmStatus.fromJson(jsonDecode(utf8.decode(resp.bodyBytes)) as Map<String, dynamic>);
  }
}

class LlmProbeResult {
  const LlmProbeResult({required this.ok, required this.message});
  final bool ok;
  final String message;
}

class ApiException implements Exception {
  ApiException(this.message);
  final String message;

  @override
  String toString() => message;
}
