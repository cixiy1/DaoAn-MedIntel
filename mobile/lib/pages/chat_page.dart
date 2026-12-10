import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../models/detection.dart';
import '../services/chat_stream.dart';
import '../state/app_state.dart';
import '../theme.dart';

/// 一条对话消息。streaming 表示还在接收中，界面上加一个光标。
class _Msg {
  _Msg({required this.text, required this.mine, this.streaming = false});
  String text;
  final bool mine;
  bool streaming;
  List<String> sources = const [];
}

/// AI 农业问诊。
///
/// 从诊断页跳进来时会带上本帧结论，提问时一并发给服务端，模型才知道「你在问哪张图」。
class ChatPage extends StatefulWidget {
  const ChatPage({super.key, this.seedSummary});

  final DetectionSummary? seedSummary;

  @override
  State<ChatPage> createState() => _ChatPageState();
}

class _ChatPageState extends State<ChatPage> {
  final _input = TextEditingController();
  final _scroll = ScrollController();
  final List<_Msg> _messages = [];
  bool _busy = false;

  /// 是否跟随到底部。用户手动往上翻时置 false，翻回底部附近再恢复，
  /// 否则流式回答会把他正在看的历史记录一行行顶走。
  bool _follow = true;

  /// 一帧内只排一次贴底，流式返回时 delta 来得很密，不去重会排一串回调。
  bool _scrollPending = false;

  static const _suggestions = [
    '这个病斑是怎么判断出来的？',
    '现在这种严重程度需要马上处理吗？',
    '怎么减少下一季的发生？',
  ];

  @override
  void initState() {
    super.initState();
    _scroll.addListener(_onScroll);
  }

  @override
  void dispose() {
    _scroll.removeListener(_onScroll);
    _input.dispose();
    _scroll.dispose();
    super.dispose();
  }

  void _onScroll() {
    if (!_scroll.hasClients) return;
    final pos = _scroll.position;
    _follow = pos.maxScrollExtent - pos.pixels < 120;
  }

  @override
  Widget build(BuildContext context) {
    final state = context.watch<AppState>();
    final summary = widget.seedSummary;

    return Scaffold(
      backgroundColor: const Color(0xFFF4F9F5),
      appBar: AppBar(
        title: const Text('AI 农业问诊', style: TextStyle(fontWeight: FontWeight.w700)),
        backgroundColor: Colors.white,
        surfaceTintColor: Colors.white,
      ),
      body: Column(
        children: [
          if (summary != null && summary.label.isNotEmpty)
            Container(
              width: double.infinity,
              margin: const EdgeInsets.fromLTRB(16, 12, 16, 0),
              padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
              decoration: BoxDecoration(
                color: const Color(0xFFE9F4EC),
                borderRadius: BorderRadius.circular(14),
              ),
              child: Row(
                children: [
                  const Icon(Icons.center_focus_strong_rounded, size: 18, color: AppColors.green),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      '本次结论：${summary.label} · 置信度 ${(summary.conf * 100).toStringAsFixed(0)}%'
                      ' · 覆盖 ${(summary.coverage * 100).toStringAsFixed(1)}%',
                      style: const TextStyle(fontSize: 12.5, color: AppColors.green),
                    ),
                  ),
                ],
              ),
            ),
          Expanded(
            child: _messages.isEmpty
                ? _EmptyHint(suggestions: _suggestions, onPick: _send)
                : ListView.builder(
                    controller: _scroll,
                    padding: const EdgeInsets.all(16),
                    itemCount: _messages.length,
                    itemBuilder: (_, i) => _Bubble(msg: _messages[i]),
                  ),
          ),
          _Composer(
            controller: _input,
            busy: _busy,
            connected: state.wsConnected,
            onSend: () => _send(_input.text),
          ),
        ],
      ),
    );
  }

  /// 发一条消息并消费流式回复。整段替换事件（后端发现回答带用量时发）直接覆盖文本。
  Future<void> _send(String raw) async {
    final text = raw.trim();
    if (text.isEmpty || _busy) return;
    _input.clear();
    _follow = true; // 自己发的消息，无条件跟到底
    setState(() {
      _busy = true;
      _messages.add(_Msg(text: text, mine: true));
      _messages.add(_Msg(text: '', mine: false, streaming: true));
    });
    _scrollToEnd();

    final state = context.read<AppState>();
    final stream = ChatStream(baseUrl: state.baseUrl, token: state.token);
    final reply = _messages.last;
    var buffer = StringBuffer();

    await for (final ev in stream.send(text, widget.seedSummary ?? state.detection.summary)) {
      if (!mounted) return;
      switch (ev.type) {
        case 'delta':
          buffer.write(ev.text);
          setState(() => reply.text = buffer.toString());
        case 'replace':
          buffer = StringBuffer(ev.text);
          setState(() => reply.text = ev.text);
        case 'error':
          setState(() => reply.text = ev.message);
        case 'done':
          setState(() {
            reply.streaming = false;
            reply.sources = ev.sources;
            if (reply.text.isEmpty) reply.text = '（没有拿到回答）';
          });
      }
      _scrollToEnd();
    }
    if (mounted) setState(() => _busy = false);
  }

  /// 贴到底部。
  ///
  /// 目标必须是 maxScrollExtent 本身，不能额外加偏移：超出可滚动范围的目标值在
  /// BouncingScrollPhysics（macOS / iOS 默认）下会先真的滚过去再弹回来，
  /// 表现就是列表往上顶一下，流式回答时每来一个字都顶一次。
  /// 已经在底部时直接返回，避免反复启动动画互相打断。
  void _scrollToEnd() {
    if (_scrollPending) return;
    _scrollPending = true;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      _scrollPending = false;
      if (!mounted || !_scroll.hasClients) return;
      final pos = _scroll.position;
      final target = pos.maxScrollExtent;
      if ((pos.pixels - target).abs() < 2) return;
      if (!_follow) return;
      _scroll.animateTo(
        target,
        duration: const Duration(milliseconds: 160),
        curve: Curves.easeOut,
      );
    });
  }
}

class _EmptyHint extends StatelessWidget {
  const _EmptyHint({required this.suggestions, required this.onPick});
  final List<String> suggestions;
  final ValueChanged<String> onPick;

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.fromLTRB(20, 28, 20, 20),
      children: [
        const Icon(Icons.auto_awesome_rounded, size: 40, color: AppColors.green),
        const SizedBox(height: 14),
        const Text(
          '问点什么？',
          textAlign: TextAlign.center,
          style: TextStyle(fontSize: 19, fontWeight: FontWeight.w700),
        ),
        const SizedBox(height: 6),
        const Text(
          '回答只依据本地植保规程，涉及具体用药剂量会直接拒答。',
          textAlign: TextAlign.center,
          style: TextStyle(fontSize: 12.5, color: AppColors.inkSoft, height: 1.6),
        ),
        const SizedBox(height: 22),
        for (final s in suggestions)
          Padding(
            padding: const EdgeInsets.only(bottom: 10),
            child: InkWell(
              borderRadius: BorderRadius.circular(14),
              onTap: () => onPick(s),
              child: Container(
                padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
                decoration: BoxDecoration(
                  color: Colors.white,
                  borderRadius: BorderRadius.circular(14),
                  border: Border.all(color: const Color(0xFFE3EDE6)),
                ),
                child: Row(
                  children: [
                    const Icon(Icons.chat_bubble_outline_rounded, size: 16, color: AppColors.inkSoft),
                    const SizedBox(width: 10),
                    Expanded(child: Text(s, style: const TextStyle(fontSize: 13.5))),
                  ],
                ),
              ),
            ),
          ),
      ],
    );
  }
}

class _Bubble extends StatelessWidget {
  const _Bubble({required this.msg});
  final _Msg msg;

  @override
  Widget build(BuildContext context) {
    final mine = msg.mine;
    return Align(
      alignment: mine ? Alignment.centerRight : Alignment.centerLeft,
      child: Container(
        margin: const EdgeInsets.only(bottom: 12),
        padding: const EdgeInsets.symmetric(horizontal: 15, vertical: 12),
        constraints: const BoxConstraints(maxWidth: 560),
        decoration: BoxDecoration(
          color: mine ? AppColors.green : Colors.white,
          borderRadius: BorderRadius.only(
            topLeft: const Radius.circular(16),
            topRight: const Radius.circular(16),
            bottomLeft: Radius.circular(mine ? 16 : 4),
            bottomRight: Radius.circular(mine ? 4 : 16),
          ),
          border: mine ? null : Border.all(color: const Color(0xFFE6EDE8)),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(
              msg.text.isEmpty && msg.streaming ? '思考中…' : msg.text,
              style: TextStyle(
                fontSize: 14,
                height: 1.65,
                color: mine ? Colors.white : AppColors.ink,
              ),
            ),
            if (msg.sources.isNotEmpty && !msg.streaming) ...[
              const SizedBox(height: 8),
              Wrap(
                spacing: 6,
                runSpacing: 4,
                children: [
                  for (final s in msg.sources)
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                      decoration: BoxDecoration(
                        color: const Color(0xFFF1F5F2),
                        borderRadius: BorderRadius.circular(8),
                      ),
                      child: Text('· $s', style: const TextStyle(fontSize: 10.5, color: AppColors.inkSoft)),
                    ),
                ],
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _Composer extends StatelessWidget {
  const _Composer({required this.controller, required this.busy, required this.connected, required this.onSend});
  final TextEditingController controller;
  final bool busy;
  final bool connected;
  final VoidCallback onSend;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.fromLTRB(14, 10, 14, 14),
      decoration: const BoxDecoration(
        color: Colors.white,
        border: Border(top: BorderSide(color: Color(0xFFE8EFEA))),
      ),
      child: SafeArea(
        top: false,
        child: Row(
          children: [
            Expanded(
              child: TextField(
                controller: controller,
                minLines: 1,
                maxLines: 4,
                textInputAction: TextInputAction.send,
                onSubmitted: (_) => onSend(),
                decoration: InputDecoration(
                  hintText: connected ? '描述症状或提问…' : '未连接设备，回答可能不可用',
                  filled: true,
                  fillColor: const Color(0xFFF3F7F4),
                  contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
                  border: OutlineInputBorder(borderRadius: BorderRadius.circular(14), borderSide: BorderSide.none),
                ),
              ),
            ),
            const SizedBox(width: 10),
            IconButton.filled(
              onPressed: busy ? null : onSend,
              icon: busy
                  ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                  : const Icon(Icons.arrow_upward_rounded),
              style: IconButton.styleFrom(backgroundColor: AppColors.green, minimumSize: const Size(46, 46)),
            ),
          ],
        ),
      ),
    );
  }
}
