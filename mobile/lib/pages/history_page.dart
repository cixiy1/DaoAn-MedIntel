import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../models/detection.dart';
import '../state/app_state.dart';
import '../theme.dart';

/// 历史诊断：从 `/live/history` 拉记录，点开看当时落库的那份说明。
///
/// 记录有两个来源：定格分析（完整四段报告）与「保存本次结论」（一句处置建议）。
/// 数据库只存类别、置信度与文字结论，不存原图，所以详情页不提供照片预览。
class HistoryPage extends StatefulWidget {
  const HistoryPage({super.key});

  @override
  State<HistoryPage> createState() => _HistoryPageState();
}

class _HistoryPageState extends State<HistoryPage> {
  late Future<List<DiagnosisRecord>> _future;
  String _userFilter = '';

  @override
  void initState() {
    super.initState();
    _future = _load();
  }

  Future<List<DiagnosisRecord>> _load() => context.read<AppState>().api.history();

  void _reload() {
    setState(() => _future = _load());
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: const Color(0xFFF6FAF7),
      appBar: AppBar(
        title: const Text('历史诊断', style: TextStyle(fontWeight: FontWeight.w700)),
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
      body: FutureBuilder<List<DiagnosisRecord>>(
        future: _future,
        builder: (context, snap) {
          if (snap.connectionState == ConnectionState.waiting) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snap.hasError) {
            return _ErrorView(message: _friendlyError(snap.error!), onRetry: _reload);
          }
          final all = snap.data ?? const <DiagnosisRecord>[];
          if (all.isEmpty) {
            return const Center(
              child: Padding(
                padding: EdgeInsets.all(28),
                child: Text(
                  '还没有诊断记录。在实时诊断页点「拍摄分析」或「保存本次结论」即可留档。',
                  textAlign: TextAlign.center,
                  style: TextStyle(color: AppColors.inkSoft, fontSize: 13, height: 1.6),
                ),
              ),
            );
          }
          final users = all.map((r) => r.user).where((u) => u.isNotEmpty).toSet().toList()..sort();
          if (_userFilter.isNotEmpty && !users.contains(_userFilter)) _userFilter = '';
          final list = _userFilter.isEmpty
              ? all
              : all.where((r) => r.user == _userFilter).toList();
          return Column(
            children: [
              _FilterBar(
                total: all.length,
                shown: list.length,
                users: users,
                selected: _userFilter,
                onChanged: (v) => setState(() => _userFilter = v),
              ),
              Expanded(
                child: ListView.separated(
                  padding: const EdgeInsets.fromLTRB(16, 4, 16, 16),
                  itemCount: list.length,
                  separatorBuilder: (_, _) => const SizedBox(height: 10),
                  itemBuilder: (_, i) => _RecordTile(record: list[i]),
                ),
              ),
            ],
          );
        },
      ),
    );
  }
}

/// 把底层异常翻成人能照着排查的一句话。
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

/// 顶部：条数 + 按操作人筛选。种子数据里有多个用户，不筛选容易把别人的记录当成自己的。
class _FilterBar extends StatelessWidget {
  const _FilterBar({
    required this.total,
    required this.shown,
    required this.users,
    required this.selected,
    required this.onChanged,
  });
  final int total;
  final int shown;
  final List<String> users;
  final String selected;
  final ValueChanged<String> onChanged;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      color: Colors.white,
      padding: const EdgeInsets.fromLTRB(16, 10, 16, 10),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            '共 $total 条记录，当前显示 $shown 条 · 点开任意一条看完整说明',
            style: const TextStyle(fontSize: 12, color: AppColors.inkSoft),
          ),
          if (users.length > 1) ...[
            const SizedBox(height: 8),
            SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: Row(
                children: [
                  _Chip(label: '全部', selected: selected.isEmpty,
                      onTap: () => onChanged('')),
                  for (final u in users)
                    _Chip(label: u, selected: selected == u, onTap: () => onChanged(u)),
                ],
              ),
            ),
          ],
        ],
      ),
    );
  }
}

class _Chip extends StatelessWidget {
  const _Chip({required this.label, required this.selected, required this.onTap});
  final String label;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(right: 8),
      child: ChoiceChip(
        label: Text(label, style: const TextStyle(fontSize: 12)),
        selected: selected,
        onSelected: (_) => onTap(),
        showCheckmark: false,
        selectedColor: AppColors.green.withValues(alpha: 0.14),
        side: BorderSide(color: selected ? AppColors.green : const Color(0xFFE1EAE4)),
        labelStyle: TextStyle(
          color: selected ? AppColors.green : AppColors.inkSoft,
          fontWeight: FontWeight.w600,
        ),
      ),
    );
  }
}

class _RecordTile extends StatelessWidget {
  const _RecordTile({required this.record});
  final DiagnosisRecord record;

  @override
  Widget build(BuildContext context) {
    final lowConf = record.isUnknown;
    final color = lowConf ? AppColors.yellow : AppColors.green;

    return Material(
      color: Colors.white,
      borderRadius: BorderRadius.circular(16),
      child: InkWell(
        borderRadius: BorderRadius.circular(16),
        onTap: () => Navigator.of(context).push(
          MaterialPageRoute(builder: (_) => HistoryDetailPage(record: record)),
        ),
        child: Container(
          padding: const EdgeInsets.all(16),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(16),
            border: Border.all(color: const Color(0xFFE7EFE9)),
          ),
          child: Row(
            children: [
              Container(
                width: 44,
                height: 44,
                decoration: BoxDecoration(
                  color: color.withValues(alpha: 0.12),
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Icon(
                  lowConf ? Icons.help_outline_rounded : Icons.eco_rounded,
                  color: color,
                  size: 22,
                ),
              ),
              const SizedBox(width: 14),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Flexible(
                          child: Text(
                            record.category,
                            overflow: TextOverflow.ellipsis,
                            style: const TextStyle(fontSize: 15.5, fontWeight: FontWeight.w700),
                          ),
                        ),
                        const SizedBox(width: 8),
                        Text('${(record.confidence * 100).toStringAsFixed(0)}%',
                            style: TextStyle(fontSize: 12, color: color, fontWeight: FontWeight.w700)),
                      ],
                    ),
                    const SizedBox(height: 5),
                    Text(
                      '${record.createdAt} · ${record.user} · ${record.sourceLabel}',
                      style: const TextStyle(fontSize: 11.5, color: AppColors.inkSoft),
                    ),
                    const SizedBox(height: 4),
                    Text(
                      record.risk.isEmpty ? '—' : record.risk,
                      style: TextStyle(fontSize: 11.5, color: color, fontWeight: FontWeight.w600),
                    ),
                  ],
                ),
              ),
              const Icon(Icons.chevron_right_rounded, size: 20, color: AppColors.inkSoft),
            ],
          ),
        ),
      ),
    );
  }
}

/// 单条记录详情：结论、元信息、当初落库的说明全文。
class HistoryDetailPage extends StatelessWidget {
  const HistoryDetailPage({super.key, required this.record});
  final DiagnosisRecord record;

  @override
  Widget build(BuildContext context) {
    final lowConf = record.isUnknown;
    final color = lowConf ? AppColors.yellow : AppColors.green;
    final paragraphs = record.explanation
        .split('\n')
        .map((s) => s.trim())
        .where((s) => s.isNotEmpty)
        .toList();

    return Scaffold(
      backgroundColor: const Color(0xFFF6FAF7),
      appBar: AppBar(
        title: const Text('诊断详情', style: TextStyle(fontWeight: FontWeight.w700)),
        backgroundColor: Colors.white,
        surfaceTintColor: Colors.white,
      ),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Container(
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
                    Expanded(
                      child: Text(record.category,
                          style: const TextStyle(fontSize: 21, fontWeight: FontWeight.w800)),
                    ),
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                      decoration: BoxDecoration(
                        color: color.withValues(alpha: 0.12),
                        borderRadius: BorderRadius.circular(999),
                      ),
                      child: Text(
                        lowConf ? '低置信 · 需复核' : '正常出具',
                        style: TextStyle(fontSize: 11.5, fontWeight: FontWeight.w700, color: color),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 14),
                ClipRRect(
                  borderRadius: BorderRadius.circular(999),
                  child: LinearProgressIndicator(
                    value: record.confidence.clamp(0.0, 1.0).toDouble(),
                    minHeight: 7,
                    backgroundColor: const Color(0xFFEDF3EE),
                    valueColor: AlwaysStoppedAnimation(color),
                  ),
                ),
                const SizedBox(height: 8),
                Text('置信度 ${(record.confidence * 100).toStringAsFixed(1)}% · ${record.risk}',
                    style: const TextStyle(fontSize: 12.5, color: AppColors.inkSoft)),
                if (lowConf) ...[
                  const SizedBox(height: 12),
                  Container(
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: AppColors.yellow.withValues(alpha: 0.09),
                      borderRadius: BorderRadius.circular(12),
                    ),
                    child: const Text(
                      '这一帧的置信度低于判定阈值，模型已拒识。结论只作参考，请带病叶样品到当地植保站确认。',
                      style: TextStyle(fontSize: 12.5, height: 1.6, color: AppColors.ink),
                    ),
                  ),
                ],
              ],
            ),
          ),
          const SizedBox(height: 14),
          _MetaCard(record: record),
          const SizedBox(height: 14),
          Container(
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
                    const Text('诊断说明',
                        style: TextStyle(fontSize: 14, fontWeight: FontWeight.w800)),
                    const Spacer(),
                    Text(record.sourceLabel,
                        style: const TextStyle(fontSize: 11.5, color: AppColors.inkSoft)),
                  ],
                ),
                const SizedBox(height: 12),
                if (paragraphs.isEmpty)
                  const Text(
                    '这条记录只存了结论，没有附上文字说明。旧数据或「保存本次结论」产生的记录属于这种情况。',
                    style: TextStyle(fontSize: 13, height: 1.7, color: AppColors.inkSoft),
                  )
                else
                  for (final p in paragraphs)
                    Padding(
                      padding: const EdgeInsets.only(bottom: 12),
                      child: Text(p,
                          style: const TextStyle(fontSize: 13.5, height: 1.75, color: AppColors.ink)),
                    ),
              ],
            ),
          ),
          const SizedBox(height: 14),
          const Padding(
            padding: EdgeInsets.symmetric(horizontal: 4),
            child: Text(
              '留档只保存类别、置信度与文字结论，不保存原始画面。需要看带框照片时，请回到实时诊断页重新拍摄分析。',
              style: TextStyle(fontSize: 11.5, height: 1.6, color: AppColors.inkSoft),
            ),
          ),
        ],
      ),
    );
  }
}

class _MetaCard extends StatelessWidget {
  const _MetaCard({required this.record});
  final DiagnosisRecord record;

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
          _MetaRow(label: '记录号', value: record.id),
          _MetaRow(label: '时间', value: record.createdAt),
          _MetaRow(label: '操作人', value: record.user.isEmpty ? '—' : record.user),
          _MetaRow(label: '来源', value: record.sourceLabel),
        ],
      ),
    );
  }
}

class _MetaRow extends StatelessWidget {
  const _MetaRow({required this.label, required this.value});
  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 6),
      child: Row(
        children: [
          SizedBox(
            width: 62,
            child: Text(label, style: const TextStyle(fontSize: 12.5, color: AppColors.inkSoft)),
          ),
          Expanded(
            child: Text(value,
                textAlign: TextAlign.right,
                style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600)),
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
