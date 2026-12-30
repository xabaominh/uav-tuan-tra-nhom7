import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../dieu_khien.dart';
import '../ket_noi.dart';
import 'dien_thoai.dart';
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
  Widget build(BuildContext context) => Scaffold(
    body: SafeArea(
      child: Center(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(24),
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 380),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(
                  laMayTinh ? 'Trạm điều khiển UAV' : 'UAV tuần tra',
                  style: Theme.of(context).textTheme.headlineMedium,
                ),
                const SizedBox(height: 24),
                TextField(
                  controller: _diaChi,
                  keyboardType: TextInputType.url,
                  decoration: const InputDecoration(
                    labelText: 'Địa chỉ máy chủ',
                    border: OutlineInputBorder(),
                  ),
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: _ten,
                  decoration: const InputDecoration(
                    labelText: 'Tài khoản',
                    border: OutlineInputBorder(),
                  ),
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: _matKhau,
                  obscureText: true,
                  onSubmitted: (_) => _dangNhap(),
                  decoration: const InputDecoration(
                    labelText: 'Mật khẩu',
                    border: OutlineInputBorder(),
                  ),
                ),
                if (_loi != null)
                  Padding(
                    padding: const EdgeInsets.only(top: 12),
                    child: Text(
                      _loi!,
                      style: TextStyle(
                        color: Theme.of(context).colorScheme.error,
                      ),
                    ),
                  ),
                const SizedBox(height: 16),
                FilledButton(
                  onPressed: _dangGui ? null : _dangNhap,
                  child: Text(_dangGui ? 'Đang kết nối...' : 'Đăng nhập'),
                ),
              ],
            ),
          ),
        ),
      ),
    ),
  );
}
