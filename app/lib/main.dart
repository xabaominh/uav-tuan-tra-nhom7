import 'package:flutter/material.dart';

import 'man_hinh/dang_nhap.dart';

void main() => runApp(const UngDung());

class UngDung extends StatelessWidget {
  const UngDung({super.key});

  @override
  Widget build(BuildContext context) => MaterialApp(
    title: 'UAV tuần tra',
    debugShowCheckedModeBanner: false,
    theme: ThemeData(
      colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xFF1F4E79)),
      cardTheme: const CardThemeData(margin: EdgeInsets.zero),
    ),
    home: const ManDangNhap(),
  );
}
