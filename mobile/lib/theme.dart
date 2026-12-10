import 'package:flutter/material.dart';
import 'package:flutter/foundation.dart' show defaultTargetPlatform, TargetPlatform;

/// 配色取自设计稿的采样值，四张卡各一档渐变。
///
/// 卡面是高饱和实色，卡内文字一律白字，靠投影和背景拉开层次；
/// 换配色时四档要一起调，只改一档整屏看起来会像拼的。
class AppColors {
  // 天空与田野，仅在没有背景图时兜底
  static const skyTop = Color(0xFFB8E5FC);
  static const skyMid = Color(0xFFC6EBFE);
  static const bgBottom = Color(0xFFEAF7EF);

  static const surface = Colors.white;
  static const ink = Color(0xFF17251D);
  static const inkSoft = Color(0xFF5C6F63);

  static const green = Color(0xFF02973D);
  static const greenLight = Color(0xFF4CBF62);
  static const inkOnGreen = Colors.white;

  static const blue = Color(0xFF0985F7);
  static const yellow = Color(0xFFF58200);
  static const purple = Color(0xFF7C4AF7);
  static const danger = Color(0xFFD2604F);
  static const leaf = Color(0xFF2E9E4F);

  // 四张卡的对角渐变（左上→右下），顺序与首页四宫格一致
  static const cardGreen = [Color(0xFF0A9B44), Color(0xFF00803A)];
  static const cardBlue = [Color(0xFF0A89F8), Color(0xFF005FE6)];
  static const cardOrange = [Color(0xFFFF9A1B), Color(0xFFF27600)];
  static const cardPurple = [Color(0xFF7E4CF8), Color(0xFF6336EA)];
}

/// 圆角与阴影统一在这里，避免每处各写一套。
class AppShape {
  /// 设计稿卡片圆角占卡宽的比例，约 32 / 482
  static const cardRadiusRatio = 0.066;

  /// 胶囊形的圆角，按半径给足即可
  static const chipRadius = 999.0;

  /// 设计稿单卡尺寸 482×423，卡片按这个比例缩放，不随窗口随意变形
  static const cardWidth = 482.0;
  static const cardHeight = 423.0;
  static const cardRatio = cardWidth / cardHeight;

  /// 卡面本身很艳，投影压浅一点，太重会在浅蓝天空上发脏
  static const cardShadow = [
    BoxShadow(color: Color(0x1F0B3B22), blurRadius: 18, offset: Offset(0, 8)),
  ];

  static const barShadow = [
    BoxShadow(color: Color(0x14000000), blurRadius: 18, offset: Offset(0, 6)),
  ];
}

/// 全局主题。字体走系统默认，中文在 macOS / Android 上都好看。
ThemeData buildTheme() {
  // Flutter 内置字体没有中文字形。Android/iOS/macOS 靠系统中文回退，
  // Linux 桌面（树莓派）必须指定 fontconfig 里实际存在的 CJK 字体，
  // 否则所有汉字显示为方块。
  final cjkFont = defaultTargetPlatform == TargetPlatform.linux
      ? 'Noto Sans CJK SC'
      : null;
  final base = ThemeData(
    useMaterial3: true,
    fontFamily: cjkFont,
    colorScheme: ColorScheme.fromSeed(
      seedColor: AppColors.green,
      brightness: Brightness.light,
    ),
    scaffoldBackgroundColor: AppColors.bgBottom,
  );
  return base.copyWith(
    textTheme: base.textTheme.apply(
      bodyColor: AppColors.ink,
      displayColor: AppColors.ink,
    ),
    appBarTheme: const AppBarTheme(
      backgroundColor: Colors.transparent,
      elevation: 0,
      foregroundColor: AppColors.ink,
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        backgroundColor: AppColors.green,
        foregroundColor: Colors.white,
        padding: const EdgeInsets.symmetric(horizontal: 22, vertical: 14),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
      ),
    ),
  );
}

/// 标题字号随屏宽收一点，手机上不挤。
double titleSize(BuildContext context) =>
    MediaQuery.sizeOf(context).width >= 900 ? 26 : 21;
