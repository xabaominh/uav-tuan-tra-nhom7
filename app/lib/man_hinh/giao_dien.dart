import 'package:flutter/material.dart';

/// Màu lấy từ bản đồ hàng không: nền trời nhạt, chữ mực xanh, đường bay hồng sen.
/// Đỏ chỉ dùng cho nguy cấp, hổ phách cho cảnh báo.
abstract final class Mau {
  static const muc = Color(0xFF12303F);
  static const mo = Color(0xFF4C6472);
  static const troi = Color(0xFFDFEAF0);
  static const dat = Color(0xFFBDD0DA);
  static const vien = Color(0xFFD3DEE4);
  static const duongBay = Color(0xFFB5177E);
  static const nguyCap = Color(0xFFC4231C);
  static const canhBao = Color(0xFF9A5B00);
  static const tot = Color(0xFF1A7A4A);
  static const khungHinh = Color(0xFF1B3745);
}

/// Chữ hẹp và đậm cho số đo và tên trạng thái, đọc được từ xa.
TextStyle chuSo(double co, {Color mau = Mau.muc}) => TextStyle(
  fontFamily: 'RobotoCondensed',
  fontWeight: FontWeight.w700,
  fontSize: co,
  height: 1.15,
  color: mau,
  fontFeatures: const [FontFeature.tabularFigures()],
);

const chuPhu = TextStyle(fontSize: 13, height: 1.4, color: Mau.mo);
const chuMuc = TextStyle(
  fontSize: 16,
  fontWeight: FontWeight.w700,
  color: Mau.muc,
);

ThemeData chuDe() {
  final bo = RoundedRectangleBorder(borderRadius: BorderRadius.circular(8));
  const chuNut = TextStyle(
    fontFamily: 'Roboto',
    fontSize: 15,
    fontWeight: FontWeight.w500,
  );
  OutlineInputBorder vien(Color mau, [double day = 1]) => OutlineInputBorder(
    borderRadius: BorderRadius.circular(8),
    borderSide: BorderSide(color: mau, width: day),
  );
  return ThemeData(
    fontFamily: 'Roboto',
    scaffoldBackgroundColor: Colors.white,
    colorScheme: ColorScheme.fromSeed(seedColor: Mau.muc).copyWith(
      primary: Mau.muc,
      onPrimary: Colors.white,
      secondaryContainer: Mau.troi,
      onSecondaryContainer: Mau.muc,
      surface: Colors.white,
      onSurface: Mau.muc,
      onSurfaceVariant: Mau.mo,
      outline: const Color(0xFF7D939F),
      outlineVariant: Mau.vien,
      error: Mau.nguyCap,
    ),
    dividerTheme: const DividerThemeData(color: Mau.vien, space: 1),
    appBarTheme: const AppBarTheme(
      backgroundColor: Colors.white,
      foregroundColor: Mau.muc,
      elevation: 0,
      scrolledUnderElevation: 0,
    ),
    navigationBarTheme: const NavigationBarThemeData(
      backgroundColor: Colors.white,
      height: 68,
    ),
    navigationRailTheme: const NavigationRailThemeData(
      backgroundColor: Colors.white,
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        shape: bo,
        textStyle: chuNut,
        minimumSize: const Size(64, 48),
      ),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        shape: bo,
        textStyle: chuNut,
        minimumSize: const Size(64, 44),
      ),
    ),
    textButtonTheme: TextButtonThemeData(
      style: TextButton.styleFrom(shape: bo, textStyle: chuNut),
    ),
    inputDecorationTheme: InputDecorationTheme(
      border: vien(const Color(0xFF7D939F)),
      enabledBorder: vien(const Color(0xFF7D939F)),
      focusedBorder: vien(Mau.muc, 2),
    ),
    snackBarTheme: SnackBarThemeData(
      behavior: SnackBarBehavior.floating,
      backgroundColor: Mau.muc,
      contentTextStyle: const TextStyle(
        fontFamily: 'Roboto',
        fontSize: 15,
        height: 1.35,
        color: Colors.white,
      ),
      shape: bo,
    ),
    dialogTheme: DialogThemeData(
      backgroundColor: Colors.white,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
    ),
  );
}
