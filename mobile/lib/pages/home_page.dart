import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../state/app_state.dart';
import '../theme.dart';
import '../widgets/brand_bar.dart';
import '../widgets/feature_card.dart';
import 'chat_page.dart';
import 'history_page.dart';
import 'scan_page.dart';
import 'security_page.dart';
import 'settings_page.dart';

/// 首页：品牌栏 + 四宫格入口 + 底部用户条，背景是田间实景。
///
/// 卡片按设计稿 482×423 的比例定尺寸，宽度还受可用高度约束，
/// 因此无论窗口多宽多窄，四张卡都同时完整可见、且比例不变。
class HomePage extends StatelessWidget {
  const HomePage({super.key});

  /// 内容最大宽度，和设计稿两列卡片加间距后的宽度一致
  static const _maxContent = 1060.0;

  @override
  Widget build(BuildContext context) {
    final state = context.watch<AppState>();

    return Scaffold(
      body: Stack(
        children: [
          const _Backdrop(),
          // Stack 对非定位子元素给的是松约束，SafeArea 直接放进来会收缩成内容宽度、
          // 贴在左上角。这里显式铺满，整列才会居中并撑满可用高度。
          Positioned.fill(
            child: SafeArea(
              child: LayoutBuilder(
                builder: (context, box) {
                  final pad = (box.maxWidth * 0.04).clamp(14.0, 44.0);
                  // 这里拿到的是紧约束（320 屏就是 320），后面 ConstrainedBox 和
                  // Column 会把水平约束放松到 1060，_CardGrid 自己拿不到真实可用宽度。
                  // 先把内容宽度算出来传下去，否则卡片会按高度撑到 172px，两列溢出屏幕。
                  final contentWidth = box.maxWidth - pad * 2;
                  return Center(
                    child: ConstrainedBox(
                      constraints: const BoxConstraints(maxWidth: _maxContent),
                      child: Padding(
                        padding: EdgeInsets.fromLTRB(pad, 10, pad, 10),
                        child: Column(
                          children: [
                            BrandBar(connected: state.wsConnected),
                            const SizedBox(height: 14),
                            Expanded(
                              child: _CardGrid(
                                cards: _cards(context),
                                availableWidth: contentWidth,
                              ),
                            ),
                            const SizedBox(height: 14),
                            _UserBar(connected: state.wsConnected),
                          ],
                        ),
                      ),
                    ),
                  );
                },
              ),
            ),
          ),
        ],
      ),
    );
  }

  /// 四张卡的定义集中在这里，改文案不用翻布局代码。
  List<Widget> _cards(BuildContext context) {
    return [
      FeatureCard(
        title: '开始扫描',
        subtitle: '拍照识别作物病虫害\n快速获取诊断结果',
        colors: AppColors.cardGreen,
        asset: 'assets/images/art_scan.png',
        onTap: () => _go(context, const ScanPage()),
      ),
      FeatureCard(
        title: 'AI 农业问诊',
        subtitle: '随时提问，获取专业的\n种植建议与解决方案',
        colors: AppColors.cardBlue,
        asset: 'assets/images/art_ai.png',
        onTap: () => _go(context, const ChatPage()),
      ),
      FeatureCard(
        title: '历史诊断',
        subtitle: '查看以往的诊断记录\n便于跟踪与对比',
        colors: AppColors.cardOrange,
        asset: 'assets/images/art_history.png',
        onTap: () => _go(context, const HistoryPage()),
      ),
      FeatureCard(
        title: '安全中心',
        subtitle: '三层防护、审计日志\n与链路运行态',
        colors: AppColors.cardPurple,
        asset: 'assets/images/art_security.png',
        onTap: () => _go(context, const SecurityPage()),
      ),
    ];
  }

  void _go(BuildContext context, Widget page) {
    Navigator.of(context).push(MaterialPageRoute(builder: (_) => page));
  }
}

/// 四宫格。卡片尺寸同时受可用宽度与高度约束，比例锁死在设计稿上。
class _CardGrid extends StatelessWidget {
  const _CardGrid({required this.cards, required this.availableWidth});
  final List<Widget> cards;

  /// 外层 Column 算好的真实可用宽度。不能在这里用 LayoutBuilder 的 maxWidth：
  /// Column 给的是松约束，宽屏上会一路放到 ConstrainedBox 的上限 1060。
  final double availableWidth;

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(
      builder: (context, box) {
        const gapX = 20.0;
        const gapY = 18.0;

        // 矮屏上先按高度算能放多大，宽屏上再按宽度算，取小的那个
        final byHeight = (box.maxHeight - gapY) / 2 * AppShape.cardRatio;
        final byWidth = (availableWidth - gapX) / 2;
        final cardW = [byWidth, byHeight, AppShape.cardWidth]
            .reduce((a, b) => a < b ? a : b)
            .floorToDouble();
        final cardH = (cardW / AppShape.cardRatio).floorToDouble();

        // 顶对齐：设计稿里四张卡紧接在品牌栏下方，余下的高度留给稻田背景，
        // 竖屏上居中的话顶部会空出一大块。
        return Align(
          alignment: Alignment.topCenter,
          child: SingleChildScrollView(
            child: Wrap(
              alignment: WrapAlignment.center,
              spacing: gapX,
              runSpacing: gapY,
              children: [
                for (final card in cards) SizedBox(width: cardW, height: cardH, child: card),
              ],
            ),
          ),
        );
      },
    );
  }
}

/// 底部用户条：头像 + 问候 + 系统设置入口。
class _UserBar extends StatelessWidget {
  const _UserBar({required this.connected});
  final bool connected;

  @override
  Widget build(BuildContext context) {
    // 320 屏上两段文字加头像放一行会把「您好，农友」挤成竖排，
    // 窄屏只留设置图标，文字让给左侧问候。
    final narrow = MediaQuery.of(context).size.width < 400;
    return Container(
      padding: EdgeInsets.symmetric(horizontal: narrow ? 12 : 16, vertical: 11),
      decoration: BoxDecoration(
        color: Colors.white.withValues(alpha: 0.95),
        borderRadius: BorderRadius.circular(999),
        boxShadow: AppShape.barShadow,
      ),
      child: Row(
        children: [
          CircleAvatar(
            radius: narrow ? 16 : 19,
            backgroundColor: const Color(0xFFE7EFE9),
            child: Icon(Icons.person_rounded, size: narrow ? 19 : 22, color: AppColors.inkSoft),
          ),
          SizedBox(width: narrow ? 8 : 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(
                  '您好，农友',
                  maxLines: 1,
                  style: TextStyle(fontWeight: FontWeight.w700, fontSize: narrow ? 13 : 14.5),
                ),
                Text(
                  connected ? '一起守护作物健康' : '未连接树莓派',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(fontSize: narrow ? 10.5 : 11.5, color: AppColors.inkSoft),
                ),
              ],
            ),
          ),
          if (!narrow)
            Container(
              height: 26,
              width: 1,
              margin: const EdgeInsets.symmetric(horizontal: 12),
              color: const Color(0xFFE2EAE4),
            ),
          GestureDetector(
            onTap: () => Navigator.of(context)
                .push(MaterialPageRoute(builder: (_) => const SettingsPage())),
            behavior: HitTestBehavior.opaque,
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Container(
                  padding: const EdgeInsets.all(5),
                  decoration: const BoxDecoration(
                    color: Color(0xFFEAF1EC),
                    shape: BoxShape.circle,
                  ),
                  child: const Icon(Icons.settings_rounded, size: 15, color: AppColors.inkSoft),
                ),
                if (!narrow) ...[
                  const SizedBox(width: 9),
                  Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    mainAxisSize: MainAxisSize.min,
                    children: const [
                      Text('系统设置',
                          style: TextStyle(fontWeight: FontWeight.w700, fontSize: 13)),
                      Text('个性化配置与管理',
                          style: TextStyle(fontSize: 10.5, color: AppColors.inkSoft)),
                    ],
                  ),
                  const SizedBox(width: 2),
                  const Icon(Icons.chevron_right_rounded, color: AppColors.inkSoft, size: 20),
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }
}

/// 背景：田间实景铺满。底图自带天空与稻田，底部对齐就能保证稻田不被裁掉，
/// 再压一层极淡的白色渐变，让顶部标题与卡片在浅蓝天空上更清楚。
class _Backdrop extends StatelessWidget {
  const _Backdrop();

  @override
  Widget build(BuildContext context) {
    return Positioned.fill(
      child: Stack(
        fit: StackFit.expand,
        children: [
          Image.asset(
            'assets/images/bg_field.jpg',
            fit: BoxFit.cover,
            alignment: Alignment.bottomCenter,
            filterQuality: FilterQuality.medium,
          ),
          const DecoratedBox(
            decoration: BoxDecoration(
              gradient: LinearGradient(
                begin: Alignment.topCenter,
                end: Alignment.bottomCenter,
                colors: [Color(0x33FFFFFF), Color(0x00FFFFFF), Color(0x1AFFFFFF)],
                stops: [0, 0.45, 1],
              ),
            ),
          ),
        ],
      ),
    );
  }
}
