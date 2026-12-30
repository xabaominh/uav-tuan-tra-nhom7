import 'dart:math';

import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../dieu_khien.dart';
import '../ket_noi.dart';
import 'dien_thoai.dart';
import 'giao_dien.dart';
import 'hanh_trinh.dart';
import 'may_tinh.dart';

bool get laMayTinh => switch (defaultTargetPlatform) {
  TargetPlatform.windows ||
  TargetPlatform.linux ||
  TargetPlatform.macOS => true,
  _ => false,
};

class ManDangNhap extends StatefulWidget {
  final String? loi; // lý do phải đăng nhập lại
  const ManDangNhap({this.loi, super.key});
  @override
  State<ManDangNhap> createState() => _ManDangNhapState();
}

class _ManDangNhapState extends State<ManDangNhap> {
  // Máy ảo Android gọi máy tính chủ qua 10.0.2.2. Điện thoại thật phải nhập IP của máy chủ.
  final _diaChi = TextEditingController(
    text: laMayTinh ? 'http://localhost:8000' : 'http://10.0.2.2:8000',
  );
  final _ten = TextEditingController();
  final _matKhau = TextEditingController();
  bool _dangGui = false;
  bool _hienMatKhau = false;
  late String? _loi = widget.loi;

  @override
  void initState() {
    super.initState();
    SharedPreferences.getInstance().then((p) {
      final cu = p.getString('dia_chi');
      if (cu != null && mounted) _diaChi.text = cu;
    });
  }

  @override
  void dispose() {
    _diaChi.dispose();
    _ten.dispose();
    _matKhau.dispose();
    super.dispose();
  }

  Future<void> _dangNhap() async {
    if (_dangGui) return;
    setState(() {
      _dangGui = true;
      _loi = null;
    });
    final dk = DieuKhien(KetNoi(_diaChi.text));
    try {
      await dk.ketNoi.dangNhap(_ten.text.trim(), _matKhau.text);
      await dk.batDau();
      (await SharedPreferences.getInstance()).setString(
        'dia_chi',
        dk.ketNoi.diaChi,
      );
      if (!mounted) return dk.dispose();
      Navigator.pushReplacement(
        context,
        MaterialPageRoute(
          builder: (_) => laMayTinh ? ManMayTinh(dk) : ManDienThoai(dk),
        ),
      );
    } catch (e) {
      dk.dispose();
      if (!mounted) return;
      setState(() {
        _dangGui = false;
        _loi = e is LoiApi ? e.noiDung : 'Máy chủ trả về dữ liệu không đúng';
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final co = MediaQuery.sizeOf(context);
    final haiCot = co.width >= 800;
    return Scaffold(
      backgroundColor: Colors.white,
      body: haiCot
          ? Row(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Expanded(child: _bauTroi(co.height * 0.4)),
                SizedBox(
                  width: max(400, co.width * 0.36),
                  child: SafeArea(
                    child: Center(
                      child: SingleChildScrollView(
                        padding: const EdgeInsets.all(40),
                        child: _bieuMau(),
                      ),
                    ),
                  ),
                ),
              ],
            )
          : SingleChildScrollView(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  SizedBox(
                    height: max(220, co.height * 0.37),
                    child: _bauTroi(co.height * 0.15),
                  ),
                  SafeArea(
                    top: false,
                    child: Center(
                      child: ConstrainedBox(
                        constraints: const BoxConstraints(maxWidth: 460),
                        child: Padding(
                          padding: const EdgeInsets.all(24),
                          child: _bieuMau(),
                        ),
                      ),
                    ),
                  ),
                ],
              ),
            ),
    );
  }

  /// Tên phần mềm trên nền trời, UAV cất cánh một lần khi màn hình vừa mở.
  Widget _bauTroi(double cao) => ColoredBox(
    color: Mau.troi,
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Expanded(
          child: SafeArea(
            bottom: false,
            child: Padding(
              padding: const EdgeInsets.all(24),
              child: Align(
                alignment: Alignment.topLeft,
                child: FittedBox(
                  fit: BoxFit.scaleDown,
                  alignment: Alignment.topLeft,
                  child: Text(
                    laMayTinh
                        ? 'Trạm điều khiển\nUAV tuần tra'
                        : 'UAV tuần tra',
                    style: chuSo(laMayTinh ? 56 : 44),
                  ),
                ),
              ),
            ),
          ),
        ),
        DuongBay(
          tu: 0.07,
          viTri: 0.5,
          chieuCao: cao,
          thoiGian: const Duration(milliseconds: 1800),
        ),
      ],
    ),
  );

  Widget _bieuMau() => AutofillGroup(
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        TextField(
          controller: _diaChi,
          keyboardType: TextInputType.url,
          textInputAction: TextInputAction.next,
          autocorrect: false,
          decoration: const InputDecoration(labelText: 'Địa chỉ máy chủ'),
        ),
        const SizedBox(height: 16),
        TextField(
          controller: _ten,
          textInputAction: TextInputAction.next,
          autocorrect: false,
          autofillHints: const [AutofillHints.username],
          decoration: const InputDecoration(labelText: 'Tài khoản'),
        ),
        const SizedBox(height: 16),
        TextField(
          controller: _matKhau,
          obscureText: !_hienMatKhau,
          autofillHints: const [AutofillHints.password],
          onSubmitted: (_) => _dangNhap(),
          decoration: InputDecoration(
            labelText: 'Mật khẩu',
            suffixIcon: IconButton(
              tooltip: _hienMatKhau ? 'Ẩn mật khẩu' : 'Hiện mật khẩu',
              onPressed: () => setState(() => _hienMatKhau = !_hienMatKhau),
              icon: Icon(
                _hienMatKhau
                    ? Icons.visibility_off_outlined
                    : Icons.visibility_outlined,
              ),
            ),
          ),
        ),
        if (_loi != null)
          Padding(
            padding: const EdgeInsets.only(top: 16),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Icon(Icons.error_outline, size: 20, color: Mau.nguyCap),
                const SizedBox(width: 8),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        _loi!,
                        style: const TextStyle(
                          fontSize: 14,
                          height: 1.4,
                          color: Mau.nguyCap,
                        ),
                      ),
                      if (_loi!.startsWith('Không kết nối được'))
                        Text(
                          laMayTinh
                              ? 'Kiểm tra máy chủ đã chạy chưa và địa chỉ đã đúng chưa.'
                              : 'Nhập IP của máy tính chạy máy chủ, ví dụ '
                                    'http://192.168.1.5:8000. Điện thoại phải cùng WiFi.',
                          style: chuPhu,
                        ),
                    ],
                  ),
                ),
              ],
            ),
          ),
        const SizedBox(height: 24),
        FilledButton(
          onPressed: _dangGui ? null : _dangNhap,
          style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(52)),
          child: Text(_dangGui ? 'Đang kết nối...' : 'Đăng nhập'),
        ),
      ],
    ),
  );
}
