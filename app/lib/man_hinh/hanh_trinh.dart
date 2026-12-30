import 'dart:ui' show PathMetric;

import 'package:flutter/material.dart';

import '../dieu_khien.dart';
import '../mo_hinh.dart';
import 'giao_dien.dart';

const _moTa = {
  'IDLE': 'Đang ở mặt đất, sẵn sàng nhận lệnh.',
  'TAKEOFF': 'Đang lên độ cao bay.',
  'PATROL': 'Đang bay theo lộ trình.',
  'AVOID': 'Đang vòng tránh vật cản phía trước.',
  'MANUAL': 'Đang nhận lệnh lái từ trạm điều khiển.',
  'RTL': 'Đang bay về nơi cất cánh.',
  'LAND': 'Đang hạ xuống mặt đất.',
  'EMERGENCY': 'Động cơ đã tắt, hãy kiểm tra UAV.',
};

/// Vị trí UAV trên hình, tính theo bề ngang 0..1. Mỗi chặng rộng một phần tư,
/// thẳng hàng với nút lệnh bên dưới.
double _viTri(DuLieuBay? d) => switch (d?.trangThai) {
  'TAKEOFF' => 0.16,
  // Có số điểm lộ trình thì UAV nhích dần theo số điểm đã qua.
  'PATROL' || 'AVOID' when (d!.soDiem ?? 0) > 0 =>
    0.27 + 0.21 * ((d.diemDaQua ?? 0) / d.soDiem!).clamp(0.0, 1.0),
  'PATROL' || 'AVOID' || 'MANUAL' => 0.375,
  'RTL' => 0.625,
  'LAND' => 0.84,
  'EMERGENCY' => 0.93,
  _ => 0.07,
};

/// Trạng thái hiện tại, kèm mặt cắt chuyến bay từ lúc cất cánh tới lúc hạ cánh.
class HanhTrinh extends StatelessWidget {
  final DieuKhien dk;
  final double chieuCao;
  const HanhTrinh(this.dk, {this.chieuCao = 76, super.key});

  String _giaiThich(DuLieuBay? d) {
    if (d == null) return 'Đang chờ UAV gửi số liệu đầu tiên.';
    if (!dk.raLenhDuoc) {
      return 'Số liệu cũ, nhận lúc ${gioPhutGiay(d.thoiGian)}.';
    }
    if (d.trangThai == 'PATROL' && (d.soDiem ?? 0) > 0) {
      final toi = ((d.diemDaQua ?? 0) + 1).clamp(1, d.soDiem!);
      return 'Đang bay tới điểm $toi trong ${d.soDiem} điểm.';
    }
    return _moTa[d.trangThai] ?? '';
  }

  @override
  Widget build(BuildContext context) {
    final d = dk.moiNhat;
    final khanCap = d?.trangThai == 'EMERGENCY';
    final mau = khanCap
        ? Mau.nguyCap
        : dk.raLenhDuoc && d != null
        ? Mau.duongBay
        : Mau.mo;
    return Material(
      color: Mau.troi,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 12, 16, 4),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  d?.tenHienThi ?? 'Chưa có dữ liệu',
                  style: chuSo(30, mau: khanCap ? Mau.nguyCap : Mau.muc),
                ),
                Text(
                  _giaiThich(d),
                  style: const TextStyle(fontSize: 14, color: Mau.mo),
                ),
              ],
            ),
          ),
          DuongBay(viTri: _viTri(d), mau: mau, chieuCao: chieuCao),
        ],
      ),
    );
  }
}

/// Đường bay nhìn ngang. Đoạn đã bay nét liền, đoạn chưa bay nét đứt.
class DuongBay extends StatelessWidget {
  final double viTri, chieuCao;

  /// Có giá trị thì UAV bay từ đây tới [viTri] khi hình vừa hiện.
  final double? tu;
  final Color mau;
  final Duration thoiGian;
  const DuongBay({
    required this.viTri,
    this.tu,
    this.mau = Mau.duongBay,
    this.chieuCao = 76,
    this.thoiGian = const Duration(milliseconds: 600),
    super.key,
  });

  @override
  Widget build(BuildContext context) => ExcludeSemantics(
    child: TweenAnimationBuilder<double>(
      tween: Tween(begin: tu ?? viTri, end: viTri),
      // Về trạng thái chờ là bắt đầu chuyến mới, không cho UAV bay lùi cả đường.
      duration: MediaQuery.disableAnimationsOf(context) || viTri < 0.1
          ? Duration.zero
          : thoiGian,
      curve: Curves.easeInOutCubic,
      builder: (_, x, _) => CustomPaint(
        size: Size(double.infinity, chieuCao),
        painter: _VeDuongBay(x, mau),
      ),
    ),
  );
}

class _VeDuongBay extends CustomPainter {
  final double x;
  final Color mau;
  _VeDuongBay(this.x, this.mau);

  /// Hoành độ dọc đường bay luôn tăng nên tìm bằng cách chia đôi.
  double _quangDuong(PathMetric m, double dich) {
    var a = 0.0, b = m.length;
    for (var i = 0; i < 24; i++) {
      final g = (a + b) / 2;
      if (m.getTangentForOffset(g)!.position.dx < dich) {
        a = g;
      } else {
        b = g;
      }
    }
    return a;
  }

  @override
  void paint(Canvas canvas, Size s) {
    // Hình càng cao thì UAV vẽ càng to.
    final co = (s.height / 80).clamp(1.0, 2.4);
    final matDat = s.height - 10, dinh = 16.0 * co;
    canvas.drawRect(
      Rect.fromLTRB(0, matDat, s.width, s.height),
      Paint()..color = Mau.dat,
    );
    // Chừa lề bằng lề của hàng nút để từng chặng thẳng hàng với nút.
    canvas.translate(16, 0);
    final w = s.width - 32;
    final bai = Paint()
      ..color = Mau.muc
      ..strokeWidth = 3
      ..strokeCap = StrokeCap.round;
    for (final g in [0.07, 0.93]) {
      canvas.drawLine(
        Offset(w * g - 13 * co, matDat + 1),
        Offset(w * g + 13 * co, matDat + 1),
        bai,
      );
    }

    final duong = Path()
      ..moveTo(w * 0.07, matDat - 5 * co)
      ..cubicTo(w * 0.15, matDat - 5 * co, w * 0.15, dinh, w * 0.24, dinh)
      ..lineTo(w * 0.76, dinh)
      ..cubicTo(
        w * 0.85,
        dinh,
        w * 0.85,
        matDat - 5 * co,
        w * 0.93,
        matDat - 5 * co,
      );
    final m = duong.computeMetrics().first;
    final daBay = _quangDuong(m, w * x);
    final net = Paint()
      ..style = PaintingStyle.stroke
      ..strokeCap = StrokeCap.round;
    for (var i = daBay + 6; i < m.length; i += 9) {
      canvas.drawPath(
        m.extractPath(i, i + 4),
        net
          ..color = const Color(0xFF7D939F)
          ..strokeWidth = 2,
      );
    }
    canvas.drawPath(
      m.extractPath(0, daBay),
      net
        ..color = mau
        ..strokeWidth = 3,
    );
    veUav(canvas, m.getTangentForOffset(daBay)!.position, mau, co);
  }

  @override
  bool shouldRepaint(_VeDuongBay cu) => cu.x != x || cu.mau != mau;
}

/// UAV bốn cánh nhìn từ phía trước.
void veUav(Canvas canvas, Offset o, Color mau, [double co = 1]) {
  canvas.save();
  canvas.translate(o.dx, o.dy);
  canvas.scale(co);
  Paint net(Color m, double day) => Paint()
    ..color = m
    ..strokeWidth = day
    ..strokeCap = StrokeCap.round;
  void hinh(Color m, double them) {
    canvas.drawLine(
      const Offset(-14, -2),
      const Offset(14, -2),
      net(m, 3 + them),
    );
    for (final d in [-14.0, 14.0]) {
      canvas.drawLine(Offset(d, -2), Offset(d, -7), net(m, 2.5 + them));
      canvas.drawLine(Offset(d - 7, -8), Offset(d + 7, -8), net(m, 2.5 + them));
    }
    canvas.drawRRect(
      RRect.fromRectAndRadius(
        Rect.fromCenter(
          center: Offset.zero,
          width: 15 + them,
          height: 10 + them,
        ),
        const Radius.circular(4),
      ),
      Paint()..color = m,
    );
  }

  hinh(Mau.troi, 4); // Viền cùng màu trời để tách UAV khỏi đường bay.
  hinh(mau, 0);
  canvas.drawCircle(const Offset(0, 1), 2, Paint()..color = Colors.white);
  canvas.restore();
}

/// Bốn lệnh bay, mỗi nút nằm dưới chặng tương ứng của [HanhTrinh].
class HangLenh extends StatelessWidget {
  final DieuKhien dk;
  final void Function(String loai, String ten) khiChon;
  const HangLenh(this.dk, this.khiChon, {super.key});

  /// Lệnh thường dùng tiếp theo được tô đậm.
  static String? _nenLam(DuLieuBay? d) => switch (d?.trangThai) {
    'IDLE' => 'TAKEOFF',
    'TAKEOFF' || 'PATROL' || 'AVOID' => 'RTL',
    'MANUAL' => (d!.soDiem ?? 0) > (d.diemDaQua ?? 0) ? 'START_PATROL' : 'RTL',
    _ => null,
  };

  @override
  Widget build(BuildContext context) {
    final d = dk.moiNhat;
    final o = d?.trangThai;
    final nenLam = _nenLam(d);
    Widget nut(String chu, IconData hinh, String loai) {
      // Những lệnh UAV chắc chắn từ chối: cất cánh khi đang bay, và ngược lại.
      final hopLe =
          o == null ||
          (o != 'EMERGENCY' && (o == 'IDLE') == (loai == 'TAKEOFF'));
      final bam = dk.raLenhDuoc && hopLe ? () => khiChon(loai, chu) : null;
      final than = Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(hinh, size: 24),
          const SizedBox(height: 4),
          FittedBox(fit: BoxFit.scaleDown, child: Text(chu, maxLines: 1)),
        ],
      );
      final kieu = ButtonStyle(
        padding: const WidgetStatePropertyAll(
          EdgeInsets.symmetric(horizontal: 4, vertical: 10),
        ),
        minimumSize: const WidgetStatePropertyAll(Size(0, 68)),
        textStyle: WidgetStatePropertyAll(
          Theme.of(context).textTheme.labelLarge?.copyWith(fontSize: 14),
        ),
      );
      return Expanded(
        child: loai == nenLam
            ? FilledButton(onPressed: bam, style: kieu, child: than)
            : OutlinedButton(onPressed: bam, style: kieu, child: than),
      );
    }

    return Row(
      spacing: 8,
      children: [
        nut('Cất cánh', Icons.flight_takeoff, 'TAKEOFF'),
        nut('Tuần tra', Icons.route, 'START_PATROL'),
        nut('Quay về', Icons.home_outlined, 'RTL'),
        nut('Hạ cánh', Icons.flight_land, 'LAND'),
      ],
    );
  }
}

/// Nút dừng khẩn cấp. Khi UAV đã dừng thì đổi thành nút xác nhận an toàn.
class NutKhanCap extends StatefulWidget {
  final DieuKhien dk;
  final void Function(String loai, String ten) khiChon;

  /// Điện thoại phải giữ nút, tránh chạm nhầm làm UAV tắt động cơ giữa trời.
  final bool phaiGiu;
  const NutKhanCap(this.dk, this.khiChon, {this.phaiGiu = false, super.key});
  @override
  State<NutKhanCap> createState() => _NutKhanCapState();
}

class _NutKhanCapState extends State<NutKhanCap>
    with SingleTickerProviderStateMixin {
  // Khớp với thời gian nhận ra thao tác giữ của Flutter (0,5 giây).
  late final _giu = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 500),
    reverseDuration: const Duration(milliseconds: 150),
  );

  @override
  void dispose() {
    _giu.dispose();
    super.dispose();
  }

  void _dung() => widget.khiChon('ESTOP', 'Dừng khẩn cấp');

  @override
  Widget build(BuildContext context) {
    final dk = widget.dk;
    if (dk.moiNhat?.trangThai == 'EMERGENCY') {
      return FilledButton.icon(
        onPressed: dk.raLenhDuoc
            ? () => widget.khiChon('RESET', 'Xác nhận an toàn')
            : null,
        style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(56)),
        icon: const Icon(Icons.verified_user_outlined),
        label: const Text('Xác nhận an toàn'),
      );
    }
    final duoc = dk.noiMayChu;
    final nut = FilledButton.icon(
      onPressed: duoc ? (widget.phaiGiu ? () {} : _dung) : null,
      onLongPress: duoc && widget.phaiGiu ? _dung : null,
      style: FilledButton.styleFrom(
        minimumSize: const Size.fromHeight(56),
        backgroundColor: Mau.nguyCap,
        foregroundColor: Colors.white,
        textStyle: const TextStyle(
          fontFamily: 'Roboto',
          fontSize: 16,
          fontWeight: FontWeight.w700,
        ),
      ),
      icon: const Icon(Icons.dangerous_outlined),
      label: Text(widget.phaiGiu ? 'Giữ để dừng khẩn cấp' : 'Dừng khẩn cấp'),
    );
    if (!widget.phaiGiu || !duoc) return nut;
    // Vệt tối chạy đầy nút cho biết phải giữ thêm bao lâu.
    return Listener(
      onPointerDown: (_) => _giu.forward(from: 0),
      onPointerUp: (_) => _giu.reverse(),
      onPointerCancel: (_) => _giu.reverse(),
      child: Stack(
        children: [
          nut,
          Positioned.fill(
            child: IgnorePointer(
              child: ClipRRect(
                borderRadius: BorderRadius.circular(8),
                child: AnimatedBuilder(
                  animation: _giu,
                  builder: (_, _) => FractionallySizedBox(
                    alignment: Alignment.centerLeft,
                    widthFactor: _giu.value,
                    child: const ColoredBox(color: Color(0x59000000)),
                  ),
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }
}
