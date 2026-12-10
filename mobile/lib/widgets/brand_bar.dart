import 'package:flutter/material.dart';

import '../theme.dart';

/// 顶部品牌栏：左侧 logo 与标题，右侧时间与连接状态。
///
/// 时间自己格式化，不引 intl 的 locale 包：只需要「10:24 / 2026年12月1日 星期二」，
/// 为这一行去初始化 DateFormat 的本地化数据不划算。
class BrandBar extends StatelessWidget {
  const BrandBar({super.key, this.connected = false, this.compact = false});

  final bool connected;
  final bool compact;

  @override
  Widget build(BuildContext context) {
    final now = DateTime.now();
    const weekdays = ['一', '二', '三', '四', '五', '六', '日'];
    final time = '${now.hour.toString().padLeft(2, '0')}:${now.minute.toString().padLeft(2, '0')}';
    final date = '${now.year}年${now.month}月${now.day}日  星期${weekdays[now.weekday - 1]}';

    return Row(
      crossAxisAlignment: CrossAxisAlignment.center,
      children: [
        // 叶子直接用素材原图，不加白底托片：顶部是浅色渐变，
        // 垫一层白色方块会显得多余。
        SizedBox(
          height: compact ? 38 : 50,
          child: Image.asset(
            'assets/images/logo.png',
            fit: BoxFit.contain,
            filterQuality: FilterQuality.high,
          ),
        ),
        const SizedBox(width: 10),
        Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(
              '稻安智医',
              style: TextStyle(
                fontSize: compact ? 19 : titleSize(context),
                fontWeight: FontWeight.w800,
                color: AppColors.ink,
                letterSpacing: 1.2,
              ),
            ),
            const SizedBox(height: 2),
            Text(
              '看得见 · 识得准 · 治得对 · 用得安',
              style: TextStyle(
                fontSize: compact ? 11 : 12.5,
                color: AppColors.inkSoft,
                letterSpacing: 0.2,
              ),
            ),
          ],
        ),
        const Spacer(),
        Column(
          crossAxisAlignment: CrossAxisAlignment.end,
          mainAxisSize: MainAxisSize.min,
          children: [
            Row(
              children: [
                _Dot(ok: connected),
                const SizedBox(width: 8),
                Text(
                  time,
                  style: TextStyle(
                    fontSize: compact ? 16 : 22,
                    fontWeight: FontWeight.w700,
                    color: AppColors.ink,
                    fontFeatures: const [FontFeature.tabularFigures()],
                  ),
                ),
              ],
            ),
            Text(date, style: TextStyle(fontSize: compact ? 10 : 12, color: AppColors.inkSoft)),
          ],
        ),
      ],
    );
  }
}

/// 连接指示灯：绿＝已连上树莓派，橙＝正在重连。
class _Dot extends StatelessWidget {
  const _Dot({required this.ok});
  final bool ok;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: 8,
      height: 8,
      decoration: BoxDecoration(
        color: ok ? AppColors.greenLight : AppColors.yellow,
        shape: BoxShape.circle,
      ),
    );
  }
}
