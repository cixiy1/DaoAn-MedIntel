import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import 'pages/home_page.dart';
import 'state/app_state.dart';
import 'theme.dart';

/// 稻安智医 · 实时诊断客户端。
///
/// 分工：树莓派负责取帧、推理、推送；这里只负责显示与交互。
void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const DaoAnApp());
}

class DaoAnApp extends StatelessWidget {
  const DaoAnApp({super.key});

  @override
  Widget build(BuildContext context) {
    return ChangeNotifierProvider(
      create: (_) => AppState()..init(),
      child: MaterialApp(
        title: '稻安智医',
        debugShowCheckedModeBanner: false,
        theme: buildTheme(),
        home: const HomePage(),
      ),
    );
  }
}
