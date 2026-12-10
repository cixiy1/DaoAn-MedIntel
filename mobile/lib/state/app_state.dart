import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../models/detection.dart';
import '../models/llm_status.dart';
import '../services/api_client.dart';
import '../services/live_socket.dart';
import '../services/mjpeg_stream.dart';

/// 全局状态：服务器地址、连接状态、当前检测结果。
///
/// 只放「多个页面都要看」的东西。页面内部的一次性状态（输入框内容、滚动位置）
/// 留在各自 State 里，不给这里加噪音。
class AppState extends ChangeNotifier {
  static const _kBaseUrl = 'server_base_url';
  static const _kToken = 'server_token';

  /// 默认服务器地址。
  ///
  /// 优先级：编译期 `--dart-define=API_BASE_URL=...` > 页面 URL 的 host > 本机回环。
  ///
  /// 加编译期这一层是因为页面可以托管在和后端不同的机器上：网页放在笔记本上、
  /// 后端跑在树莓派上时，`Uri.base.host` 指向笔记本，连不到树莓派。
  /// web 上页面与后端同机托管时不用管它，复用页面 URL 的 host 即可；
  /// 原生端和桌面端没有这层信息，仍落到本机回环。
  static const _kEnvBaseUrl = String.fromEnvironment('API_BASE_URL');

  static String defaultBaseUrl() {
    if (_kEnvBaseUrl.isNotEmpty) {
      return _kEnvBaseUrl;
    }
    if (kIsWeb && Uri.base.host.isNotEmpty) {
      return 'http://${Uri.base.host}:8000';
    }
    return 'http://127.0.0.1:8000';
  }

  String baseUrl = defaultBaseUrl();
  String token = '';

  bool wsConnected = false;
  Detection detection = Detection.empty();
  ServerStatus? status;
  LlmStatus llm = LlmStatus.empty();
  String lastError = '';

  MjpegStream? _mjpeg;
  LiveSocket? _socket;
  StreamSubscription? _frameSub;
  StreamSubscription? _detSub;
  StreamSubscription? _connSub;
  Uint8List? _lastFrame;

  /// 最近一帧画面，Home 与 Scan 都用它做缩略图。
  Uint8List? get lastFrame => _lastFrame;

  /// 画面流，Scan 页直接拿去渲染。
  Stream<Uint8List>? get frames => _mjpeg?.frames;

  ApiClient get api => ApiClient(baseUrl: baseUrl, token: token);
  bool get ready => wsConnected;

  /// 读本地配置并连一次。启动时调用。
  Future<void> init() async {
    final prefs = await SharedPreferences.getInstance();
    baseUrl = prefs.getString(_kBaseUrl) ?? baseUrl;
    token = prefs.getString(_kToken) ?? '';
    notifyListeners();
    await connect();
  }

  /// 改服务器地址并重连。地址末尾的斜杠会被去掉，避免拼出 `//live/ws`。
  Future<void> saveConfig(String url, String tok) async {
    baseUrl = url.trim().replaceAll(RegExp(r'/+$'), '');
    token = tok.trim();
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_kBaseUrl, baseUrl);
    await prefs.setString(_kToken, token);
    notifyListeners();
    await reconnect();
  }

  /// 断开重连：先收掉旧连接，再建新的。
  Future<void> reconnect() async {
    await _teardown();
    await connect();
  }

  /// 建立画面与结果两条连接，并拉一次状态。
  Future<void> connect() async {
    _mjpeg = MjpegStream(baseUrl: baseUrl, token: token);
    _frameSub = _mjpeg!.frames.listen((frame) {
      _lastFrame = frame;
      notifyListeners();
    });
    await _mjpeg!.start();

    _socket = LiveSocket(baseUrl: baseUrl, token: token);
    _connSub = _socket!.connection.listen((ok) {
      wsConnected = ok;
      notifyListeners();
    });
    _detSub = _socket!.detections.listen((d) {
      detection = d;
      notifyListeners();
    });
    _socket!.connect();

    unawaited(refreshStatus());
    unawaited(loadLlm());
  }

  /// 拉文本模型配置。失败不打断任何流程，只是设置页显示「读取失败」。
  Future<void> loadLlm() async {
    try {
      llm = await api.llmStatus();
    } catch (_) {
      llm = LlmStatus.empty();
    }
    notifyListeners();
  }

  /// 保存并即时生效。Key 传空串表示沿用已保存的那把。
  Future<LlmStatus> saveLlm({
    required String provider,
    required String baseUrl,
    required String model,
    String apiKey = '',
    double timeout = 30,
  }) async {
    llm = await api.saveLlm(
      provider: provider,
      baseUrl: baseUrl,
      model: model,
      apiKey: apiKey,
      timeout: timeout,
    );
    notifyListeners();
    return llm;
  }

  Future<LlmProbeResult> testLlm({
    String provider = '',
    String baseUrl = '',
    String model = '',
    String apiKey = '',
    double? timeout,
  }) =>
      api.testLlm(
        provider: provider,
        baseUrl: baseUrl,
        model: model,
        apiKey: apiKey,
        timeout: timeout,
      );

  Future<void> resetLlm() async {
    llm = await api.resetLlm();
    notifyListeners();
  }

  /// 拉服务端状态；失败不弹窗，只记在 lastError 里给设置页看。
  Future<void> refreshStatus() async {
    try {
      status = await api.status();
      lastError = '';
    } catch (e) {
      status = null;
      lastError = '$e';
    }
    notifyListeners();
  }

  Future<void> _teardown() async {
    await _frameSub?.cancel();
    await _detSub?.cancel();
    await _connSub?.cancel();
    await _mjpeg?.stop();
    await _socket?.close();
    _mjpeg = null;
    _socket = null;
    _lastFrame = null;
    wsConnected = false;
  }

  @override
  void dispose() {
    _teardown();
    super.dispose();
  }
}
