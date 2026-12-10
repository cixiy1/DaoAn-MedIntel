import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:provider/provider.dart';

import '../models/llm_status.dart';
import '../state/app_state.dart';
import '../theme.dart';
import 'security_page.dart';

/// 设置与运行状态。
///
/// 服务器地址是必填项：树莓派在局域网里的 IP 因现场而异，写死一个默认值
/// 只会在换网段时让人以为程序坏了。
///
/// 文本模型也在这里配：提交后服务端热替换，问答与拍摄分析立刻用新模型，
/// 不用 SSH 上去改环境变量再重启。
class SettingsPage extends StatefulWidget {
  const SettingsPage({super.key});

  @override
  State<SettingsPage> createState() => _SettingsPageState();
}

class _SettingsPageState extends State<SettingsPage> {
  late final TextEditingController _url;
  late final TextEditingController _token;
  late final TextEditingController _llmBase;
  late final TextEditingController _llmModel;
  late final TextEditingController _llmKey;
  late final TextEditingController _llmTimeout;

  bool _saving = false;
  bool _llmBusy = false;
  bool _showKey = false;
  bool _llmDirty = false;
  String _provider = 'qwen';
  String? _probeMessage;
  bool _probeOk = false;
  LlmStatus? _synced;

  @override
  void initState() {
    super.initState();
    final state = context.read<AppState>();
    _url = TextEditingController(text: state.baseUrl);
    _token = TextEditingController(text: state.token);
    final llm = state.llm;
    _provider = llm.provider.isEmpty ? 'qwen' : llm.provider;
    _llmBase = TextEditingController(text: llm.baseUrl);
    _llmModel = TextEditingController(text: llm.model);
    _llmKey = TextEditingController();
    _llmTimeout = TextEditingController(text: llm.timeout <= 0 ? '30' : llm.timeout.toStringAsFixed(0));
    if (llm.baseUrl.isEmpty && llm.model.isEmpty) {
      _fillPreset(_provider, notify: false);
    }
  }

  @override
  void dispose() {
    _url.dispose();
    _token.dispose();
    _llmBase.dispose();
    _llmModel.dispose();
    _llmKey.dispose();
    _llmTimeout.dispose();
    super.dispose();
  }

  /// 拉到新状态时回填空格。用户已经动手改过就不覆盖。
  void _syncLlmFields(LlmStatus llm) {
    if (_llmDirty) return;
    if (_synced?.model == llm.model && _synced?.baseUrl == llm.baseUrl) return;
    if (llm.model.isNotEmpty) _llmModel.text = llm.model;
    if (llm.baseUrl.isNotEmpty) _llmBase.text = llm.baseUrl;
    if (llm.timeout > 0) _llmTimeout.text = llm.timeout.toStringAsFixed(0);
    _synced = llm;
  }

  void _fillPreset(String id, {bool notify = true}) {
    final presets = context.read<AppState>().llm.presets;
    LlmPreset? hit;
    for (final p in presets) {
      if (p.id == id) hit = p;
    }
    hit ??= _fallbackPresets.firstWhere((p) => p.id == id, orElse: () => _fallbackPresets.last);
    if (notify) {
      setState(() {
        _provider = id;
        _llmDirty = true;
      });
    }
    if (hit.baseUrl.isNotEmpty) _llmBase.text = hit.baseUrl;
    if (hit.model.isNotEmpty) _llmModel.text = hit.model;
  }

  @override
  Widget build(BuildContext context) {
    final state = context.watch<AppState>();
    final status = state.status;
    final llm = state.llm;
    _syncLlmFields(llm);

    return Scaffold(
      backgroundColor: const Color(0xFFF6FAF7),
      appBar: AppBar(
        title: const Text('系统设置', style: TextStyle(fontWeight: FontWeight.w700)),
        backgroundColor: Colors.white,
        surfaceTintColor: Colors.white,
      ),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          _Section(
            title: '设备连接',
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                TextField(
                  controller: _url,
                  keyboardType: TextInputType.url,
                  decoration: const InputDecoration(
                    labelText: '树莓派地址',
                    hintText: 'http://192.168.1.23:8000',
                    helperText: '端口默认 8000，同一局域网内可直接用 IP',
                    border: OutlineInputBorder(),
                  ),
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: _token,
                  decoration: const InputDecoration(
                    labelText: '访问口令（可选）',
                    hintText: '服务端设了 LIVE_TOKEN 才需要填',
                    border: OutlineInputBorder(),
                  ),
                ),
                const SizedBox(height: 14),
                Row(
                  children: [
                    FilledButton.icon(
                      onPressed: _saving ? null : _save,
                      icon: _saving
                          ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                          : const Icon(Icons.link_rounded, size: 18),
                      label: const Text('保存并重连'),
                    ),
                    const SizedBox(width: 12),
                    TextButton.icon(
                      onPressed: () => state.refreshStatus(),
                      icon: const Icon(Icons.refresh_rounded, size: 18),
                      label: const Text('刷新状态'),
                    ),
                  ],
                ),
              ],
            ),
          ),
          _Section(
            title: '文本模型',
            subtitle: '问答解读与拍摄分析的生成模型。填完保存立即生效，不用重启服务。',
            trailing: _LlmBadge(enabled: llm.enabled),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                _Row(label: '当前来源', value: llm.sourceLabel,
                    ok: llm.enabled ? true : (llm.source == 'none' ? null : false)),
                _Row(label: '已保存模型', value: llm.model.isEmpty ? '—' : llm.model),
                _Row(label: 'Key', value: llm.keyHint.isEmpty ? '未填写' : llm.keyHint),
                if (llm.lastError.isNotEmpty)
                  Padding(
                    padding: const EdgeInsets.only(top: 8),
                    child: Text('最近一次调用失败：${llm.lastError}',
                        style: const TextStyle(fontSize: 12, height: 1.5, color: AppColors.danger)),
                  ),
                const Divider(height: 26),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    for (final p in (llm.presets.isEmpty ? _fallbackPresets : llm.presets))
                      ChoiceChip(
                        label: Text(p.label, style: const TextStyle(fontSize: 12.5)),
                        selected: _provider == p.id,
                        onSelected: (_) => _fillPreset(p.id),
                        showCheckmark: false,
                        selectedColor: AppColors.green.withValues(alpha: 0.14),
                        side: BorderSide(
                          color: _provider == p.id ? AppColors.green : const Color(0xFFE1EAE4),
                        ),
                        labelStyle: TextStyle(
                          color: _provider == p.id ? AppColors.green : AppColors.inkSoft,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                  ],
                ),
                const SizedBox(height: 14),
                TextField(
                  controller: _llmBase,
                  keyboardType: TextInputType.url,
                  onChanged: (_) => _markDirty(),
                  decoration: const InputDecoration(
                    labelText: '接口地址',
                    hintText: 'https://dashscope.aliyuncs.com/compatible-mode/v1',
                    helperText: 'OpenAI 兼容接口，填到 /v1 为止',
                    border: OutlineInputBorder(),
                  ),
                ),
                const SizedBox(height: 12),
                Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Expanded(
                      flex: 3,
                      child: TextField(
                        controller: _llmModel,
                        onChanged: (_) => _markDirty(),
                        decoration: const InputDecoration(
                          labelText: '模型名',
                          hintText: 'qwen-plus',
                          border: OutlineInputBorder(),
                        ),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      flex: 2,
                      child: TextField(
                        controller: _llmTimeout,
                        keyboardType: TextInputType.number,
                        inputFormatters: [FilteringTextInputFormatter.digitsOnly],
                        onChanged: (_) => _markDirty(),
                        decoration: const InputDecoration(
                          labelText: '超时（秒）',
                          hintText: '30',
                          border: OutlineInputBorder(),
                        ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: _llmKey,
                  obscureText: !_showKey,
                  onChanged: (_) => _markDirty(),
                  decoration: InputDecoration(
                    labelText: 'API Key',
                    hintText: llm.keyHint.isEmpty ? 'sk-...' : '已保存 ${llm.keyHint}，留空则沿用',
                    helperText: '只存在树莓派本地，手机不保存',
                    border: const OutlineInputBorder(),
                    suffixIcon: IconButton(
                      onPressed: () => setState(() => _showKey = !_showKey),
                      icon: Icon(_showKey ? Icons.visibility_off_rounded : Icons.visibility_rounded,
                          size: 20),
                    ),
                  ),
                ),
                if (_probeMessage != null)
                  Padding(
                    padding: const EdgeInsets.only(top: 12),
                    child: Container(
                      width: double.infinity,
                      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
                      decoration: BoxDecoration(
                        color: (_probeOk ? AppColors.green : AppColors.danger).withValues(alpha: 0.08),
                        borderRadius: BorderRadius.circular(12),
                      ),
                      child: Row(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Icon(_probeOk ? Icons.check_circle_rounded : Icons.error_outline_rounded,
                              size: 17, color: _probeOk ? AppColors.green : AppColors.danger),
                          const SizedBox(width: 8),
                          Expanded(
                            child: Text(_probeMessage!,
                                style: TextStyle(
                                    fontSize: 12.5,
                                    height: 1.5,
                                    color: _probeOk ? AppColors.green : AppColors.danger)),
                          ),
                        ],
                      ),
                    ),
                  ),
                const SizedBox(height: 14),
                Wrap(
                  spacing: 10,
                  runSpacing: 10,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    FilledButton.icon(
                      onPressed: _llmBusy ? null : _saveLlm,
                      icon: _llmBusy
                          ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                          : const Icon(Icons.save_rounded, size: 18),
                      label: const Text('保存并生效'),
                    ),
                    OutlinedButton.icon(
                      onPressed: _llmBusy ? null : _testLlm,
                      icon: const Icon(Icons.bolt_rounded, size: 18),
                      label: const Text('测试连接'),
                    ),
                    TextButton(
                      onPressed: _llmBusy || !llm.saved ? null : _resetLlm,
                      child: const Text('清除'),
                    ),
                  ],
                ),
              ],
            ),
          ),
          _Section(
            title: '运行状态',
            child: Column(
              children: [
                _Row(label: '结果通道', value: state.wsConnected ? '已连接' : '未连接',
                    ok: state.wsConnected),
                _Row(label: '相机后端', value: status?.streamBackend ?? '—'),
                _Row(label: '推理模型', value: status?.segmenter ?? '—'),
                _Row(label: '画面帧率', value: status == null ? '—' : '${status.streamFps.toStringAsFixed(1)} fps'),
                _Row(label: '推理耗时', value: status == null ? '—' : '${status.inferMs.toStringAsFixed(0)} ms'),
                _Row(label: '采集错误', value: status == null ? '—' : '${status.errors} 次',
                    warn: (status?.errors ?? 0) > 0),
                if ((status?.openError ?? '').isNotEmpty)
                  Padding(
                    padding: const EdgeInsets.only(top: 10),
                    child: Text('启动失败：${status!.openError}',
                        style: const TextStyle(fontSize: 12, color: AppColors.danger)),
                  ),
                if (state.lastError.isNotEmpty)
                  Padding(
                    padding: const EdgeInsets.only(top: 10),
                    child: Text('最近一次请求失败：${state.lastError}',
                        style: const TextStyle(fontSize: 12, color: AppColors.danger)),
                  ),
              ],
            ),
          ),
          _Section(
            title: '安全中心',
            subtitle: '三层防护清单、审计日志与链路运行态放在独立页面，这里只管配置。',
            child: OutlinedButton.icon(
              onPressed: () => Navigator.of(context).push(
                MaterialPageRoute(builder: (_) => const SecurityPage()),
              ),
              icon: const Icon(Icons.shield_outlined, size: 18),
              label: const Text('打开安全中心'),
            ),
          ),
          const _Section(
            title: '关于',
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                _Row(label: '客户端版本', value: '1.0.1'),
                _Row(label: '推理位置', value: '树莓派（本机只做显示）'),
                _Row(label: '模型骨架', value: 'YOLOv8n-seg'),
              ],
            ),
          ),
        ],
      ),
    );
  }

  void _markDirty() {
    if (_llmDirty) return;
    _llmDirty = true;
  }

  Future<void> _save() async {
    setState(() => _saving = true);
    await context.read<AppState>().saveConfig(_url.text, _token.text);
    if (!mounted) return;
    setState(() => _saving = false);
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(content: Text('已保存，正在重连'), behavior: SnackBarBehavior.floating),
    );
  }

  double get _timeoutValue {
    final v = double.tryParse(_llmTimeout.text.trim());
    if (v == null || v < 3) return 30;
    return v.clamp(3, 120).toDouble();
  }

  Future<void> _saveLlm() async {
    final state = context.read<AppState>();
    setState(() {
      _llmBusy = true;
      _probeMessage = null;
    });
    try {
      final saved = await state.saveLlm(
        provider: _provider,
        baseUrl: _llmBase.text,
        model: _llmModel.text,
        apiKey: _llmKey.text.trim(),
        timeout: _timeoutValue,
      );
      if (!mounted) return;
      _llmKey.clear();
      _llmDirty = false;
      _synced = saved;
      setState(() {
        _probeOk = true;
        _probeMessage = '已生效：${saved.model}。问答与拍摄分析现在会走这个模型。';
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _probeOk = false;
        _probeMessage = '$e';
      });
    } finally {
      if (mounted) setState(() => _llmBusy = false);
    }
  }

  Future<void> _testLlm() async {
    final state = context.read<AppState>();
    setState(() {
      _llmBusy = true;
      _probeMessage = null;
    });
    try {
      final r = await state.testLlm(
        provider: _provider,
        baseUrl: _llmBase.text,
        model: _llmModel.text,
        apiKey: _llmKey.text.trim(),
        timeout: _timeoutValue,
      );
      if (!mounted) return;
      setState(() {
        _probeOk = r.ok;
        _probeMessage = r.message;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _probeOk = false;
        _probeMessage = '$e';
      });
    } finally {
      if (mounted) setState(() => _llmBusy = false);
    }
  }

  Future<void> _resetLlm() async {
    setState(() {
      _llmBusy = true;
      _probeMessage = null;
    });
    try {
      await context.read<AppState>().resetLlm();
      if (!mounted) return;
      _llmKey.clear();
      _llmDirty = false;
      _synced = null;
      setState(() {
        _probeOk = true;
        _probeMessage = '已清除设置页配置，回落到服务端环境变量。';
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _probeOk = false;
        _probeMessage = '$e';
      });
    } finally {
      if (mounted) setState(() => _llmBusy = false);
    }
  }
}

const _fallbackPresets = <LlmPreset>[
  LlmPreset(
    id: 'qwen',
    label: '通义千问',
    baseUrl: 'https://dashscope.aliyuncs.com/compatible-mode/v1',
    model: 'qwen-plus',
  ),
  LlmPreset(id: 'deepseek', label: 'DeepSeek', baseUrl: 'https://api.deepseek.com/v1', model: 'deepseek-flash'),
  LlmPreset(id: 'moonshot', label: 'Kimi', baseUrl: 'https://api.moonshot.cn/v1', model: 'moonshot-v1-8k'),
  LlmPreset(id: 'custom', label: '自定义', baseUrl: '', model: ''),
];

class _LlmBadge extends StatelessWidget {
  const _LlmBadge({required this.enabled});
  final bool enabled;

  @override
  Widget build(BuildContext context) {
    final color = enabled ? AppColors.green : AppColors.inkSoft;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.10),
        borderRadius: BorderRadius.circular(999),
      ),
      child: Text(
        enabled ? '已接入' : '未配置',
        style: TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: color),
      ),
    );
  }
}

class _Section extends StatelessWidget {
  const _Section({required this.title, required this.child, this.subtitle, this.trailing});
  final String title;
  final String? subtitle;
  final Widget? trailing;
  final Widget child;

  @override
  Widget build(BuildContext context) {
    return Container(
      margin: const EdgeInsets.only(bottom: 14),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: const Color(0xFFE7EFE9)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Text(title, style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w800)),
              const Spacer(),
              ?trailing,
            ],
          ),
          if (subtitle != null) ...[
            const SizedBox(height: 6),
            Text(subtitle!,
                style: const TextStyle(fontSize: 12, height: 1.5, color: AppColors.inkSoft)),
          ],
          const SizedBox(height: 12),
          child,
        ],
      ),
    );
  }
}

class _Row extends StatelessWidget {
  const _Row({required this.label, required this.value, this.ok, this.warn = false});
  final String label;
  final String value;
  final bool? ok;
  final bool warn;

  @override
  Widget build(BuildContext context) {
    final color = warn
        ? AppColors.danger
        : (ok == null ? AppColors.ink : (ok! ? AppColors.green : AppColors.yellow));
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 6),
      child: Row(
        children: [
          Expanded(child: Text(label, style: const TextStyle(fontSize: 13, color: AppColors.inkSoft))),
          Text(value, style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: color)),
        ],
      ),
    );
  }
}

