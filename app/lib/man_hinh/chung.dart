import 'dart:async';

import 'package:flutter/material.dart';

import '../dieu_khien.dart';
import '../mo_hinh.dart';
import 'dang_nhap.dart';

Color mauMucDo(String m) => switch (m) {
  'critical' => const Color(0xFFB3261E),
  'warning' => const Color(0xFFB26A00),
  _ => const Color(0xFF1F4E79),
};

/// Màn hình cũ bị hủy sẽ tự đóng luồng dữ liệu và camera.
void veDangNhap(BuildContext context, [String? loi]) =>
    Navigator.pushAndRemoveUntil(
      context,
      MaterialPageRoute<void>(builder: (_) => ManDangNhap(loi: loi)),
      (_) => false,
    );

/// Hiện phản hồi lệnh và cảnh báo mới ở cuối màn hình, hết phiên thì về màn đăng nhập.
mixin NgheThongBao<T extends StatefulWidget> on State<T> {
  DieuKhien get dk;
  final List<StreamSubscription<Object>> _nghe = [];

  @override
  void initState() {
    super.initState();
    _nghe.add(dk.thongBao.listen((s) => _hien(s)));
    _nghe.add(
      dk.canhBaoMoi.listen(
        (c) => _hien('${c.tieuDe}. ${c.noiDung}', mauMucDo(c.mucDo)),
      ),
    );
    dk.addListener(_xemPhien);
  }

  void _xemPhien() {
    if (!dk.hetPhien || !mounted) return;
    dk.removeListener(_xemPhien);
    if (dk.banGhi.isEmpty) {
      veDangNhap(context, 'Phiên đăng nhập đã hết hạn');
    } else {
      // Thoát thì mất bản ghi bay, nên để người dùng xuất trước.
      _hien('Phiên đăng nhập đã hết hạn. Hãy xuất CSV rồi bấm Đăng xuất.');
    }
  }

  void _hien(String s, [Color? mau]) {
    if (!mounted) return;
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(s), backgroundColor: mau));
  }

  @override
  void dispose() {
    for (final n in _nghe) {
      n.cancel();
    }
    dk.removeListener(_xemPhien);
    super.dispose();
  }
}

class NhanKetNoi extends StatelessWidget {
  final DieuKhien dk;
  const NhanKetNoi(this.dk, {super.key});

  @override
  Widget build(BuildContext context) {
    final (chu, mau) = dk.hetPhien
        ? ('Phiên đã hết hạn', const Color(0xFFB3261E))
        : !dk.noiMayChu
        ? ('Mất kết nối máy chủ', const Color(0xFFB3261E))
        : !dk.uavTrucTuyen
        ? ('UAV ngoại tuyến', const Color(0xFFB26A00))
        : ('UAV trực tuyến', const Color(0xFF2E7D32));
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Icon(Icons.circle, size: 12, color: mau),
        const SizedBox(width: 6),
        Text(chu),
      ],
    );
  }
}

class NutDangXuat extends StatefulWidget {
  final DieuKhien dk;

  /// Việc phải làm xong trước khi thoát, ví dụ dừng lái tay.
  final Future<void> Function()? truocKhiThoat;
  const NutDangXuat(this.dk, {this.truocKhiThoat, super.key});
  @override
  State<NutDangXuat> createState() => _NutDangXuatState();
}

class _NutDangXuatState extends State<NutDangXuat> {
  bool _dangThoat = false;

  Future<void> _thoat() async {
    setState(() => _dangThoat = true);
    await widget.truocKhiThoat?.call();
    await widget.dk.ketNoi.dangXuat();
    if (!mounted) return;
    veDangNhap(context);
  }

  @override
  Widget build(BuildContext context) => IconButton(
    tooltip: 'Đăng xuất',
    onPressed: _dangThoat ? null : _thoat,
    icon: const Icon(Icons.logout),
  );
}

class OSoLieu extends StatelessWidget {
  final String ten, giaTri;
  final Color? mau;
  const OSoLieu(this.ten, this.giaTri, {this.mau, super.key});

  @override
  Widget build(BuildContext context) => Card(
    child: Padding(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          Text(
            ten,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: Theme.of(context).textTheme.bodySmall,
          ),
          FittedBox(
            fit: BoxFit.scaleDown,
            child: Text(
              giaTri,
              style: Theme.of(context).textTheme.titleLarge
                  ?.copyWith(color: mau),
            ),
          ),
        ],
      ),
    ),
  );
}

List<Widget> cacOSoLieu(DuLieuBay? d) => [
  OSoLieu(
    'Pin',
    d == null ? '--' : '${d.pin.round()}%',
    mau: d != null && d.pin < 20 ? mauMucDo('critical') : null,
  ),
  OSoLieu('Độ cao', d == null ? '--' : '${d.doCao.toStringAsFixed(1)} m'),
  OSoLieu('Tốc độ', d == null ? '--' : '${d.tocDo.toStringAsFixed(1)} m/s'),
  OSoLieu(
    'Vật cản',
    d == null ? '--' : '${d.khoangCach.round()} cm',
    mau: d != null && d.khoangCach < 80 ? mauMucDo('critical') : null,
  ),
];

class DsCanhBao extends StatelessWidget {
  final DieuKhien dk;
  const DsCanhBao(this.dk, {super.key});

  void _xemAnh(BuildContext context, CanhBao c) => showDialog<void>(
    context: context,
    builder: (context) => AlertDialog(
      title: Text(c.tieuDe),
      content: SizedBox(
        width: 640,
        child: AspectRatio(
          aspectRatio: 4 / 3,
          child: Image.network(
            dk.ketNoi.anhCanhBao(c.id),
            headers: dk.ketNoi.dauXacThuc,
            errorBuilder: (_, _, _) =>
                const Center(child: Text('Không tải được ảnh')),
          ),
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(context),
          child: const Text('Đóng'),
        ),
      ],
    ),
  );

  @override
  Widget build(BuildContext context) {
    if (dk.canhBao.isEmpty) {
      return const Center(child: Text('Chưa có cảnh báo nào'));
    }
    return ListView.separated(
      itemCount: dk.canhBao.length,
      separatorBuilder: (_, _) => const Divider(height: 1),
      itemBuilder: (_, i) {
        final c = dk.canhBao[i];
        return ListTile(
          leading: Icon(
            c.loai == 'INTRUDER' ? Icons.person_search : Icons.warning_amber,
            color: mauMucDo(c.mucDo),
          ),
          title: Text(
            c.tieuDe,
            style: TextStyle(
              fontWeight: c.daXem ? FontWeight.normal : FontWeight.bold,
            ),
          ),
          subtitle: Text(
            '${c.noiDung}${c.coAnh ? ' (chạm để xem ảnh)' : ''}\n${gioPhutGiay(c.thoiGian)} · '
            '${c.lat.toStringAsFixed(5)}, ${c.lon.toStringAsFixed(5)}',
          ),
          isThreeLine: true,
          onTap: c.coAnh ? () => _xemAnh(context, c) : null,
          trailing: c.daXem
              ? const Text('Đã xem')
              : TextButton(
                  onPressed: () => dk.xacNhan(c),
                  child: const Text('Xác nhận'),
                ),
        );
      },
    );
  }
}
