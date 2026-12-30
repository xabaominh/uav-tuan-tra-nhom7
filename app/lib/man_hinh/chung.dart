import 'dart:async';

import 'package:flutter/material.dart';

import '../dieu_khien.dart';
import '../mo_hinh.dart';
import 'dang_nhap.dart';
import 'giao_dien.dart';

Color mauMucDo(String m) => switch (m) {
  'critical' => Mau.nguyCap,
  'warning' => Mau.canhBao,
  _ => Mau.mo,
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

  /// Bề ngang thông báo. Để null thì rộng gần bằng màn hình.
  double? get rongThongBao => null;

  /// Việc làm khi bấm "Xem" trên cảnh báo mới. Để null thì không có nút.
  VoidCallback? get xemCanhBao => null;

  final List<StreamSubscription<Object>> _nghe = [];

  @override
  void initState() {
    super.initState();
    _nghe.add(dk.thongBao.listen((s) => _hien(s)));
    _nghe.add(dk.canhBaoMoi.listen(_hienCanhBao));
    dk.addListener(_xemPhien);
  }

  void _hienCanhBao(CanhBao c) => _hien(
    '${c.tieuDe}. ${c.noiDung}',
    mau: mauMucDo(c.mucDo),
    hinh: hinhCanhBao(c.loai),
    nut: xemCanhBao == null
        ? null
        : SnackBarAction(
            label: 'Xem',
            textColor: Colors.white,
            onPressed: () => xemCanhBao?.call(),
          ),
  );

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

  void _hien(String s, {Color? mau, IconData? hinh, SnackBarAction? nut}) {
    if (!mounted) return;
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(
        SnackBar(
          behavior: SnackBarBehavior.floating,
          width: rongThongBao,
          backgroundColor: mau,
          persist: false,
          action: nut,
          content: Row(
            children: [
              if (hinh != null) ...[
                Icon(hinh, color: Colors.white),
                const SizedBox(width: 12),
              ],
              Expanded(child: Text(s)),
            ],
          ),
        ),
      );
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

/// Màu nền thanh trên cùng: có sự cố kết nối thì cả thanh đổi màu.
Color? mauKetNoi(DieuKhien dk) => dk.hetPhien || !dk.noiMayChu
    ? Mau.nguyCap
    : !dk.uavTrucTuyen
    ? Mau.canhBao
    : null;

class NhanKetNoi extends StatelessWidget {
  final DieuKhien dk;
  const NhanKetNoi(this.dk, {super.key});

  @override
  Widget build(BuildContext context) {
    final (chu, hinh) = dk.hetPhien
        ? ('Phiên đã hết hạn', Icons.lock_clock)
        : !dk.noiMayChu
        ? ('Mất kết nối máy chủ', Icons.cloud_off)
        : !dk.uavTrucTuyen
        ? ('UAV ngoại tuyến', Icons.wifi_off)
        : ('UAV trực tuyến', Icons.wifi);
    final suCo = mauKetNoi(dk) != null;
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Icon(hinh, size: 22, color: suCo ? Colors.white : Mau.tot),
        const SizedBox(width: 10),
        Flexible(
          child: Text(
            chu,
            overflow: TextOverflow.ellipsis,
            style: chuMuc.copyWith(
              fontSize: 17,
              color: suCo ? Colors.white : Mau.muc,
            ),
          ),
        ),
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

/// Một đại lượng đo được: cách đọc giá trị, đơn vị và ngưỡng nguy hiểm.
class DaiLuong {
  final String ten, donVi;
  final double Function(DuLieuBay) lay;
  final int soLe;

  /// Dưới ngưỡng này thì số chuyển đỏ.
  final double? nguong;

  /// Trục đứng của đồ thị cao ít nhất tới đây.
  final double dinh;
  const DaiLuong(
    this.ten,
    this.donVi,
    this.lay, {
    required this.dinh,
    this.soLe = 0,
    this.nguong,
  });

  bool xau(DuLieuBay d) => nguong != null && lay(d) < nguong!;
  String chu(DuLieuBay d) => lay(d).toStringAsFixed(soLe);
}

final cacDaiLuong = [
  DaiLuong('Pin', '%', (d) => d.pin, dinh: 100, nguong: 20),
  DaiLuong('Độ cao', 'm', (d) => d.doCao, dinh: 10, soLe: 1),
  DaiLuong('Tốc độ', 'm/s', (d) => d.tocDo, dinh: 5, soLe: 1),
  DaiLuong('Vật cản', 'cm', (d) => d.khoangCach, dinh: 400, nguong: 80),
];

/// Số đo mới nhất. Số xấu thì đỏ và có dấu cảnh báo, số cũ thì nhạt đi.
class SoDo extends StatelessWidget {
  final DaiLuong loai;
  final DieuKhien dk;
  const SoDo(this.loai, this.dk, {super.key});

  @override
  Widget build(BuildContext context) {
    final d = dk.moiNhat;
    final xau = d != null && dk.raLenhDuoc && loai.xau(d);
    final mau = xau
        ? Mau.nguyCap
        : dk.raLenhDuoc
        ? Mau.muc
        : Mau.mo;
    return MergeSemantics(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisSize: MainAxisSize.min,
        children: [
          Text(
            loai.ten,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: chuPhu,
          ),
          FittedBox(
            fit: BoxFit.scaleDown,
            alignment: Alignment.centerLeft,
            child: Row(
              children: [
                Text.rich(
                  TextSpan(
                    text: d == null ? '--' : loai.chu(d),
                    style: chuSo(26, mau: mau),
                    children: [
                      TextSpan(
                        text: ' ${loai.donVi}',
                        style: TextStyle(
                          fontFamily: 'Roboto',
                          fontSize: 14,
                          fontWeight: FontWeight.w400,
                          color: xau ? mau : Mau.mo,
                        ),
                      ),
                    ],
                  ),
                ),
                if (xau) ...[
                  const SizedBox(width: 4),
                  const Icon(Icons.warning, size: 16, color: Mau.nguyCap),
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }
}

IconData hinhCanhBao(String loai) => switch (loai) {
  'INTRUDER' => Icons.person_search,
  'LOW_BATTERY' => Icons.battery_alert,
  'LINK_LOST' => Icons.wifi_off,
  'GPS_LOST' => Icons.location_off,
  'GEOFENCE' => Icons.fence,
  'MISSION_DONE' => Icons.flag,
  'CRASH' || 'EMERGENCY' => Icons.dangerous,
  _ => Icons.warning_amber,
};

class DsCanhBao extends StatelessWidget {
  final DieuKhien dk;
  const DsCanhBao(this.dk, {super.key});

  Widget _anh(CanhBao c, BoxFit cach) => Image.network(
    dk.ketNoi.anhCanhBao(c.id),
    headers: dk.ketNoi.dauXacThuc,
    fit: cach,
    errorBuilder: (_, _, _) => const ColoredBox(
      color: Mau.troi,
      child: Center(
        child: Icon(
          Icons.broken_image_outlined,
          color: Mau.mo,
          semanticLabel: 'Không tải được ảnh',
        ),
      ),
    ),
  );

  void _xemAnh(BuildContext context, CanhBao c) => showDialog<void>(
    context: context,
    builder: (context) => Dialog(
      insetPadding: const EdgeInsets.all(16),
      clipBehavior: Clip.antiAlias,
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 800),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 8, 8, 8),
              child: Row(
                children: [
                  Expanded(
                    child: Text(
                      '${c.tieuDe} lúc ${gioHoacNgay(c.thoiGian)}',
                      style: chuMuc,
                    ),
                  ),
                  IconButton(
                    tooltip: 'Đóng',
                    onPressed: () => Navigator.pop(context),
                    icon: const Icon(Icons.close),
                  ),
                ],
              ),
            ),
            Flexible(
              child: AspectRatio(
                aspectRatio: 4 / 3,
                child: InteractiveViewer(
                  maxScale: 5,
                  child: _anh(c, BoxFit.contain),
                ),
              ),
            ),
          ],
        ),
      ),
    ),
  );

  Widget _muc(BuildContext context, CanhBao c) {
    final mau = c.daXem ? Mau.mo : mauMucDo(c.mucDo);
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 14, 16, 14),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Container(
            width: 36,
            height: 36,
            decoration: BoxDecoration(
              color: c.daXem ? Mau.troi : mau,
              shape: BoxShape.circle,
            ),
            child: Icon(
              hinhCanhBao(c.loai),
              size: 20,
              color: c.daXem ? Mau.mo : Colors.white,
            ),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Expanded(
                      child: Text(
                        c.tieuDe,
                        style: chuMuc.copyWith(
                          color: mau,
                          fontWeight: c.daXem
                              ? FontWeight.w500
                              : FontWeight.w700,
                        ),
                      ),
                    ),
                    const SizedBox(width: 8),
                    Text(gioHoacNgay(c.thoiGian), style: chuPhu),
                  ],
                ),
                const SizedBox(height: 2),
                Text(
                  c.noiDung,
                  style: TextStyle(
                    fontSize: 14,
                    height: 1.4,
                    color: c.daXem ? Mau.mo : Mau.muc,
                  ),
                ),
                Text(
                  '${c.lat.toStringAsFixed(5)}, ${c.lon.toStringAsFixed(5)}',
                  style: chuPhu,
                ),
                if (c.coAnh)
                  Padding(
                    padding: const EdgeInsets.only(top: 8),
                    child: Semantics(
                      button: true,
                      label: 'Phóng to ảnh chụp',
                      child: Material(
                        borderRadius: BorderRadius.circular(6),
                        clipBehavior: Clip.antiAlias,
                        child: SizedBox(
                          width: 148,
                          height: 111,
                          child: Stack(
                            fit: StackFit.expand,
                            children: [
                              _anh(c, BoxFit.cover),
                              Material(
                                type: MaterialType.transparency,
                                child: InkWell(
                                  onTap: () => _xemAnh(context, c),
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
                    ),
                  ),
                if (!c.daXem)
                  Padding(
                    padding: const EdgeInsets.only(top: 8),
                    child: OutlinedButton(
                      onPressed: () => dk.xacNhan(c),
                      child: const Text('Đánh dấu đã xem'),
                    ),
                  ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    if (dk.canhBao.isEmpty) {
      return const Center(
        child: Padding(
          padding: EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Text('Chưa có cảnh báo nào', style: chuMuc),
              SizedBox(height: 4),
              Text(
                'Khi UAV phát hiện người, vật cản hoặc pin yếu, cảnh báo sẽ hiện ở đây.',
                textAlign: TextAlign.center,
                style: chuPhu,
              ),
            ],
          ),
        ),
      );
    }
    return ListView.separated(
      itemCount: dk.canhBao.length,
      separatorBuilder: (_, _) => const Divider(),
      itemBuilder: (context, i) => _muc(context, dk.canhBao[i]),
    );
  }
}
