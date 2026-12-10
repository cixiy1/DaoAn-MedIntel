import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../models/security.dart';
import '../state/app_state.dart';
import '../theme.dart';

/// 安全中心：三层防护清单、运行态与审计日志。
///
/// 数据全部来自 `/live/security`。防护条目是服务端写死的策略说明，
/// 审计日志与统计来自 SQLite，运行态来自采集管线——不做本地假开关，
/// 页面上不出现一个点下去什么都不做的「安全选项」。
class SecurityPage extends StatefulWidget {
  const SecurityPage({super.key});

  @override
  State<SecurityPage> createState() => _SecurityPageState();
}

class _SecurityPageState extends State<SecurityPage> {
  late Future<SecurityOverview> _future;

  @override
  void initState() {
    super.initState();
    _future = _load();
  }

  Future<SecurityOverview> _load() => context.read<AppState>().api.security();

  void _reload() {
    setState(() => _future = _load());
    context.read<AppState>().refreshStatus();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: const Color(0xFFF6FAF7),
      appBar: AppBar(
        title: const Text('安全中心', style: TextStyle(fontWeight: FontWeight.w700)),
        backgroundColor: Colors.white,
        surfaceTintColor: Colors.white,
        actions: [
          IconButton(
            tooltip: '刷新',
            onPressed: _reload,
            icon: const Icon(Icons.refresh_rounded),
          ),
        ],
      ),
      body: FutureBuilder<SecurityOverview>(
        future: _future,
        builder: (context, snap) {
          if (snap.connectionState == ConnectionState.waiting) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snap.hasError) {
            return _ErrorView(message: _friendlyError(snap.error!), onRetry: _reload);
          }
          return _Overview(data: snap.data ?? SecurityOverview.empty);
        },
      ),
    );
  }
}

String _friendlyError(Object error) {
  final msg = '$error';
  if (msg.contains('访问口令')) return msg;
  if (msg.contains('SocketException') ||
      msg.contains('TimeoutException') ||
      msg.contains('Connection refused') ||
      msg.contains('Failed host lookup')) {
    return '连不上树莓派。检查设备地址是否正确、设备是否已开机，以及本机是否在同一局域网。';
  }
  return msg;
}

class _Overview extends StatelessWidget {
  const _Overview({required this.data});
  final SecurityOverview data;

  @override
  Widget build(BuildContext context) {
    final connected = context.watch<AppState>().wsConnected;
    final rt = data.runtime;
    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 16, 16, 28),
      children: [
        if (data.fromFallback) ...[
          const _FallbackNotice(),
          const SizedBox(height: 14),
        ],
        _StatusCard(connected: connected, runtime: rt, fromFallback: data.fromFallback),
        const SizedBox(height: 14),
        _CountStrip(data: data),
        const SizedBox(height: 18),
        const _Heading(title: '三层防护', subtitle: '每条措施按「攻击输入 → 防护动作 → 系统响应 → 审计证据」闭环'),
        const SizedBox(height: 10),
        for (final layer in data.layers) ...[
          _LayerCard(layer: layer),
          const SizedBox(height: 12),
        ],
        if (!data.fromFallback) ...[
          const SizedBox(height: 8),
          const _Heading(title: '运行态', subtitle: '采集、推理与文本模型的当前状态'),
          const SizedBox(height: 10),
          _RuntimeCard(runtime: rt),
        ],
        const SizedBox(height: 18),
        _Heading(title: '审计日志', subtitle: '最近 ${data.audits.length} 条，来自服务端 SQLite'),
        const SizedBox(height: 10),
        _AuditCard(entries: data.audits),
        const SizedBox(height: 18),
        const _Heading(title: '数据去向', subtitle: '哪些数据离开这台设备'),
        const SizedBox(height: 10),
        const _PrivacyCard(),
      ],
    );
  }
}

/// 服务端还是旧版时给一条明确说明：能看的是策略与审计，运行态不可见。
class _FallbackNotice extends StatelessWidget {
  const _FallbackNotice();

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: AppColors.yellow.withValues(alpha: 0.09),
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppColors.yellow.withValues(alpha: 0.35)),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: const [
          Icon(Icons.info_outline_rounded, size: 18, color: AppColors.yellow),
          SizedBox(width: 10),
          Expanded(
            child: Text(
              '服务端还没有 /live/security，当前显示的是 Web 控制台的安全概览。'
              '三层防护与审计日志完整，链路运行态要等服务端更新后才可见。',
              style: TextStyle(fontSize: 12, height: 1.6, color: AppColors.ink),
            ),
          ),
        ],
      ),
    );
  }
}

/// 顶部状态：链路、访问口令、采集错误。演示态未设口令只作提示，不算故障。
class _StatusCard extends StatelessWidget {
  const _StatusCard({
    required this.connected,
    required this.runtime,
    required this.fromFallback,
  });
  final bool connected;
  final SecurityRuntime runtime;
  final bool fromFallback;

  @override
  Widget build(BuildContext context) {
    // 兼容来源没有运行态，这时只按 WebSocket 连接判断，不拿空帧率当故障。
    final healthy = fromFallback
        ? connected
        : connected && runtime.running && runtime.errors == 0 && runtime.openError.isEmpty;
    final color = healthy ? AppColors.green : AppColors.danger;
    return Container(
      padding: const EdgeInsets.all(18),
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
              Icon(healthy ? Icons.verified_user_rounded : Icons.shield_outlined,
                  size: 26, color: color),
              const SizedBox(width: 10),
              Expanded(
                child: Text(
                  healthy ? '链路正常' : '链路有异常',
                  style: TextStyle(fontSize: 18, fontWeight: FontWeight.w800, color: color),
                ),
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                decoration: BoxDecoration(
                  color: color.withValues(alpha: 0.10),
                  borderRadius: BorderRadius.circular(999),
                ),
                child: Text(healthy ? '运行中' : '待检查',
                    style: TextStyle(fontSize: 11.5, fontWeight: FontWeight.w700, color: color)),
              ),
            ],
          ),
          const SizedBox(height: 14),
          _StatusRow(label: '结果通道', value: connected ? '已连接' : '未连接', ok: connected),
          if (fromFallback)
            const _StatusRow(label: '访问口令', value: '未知（服务端未更新）', ok: null)
          else ...[
            _StatusRow(
              label: '访问口令',
              value: runtime.liveToken ? '已启用' : '未启用（局域网演示态）',
              ok: runtime.liveToken ? true : null,
            ),
            _StatusRow(
              label: '采集错误',
              value: '${runtime.errors} 次',
              ok: runtime.errors == 0 ? true : false,
            ),
          ],
          if (!fromFallback && runtime.openError.isNotEmpty) ...[
            const SizedBox(height: 8),
            Text('相机启动失败：${runtime.openError}',
                style: const TextStyle(fontSize: 12, color: AppColors.danger)),
          ],
        ],
      ),
    );
  }
}

class _StatusRow extends StatelessWidget {
  const _StatusRow({required this.label, required this.value, required this.ok});
  final String label;
  final String value;
  final bool? ok;

  @override
  Widget build(BuildContext context) {
    final color = ok == null
        ? AppColors.inkSoft
        : (ok! ? AppColors.green : AppColors.danger);
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 5),
      child: Row(
        children: [
          Expanded(child: Text(label, style: const TextStyle(fontSize: 13, color: AppColors.inkSoft))),
          Text(value,
              style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: color)),
        ],
      ),
    );
  }
}

/// 三个计数：拦截、通过、已留档的病害类别数。
class _CountStrip extends StatelessWidget {
  const _CountStrip({required this.data});
  final SecurityOverview data;

  @override
  Widget build(BuildContext context) {
    final blocked = data.auditCounts.entries
        .where((e) => e.key.contains('拦截') || e.key.contains('失败'))
        .fold<int>(0, (sum, e) => sum + e.value);
    final passed = data.auditCounts.entries
        .where((e) => e.key == '通过')
        .fold<int>(0, (sum, e) => sum + e.value);
    return Row(
      children: [
        _CountTile(label: '拦截', value: '$blocked', color: AppColors.danger),
        const SizedBox(width: 10),
        _CountTile(label: '通过', value: '$passed', color: AppColors.green),
        const SizedBox(width: 10),
        _CountTile(label: '留档类别', value: '${data.categoryCounts.length}', color: AppColors.blue),
      ],
    );
  }
}

class _CountTile extends StatelessWidget {
  const _CountTile({required this.label, required this.value, required this.color});
  final String label;
  final String value;
  final Color color;

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: Container(
        padding: const EdgeInsets.symmetric(vertical: 14),
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(16),
          border: Border.all(color: const Color(0xFFE7EFE9)),
        ),
        child: Column(
          children: [
            Text(value,
                style: TextStyle(fontSize: 22, fontWeight: FontWeight.w800, color: color)),
            const SizedBox(height: 4),
            Text(label, style: const TextStyle(fontSize: 11.5, color: AppColors.inkSoft)),
          ],
        ),
      ),
    );
  }
}

class _Heading extends StatelessWidget {
  const _Heading({required this.title, required this.subtitle});
  final String title;
  final String subtitle;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(title, style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w800)),
        const SizedBox(height: 4),
        Text(subtitle,
            style: const TextStyle(fontSize: 11.5, height: 1.5, color: AppColors.inkSoft)),
      ],
    );
  }
}

class _LayerCard extends StatelessWidget {
  const _LayerCard({required this.layer});
  final SecurityLayer layer;

  @override
  Widget build(BuildContext context) {
    return Container(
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
              const Icon(Icons.layers_outlined, size: 18, color: AppColors.green),
              const SizedBox(width: 8),
              Text(layer.name,
                  style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w800)),
              const Spacer(),
              Text('${layer.items.length} 条措施',
                  style: const TextStyle(fontSize: 11.5, color: AppColors.inkSoft)),
            ],
          ),
          const SizedBox(height: 10),
          for (var i = 0; i < layer.items.length; i++) ...[
            if (i > 0) const Divider(height: 20),
            _Measure(item: layer.items[i]),
          ],
        ],
      ),
    );
  }
}

class _Measure extends StatelessWidget {
  const _Measure({required this.item});
  final SecurityMeasure item;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        _MeasureLine(label: '攻击', text: item.attack, color: AppColors.danger),
        const SizedBox(height: 4),
        _MeasureLine(label: '防护', text: item.action, color: AppColors.green),
        const SizedBox(height: 4),
        _MeasureLine(label: '响应', text: item.response, color: AppColors.ink),
        const SizedBox(height: 5),
        Text('审计：${item.audit}',
            style: const TextStyle(fontSize: 11, color: Color(0xFF9DAEA3))),
      ],
    );
  }
}

class _MeasureLine extends StatelessWidget {
  const _MeasureLine({required this.label, required this.text, required this.color});
  final String label;
  final String text;
  final Color color;

  @override
  Widget build(BuildContext context) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        SizedBox(
          width: 44,
          child: Text('$label：',
              style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: color)),
        ),
        Expanded(
          child: Text(text, style: TextStyle(fontSize: 12.5, height: 1.5, color: color)),
        ),
      ],
    );
  }
}

class _RuntimeCard extends StatelessWidget {
  const _RuntimeCard({required this.runtime});
  final SecurityRuntime runtime;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: const Color(0xFFE7EFE9)),
      ),
      child: Column(
        children: [
          _MetaRow(label: '相机后端', value: runtime.streamBackend),
          _MetaRow(label: '推理模型', value: runtime.segmenter),
          _MetaRow(label: '画面帧率', value: '${runtime.streamFps.toStringAsFixed(1)} fps'),
          _MetaRow(label: '推理帧率', value: '${runtime.inferFps.toStringAsFixed(2)} fps'),
          _MetaRow(label: '推理耗时', value: '${runtime.inferMs.toStringAsFixed(0)} ms'),
          _MetaRow(label: '画面清晰度', value: runtime.sharpness.toStringAsFixed(1)),
          _MetaRow(label: '文本模型', value: runtime.llmModel),
          _MetaRow(
            label: '模型状态',
            value: runtime.llmEnabled ? '已接入（${runtime.llmSource}）' : '未接入',
            ok: runtime.llmEnabled ? true : null,
          ),
          if (runtime.llmLastError.isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Text('最近一次调用失败：${runtime.llmLastError}',
                  style: const TextStyle(fontSize: 12, color: AppColors.danger)),
            ),
        ],
      ),
    );
  }
}

class _MetaRow extends StatelessWidget {
  const _MetaRow({required this.label, required this.value, this.ok});
  final String label;
  final String value;
  final bool? ok;

  @override
  Widget build(BuildContext context) {
    final color = ok == null
        ? AppColors.ink
        : (ok! ? AppColors.green : AppColors.yellow);
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 6),
      child: Row(
        children: [
          Expanded(child: Text(label, style: const TextStyle(fontSize: 12.5, color: AppColors.inkSoft))),
          const SizedBox(width: 8),
          Flexible(
            child: Text(value,
                textAlign: TextAlign.right,
                overflow: TextOverflow.ellipsis,
                style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600, color: color)),
          ),
        ],
      ),
    );
  }
}

class _AuditCard extends StatelessWidget {
  const _AuditCard({required this.entries});
  final List<AuditEntry> entries;

  @override
  Widget build(BuildContext context) {
    if (entries.isEmpty) {
      return Container(
        padding: const EdgeInsets.all(20),
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(18),
          border: Border.all(color: const Color(0xFFE7EFE9)),
        ),
        child: const Text('暂无审计记录。',
            style: TextStyle(fontSize: 13, color: AppColors.inkSoft)),
      );
    }
    return Container(
      padding: const EdgeInsets.symmetric(vertical: 6),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: const Color(0xFFE7EFE9)),
      ),
      child: Column(
        children: [
          for (var i = 0; i < entries.length; i++) ...[
            if (i > 0) const Divider(height: 1),
            _AuditTile(entry: entries[i]),
          ],
        ],
      ),
    );
  }
}

class _AuditTile extends StatelessWidget {
  const _AuditTile({required this.entry});
  final AuditEntry entry;

  @override
  Widget build(BuildContext context) {
    final color = entry.blocked ? AppColors.danger : AppColors.green;
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Container(
            width: 7,
            height: 7,
            margin: const EdgeInsets.only(top: 6, right: 10),
            decoration: BoxDecoration(color: color, shape: BoxShape.circle),
          ),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Text(entry.type,
                        style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w700)),
                    const SizedBox(width: 8),
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 2),
                      decoration: BoxDecoration(
                        color: color.withValues(alpha: 0.10),
                        borderRadius: BorderRadius.circular(6),
                      ),
                      child: Text(entry.result,
                          style: TextStyle(fontSize: 10.5, fontWeight: FontWeight.w700, color: color)),
                    ),
                    const Spacer(),
                    Text(entry.time,
                        style: const TextStyle(fontSize: 10.5, color: Color(0xFF9DAEA3))),
                  ],
                ),
                const SizedBox(height: 5),
                Text(
                  '${entry.actor} · ${entry.detail}',
                  style: const TextStyle(fontSize: 12, height: 1.5, color: AppColors.inkSoft),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _PrivacyCard extends StatelessWidget {
  const _PrivacyCard();

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: const Color(0xFFE7EFE9)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: const [
          _Bullet('画面与结论只在局域网内传输，不经过本项目自己的服务器。'),
          _Bullet('生成解读时，问题文本与当帧结论摘要会发往所选模型服务商；定格图不上传。'),
          _Bullet('API Key 只写入树莓派本地配置，手机端不保存。'),
          _Bullet('涉及具体农药用量的回答会被整段替换，不提供剂量建议。'),
          _Bullet('留档只写类别、置信度与文字结论，不写原始画面。'),
        ],
      ),
    );
  }
}

class _Bullet extends StatelessWidget {
  const _Bullet(this.text);
  final String text;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 9),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Padding(
            padding: EdgeInsets.only(top: 6, right: 8),
            child: Icon(Icons.circle, size: 5, color: AppColors.green),
          ),
          Expanded(
            child: Text(text,
                style: const TextStyle(fontSize: 12.5, height: 1.6, color: AppColors.inkSoft)),
          ),
        ],
      ),
    );
  }
}

class _ErrorView extends StatelessWidget {
  const _ErrorView({required this.message, required this.onRetry});
  final String message;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(28),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Icon(Icons.cloud_off_rounded, size: 40, color: AppColors.inkSoft),
            const SizedBox(height: 14),
            Text(message,
                textAlign: TextAlign.center,
                style: const TextStyle(fontSize: 13, height: 1.6, color: AppColors.inkSoft)),
            const SizedBox(height: 16),
            FilledButton(onPressed: onRetry, child: const Text('重试')),
          ],
        ),
      ),
    );
  }
}
