import 'package:flutter/material.dart';

import '../theme.dart';

/// 首页的功能卡：图标在上、标题与说明居中、底部一个圆形箭头。
///
/// 尺寸全部按卡片高度等比换算——卡片本身的宽高由首页按设计稿
/// 482×423 的固定比例给出，这里只管在高度 h 上排布元素。
/// 这样窗口宽窄变化时整张卡等比缩放，不会出现「卡拉扁了、字还是原字号」。
class FeatureCard extends StatelessWidget {
  const FeatureCard({
    super.key,
    required this.title,
    required this.subtitle,
    required this.colors,
    required this.asset,
    required this.onTap,
  });

  final String title;
  final String subtitle;
  final List<Color> colors;

  /// 透明底立体图标，512×512，内容四周留了约 12% 的透明边
  final String asset;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(
      builder: (context, box) {
        final h = box.maxHeight;
        final w = box.maxWidth;
        final radius = w * AppShape.cardRadiusRatio;
        final titleSize = (h * 0.118).clamp(15.0, 54.0);
        final subSize = (h * 0.066).clamp(9.5, 30.0);
        final arrow = (h * 0.135).clamp(24.0, 62.0);

        return Material(
          color: Colors.transparent,
          child: Ink(
            decoration: BoxDecoration(
              gradient: LinearGradient(
                begin: Alignment.topLeft,
                end: Alignment.bottomRight,
                colors: colors,
              ),
              borderRadius: BorderRadius.circular(radius),
              boxShadow: AppShape.cardShadow,
            ),
            child: InkWell(
              borderRadius: BorderRadius.circular(radius),
              onTap: onTap,
              child: Padding(
                padding: EdgeInsets.fromLTRB(w * 0.08, h * 0.050, w * 0.08, h * 0.050),
                child: Column(
                  mainAxisSize: MainAxisSize.max,
                  children: [
                    // 切图是 370×318 的横图，四周留了透明边，contain 才能
                    // 保证叶片和机身都不被裁掉
                    SizedBox(
                      height: h * 0.38,
                      child: Image.asset(
                        asset,
                        fit: BoxFit.contain,
                        filterQuality: FilterQuality.medium,
                      ),
                    ),
                    SizedBox(height: h * 0.008),
                    Text(
                      title,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      textAlign: TextAlign.center,
                      style: TextStyle(
                        fontSize: titleSize,
                        fontWeight: FontWeight.w800,
                        color: Colors.white,
                        height: 1.15,
                        letterSpacing: 1.0,
                        shadows: const [
                          Shadow(color: Color(0x33000000), blurRadius: 6, offset: Offset(0, 2)),
                        ],
                      ),
                    ),
                    SizedBox(height: h * 0.014),
                    Text(
                      subtitle,
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                      textAlign: TextAlign.center,
                      style: TextStyle(
                        fontSize: subSize,
                        height: 1.42,
                        color: Colors.white.withValues(alpha: 0.94),
                        shadows: const [
                          Shadow(color: Color(0x26000000), blurRadius: 5, offset: Offset(0, 1)),
                        ],
                      ),
                    ),
                    const Spacer(),
                    _ArrowButton(size: arrow),
                  ],
                ),
              ),
            ),
          ),
        );
      },
    );
  }
}

/// 圆形箭头，纯装饰，点击交给整张卡。
class _ArrowButton extends StatelessWidget {
  const _ArrowButton({required this.size});
  final double size;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: size,
      height: size,
      decoration: BoxDecoration(
        color: Colors.white.withValues(alpha: 0.24),
        shape: BoxShape.circle,
      ),
      child: Icon(
        Icons.arrow_forward_rounded,
        size: size * 0.52,
        color: Colors.white,
      ),
    );
  }
}
