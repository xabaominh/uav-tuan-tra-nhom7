import 'package:flutter/material.dart';

import 'man_hinh/dang_nhap.dart';
import 'man_hinh/giao_dien.dart';

void main() => runApp(const UngDung());

class UngDung extends StatelessWidget {
  const UngDung({super.key});

  @override
  Widget build(BuildContext context) => MaterialApp(
    title: 'UAV tuần tra',
    debugShowCheckedModeBanner: false,
    theme: chuDe(),
    home: const ManDangNhap(),
  );
}
