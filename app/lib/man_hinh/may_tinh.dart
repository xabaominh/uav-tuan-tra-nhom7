import 'dart:async';
import 'dart:convert';
import 'dart:math';

import 'package:file_selector/file_selector.dart';
import 'package:fl_chart/fl_chart.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../dieu_khien.dart';
import '../mo_hinh.dart';
import 'camera.dart';
import 'chung.dart';
import 'giao_dien.dart';
import 'hanh_trinh.dart';

/// Trạm điều khiển trên máy tính: đồ thị, lái tay bằng bàn phím, ghi nhật ký.
class ManMayTinh extends StatefulWidget {
  final DieuKhien dk;
  const ManMayTinh(this.dk, {super.key});
  @override
  State<ManMayTinh> createState() => _ManMayTinhState();
}

class _ManMayTinhState extends State<ManMayTinh> with NgheThongBao {
  @override
  DieuKhien get dk => widget.dk;

  @override
  double get rongThongBao => 460;

  final _focus = FocusNode();
  final Set<LogicalKeyboardKey> _phim = {};
  Timer? _nhip;
  bool _laiTay = false;
  bool _daVaoLaiTay = false;
  Future<void>? _dangGui;
  bool _vuaDung = true;

  static final _phimLai = {
    LogicalKeyboardKey.keyW,
    LogicalKeyboardKey.keyS,
    LogicalKeyboardKey.keyA,
    LogicalKeyboardKey.keyD,
    LogicalKeyboardKey.keyR,
    LogicalKeyboardKey.keyF,
    LogicalKeyboardKey.keyQ,
    LogicalKeyboardKey.keyE,
  };

  @override
  void initState() {
    super.initState();
    dk.khiLaiBiTuChoi = _tatLaiTay;
    dk.addListener(_theoDoiCheDo);
    // Mất tiêu điểm (chuyển cửa sổ, bấm chỗ khác) thì coi như nhả hết phím.
    _focus.addListener(() {
      if (!_focus.hasFocus) setState(_phim.clear);
    });
  }

  @override
  void dispose() {
    _nhip?.cancel();
    _focus.dispose();
    dk.removeListener(_theoDoiCheDo);
    dk.khiLaiBiTuChoi = null;
    super.dispose();
    dk.dispose();
  }

  double _truc(LogicalKeyboardKey cong, LogicalKeyboardKey tru) =>
      (_phim.contains(cong) ? 1.0 : 0.0) - (_phim.contains(tru) ? 1.0 : 0.0);

  void _tatLaiTay() {
    _nhip?.cancel();
    _phim.clear();
    if (mounted && _laiTay) setState(() => _laiTay = false);
  }

  /// UAV tự rời chế độ lái tay (pin yếu, khẩn cấp) thì thôi gửi lệnh lái,
  /// nếu không sẽ kéo UAV ra khỏi chế độ an toàn.
  void _theoDoiCheDo() {
    if (!_laiTay) return;
    if (dk.moiNhat?.trangThai == 'MANUAL') {
      _daVaoLaiTay = true;
    } else if (_daVaoLaiTay) {
      _tatLaiTay();
    }
  }

  void _doiLaiTay(bool bat) {
    _tatLaiTay();
    if (bat) {
      setState(() => _laiTay = true);
      _daVaoLaiTay = false;
      _focus.requestFocus();
      _vuaDung = false; // Gửi một lệnh 0 để UAV vào chế độ lái tay và đứng yên.
      _nhip = Timer.periodic(const Duration(milliseconds: 200), (_) => _gui());
    } else if (dk.moiNhat?.trangThai == 'MANUAL') {
      dk.laiTay({'forward': 0, 'right': 0, 'up': 0, 'yaw': 0});
    }
  }

  /// Chờ lệnh đứng yên đi xong, vì thoát rồi thì không gửi được nữa.
  Future<void> _dungLaiTay() async {
    _tatLaiTay();
    await _dangGui;
    if (dk.moiNhat?.trangThai == 'MANUAL') {
      await dk.laiTay({'forward': 0, 'right': 0, 'up': 0, 'yaw': 0});
    }
  }

  Future<void> _gui() async {
    if (_dangGui != null) return;
    final h = {
      'forward': _truc(LogicalKeyboardKey.keyW, LogicalKeyboardKey.keyS),
      'right': _truc(LogicalKeyboardKey.keyD, LogicalKeyboardKey.keyA),
      'up': _truc(LogicalKeyboardKey.keyR, LogicalKeyboardKey.keyF),
      'yaw': _truc(LogicalKeyboardKey.keyE, LogicalKeyboardKey.keyQ),
    };
    final dung = h.values.every((v) => v == 0);
    if (dung && _vuaDung) return;
    final gui = dk.laiTay(h);
    _dangGui = gui;
    final duoc = await gui;
    _dangGui = null;
    if (duoc) {
      _vuaDung = dung;
    } else {
      _tatLaiTay();
    }
  }

  KeyEventResult _nhanPhim(FocusNode _, KeyEvent e) {
    if (!_laiTay || !_phimLai.contains(e.logicalKey)) {
      return KeyEventResult.ignored;
    }
    setState(() {
      if (e is KeyUpEvent) {
        _phim.remove(e.logicalKey);
      } else {
        _phim.add(e.logicalKey);
      }
    });
    return KeyEventResult.handled;
  }

  /// Chọn chế độ bay khác thì tắt lái tay, nếu không lệnh lái sẽ đè lên.
  Future<void> _lenh(String loai, String ten) async {
    _tatLaiTay();
    // Chờ lệnh lái cuối đi xong, tránh nó tới sau và đè lên lệnh này.
    // Dừng khẩn cấp thì gửi ngay vì UAV sẽ từ chối mọi lệnh lái sau đó.
    if (loai != 'ESTOP') await _dangGui;
    await dk.lenh(loai, ten);
  }

  Future<void> _xuatCsv() async {
    final ds = List.of(dk.banGhi);
    final t = DateTime.now();
    final ten =
        'nhat_ky_uav_${t.year}${haiSo(t.month)}${haiSo(t.day)}_${haiSo(t.hour)}${haiSo(t.minute)}.csv';
    final noi = await getSaveLocation(suggestedName: ten);
    if (noi == null) return;
    String kq;
    try {
      await XFile.fromData(
        utf8.encode(taoCsv(ds)),
        mimeType: 'text/csv',
        name: ten,
      ).saveTo(noi.path);
      kq = 'Đã lưu ${ds.length} dòng vào ${noi.path}';
    } catch (_) {
      kq = 'Không ghi được tệp ${noi.path}';
    }
    if (mounted) {
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(kq)));
    }
  }

  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: dk,
    builder: (context, _) {
      final nenThanh = mauKetNoi(dk);
      return Focus(
        focusNode: _focus,
        autofocus: true,
        onKeyEvent: _nhanPhim,
        child: Scaffold(
          appBar: AppBar(
            toolbarHeight: 52,
            backgroundColor: nenThanh,
            foregroundColor: nenThanh == null ? null : Colors.white,
            shape: const Border(bottom: BorderSide(color: Mau.vien)),
            title: NhanKetNoi(dk),
            actions: [
              Center(
                child: Text(
                  dk.uav ?? '',
                  style: TextStyle(
                    fontSize: 14,
                    color: nenThanh == null ? Mau.mo : Colors.white,
                  ),
                ),
              ),
              const SizedBox(width: 12),
              NutDangXuat(dk, truocKhiThoat: _dungLaiTay),
              const SizedBox(width: 8),
            ],
          ),
          body: LayoutBuilder(
            builder: (_, c) => Row(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                SizedBox(width: 332, child: _cotDieuKhien()),
                const VerticalDivider(width: 1),
                // Cửa sổ hẹp thì xếp cảnh báo xuống dưới số đo thay vì bóp nhỏ camera.
                if (c.maxWidth < 1080)
                  Expanded(
                    child: ListView(
                      children: [
                        KhungCamera(dk),
                        SizedBox(height: 200, child: _soDo()),
                        const Divider(),
                        SizedBox(height: 420, child: _cotCanhBao()),
                      ],
                    ),
                  )
                else ...[
                  Expanded(
                    child: Column(
                      children: [
                        Expanded(child: Center(child: KhungCamera(dk))),
                        const Divider(),
                        SizedBox(
                          height: (c.maxHeight * 0.27).clamp(160.0, 260.0),
                          child: _soDo(),
                        ),
                      ],
                    ),
                  ),
                  const VerticalDivider(width: 1),
                  SizedBox(width: 332, child: _cotCanhBao()),
                ],
              ],
            ),
          ),
        ),
      );
    },
  );

  Widget _cotCanhBao() => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    children: [
      Padding(
        padding: const EdgeInsets.fromLTRB(16, 14, 16, 12),
        child: Row(
          children: [
            const Expanded(child: Text('Cảnh báo', style: chuMuc)),
            if (dk.soChuaXem > 0)
              Text(
                '${dk.soChuaXem} chưa xem',
                style: const TextStyle(
                  fontSize: 14,
                  fontWeight: FontWeight.w500,
                  color: Mau.nguyCap,
                ),
              ),
          ],
        ),
      ),
      const Divider(),
      Expanded(child: DsCanhBao(dk)),
    ],
  );

  Widget _cotDieuKhien() => ListView(
    children: [
      HanhTrinh(dk, chieuCao: 84),
      Padding(
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            HangLenh(dk, _lenh),
            const SizedBox(height: 10),
            NutKhanCap(dk, _lenh),
          ],
        ),
      ),
      const Divider(),
      _bangLaiTay(),
      const Divider(),
      _nhatKy(),
    ],
  );

  Widget _bangLaiTay() {
    final o = dk.moiNhat?.trangThai;
    final duoc = dk.raLenhDuoc && o != 'EMERGENCY' && o != 'IDLE';
    Widget phim(LogicalKeyboardKey p, String viec) => Expanded(
      child: _Phim(p.keyLabel, viec, bat: _laiTay, giu: _phim.contains(p)),
    );
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        SwitchListTile(
          contentPadding: const EdgeInsets.symmetric(horizontal: 16),
          title: const Text('Lái tay', style: chuMuc),
          subtitle: Text(
            _laiTay
                ? 'Nhả hết phím thì UAV đứng yên.'
                : duoc
                ? 'Bật để lái bằng bàn phím.'
                : 'Chỉ lái được khi UAV đang bay.',
            style: chuPhu,
          ),
          value: _laiTay,
          onChanged: duoc || _laiTay ? _doiLaiTay : null,
        ),
        // Xếp đúng vị trí các phím trên bàn phím thật.
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 4, 16, 14),
          child: Column(
            spacing: 6,
            children: [
              Row(
                spacing: 6,
                children: [
                  phim(LogicalKeyboardKey.keyQ, 'Xoay trái'),
                  phim(LogicalKeyboardKey.keyW, 'Tiến'),
                  phim(LogicalKeyboardKey.keyE, 'Xoay phải'),
                  phim(LogicalKeyboardKey.keyR, 'Lên'),
                ],
              ),
              Row(
                spacing: 6,
                children: [
                  phim(LogicalKeyboardKey.keyA, 'Sang trái'),
                  phim(LogicalKeyboardKey.keyS, 'Lùi'),
                  phim(LogicalKeyboardKey.keyD, 'Sang phải'),
                  phim(LogicalKeyboardKey.keyF, 'Xuống'),
                ],
              ),
            ],
          ),
        ),
      ],
    );
  }

  Widget _nhatKy() => Padding(
    padding: const EdgeInsets.fromLTRB(16, 14, 16, 16),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Row(
          children: [
            const Expanded(child: Text('Nhật ký bay', style: chuMuc)),
            if (dk.dangGhi) ...[
              const Icon(
                Icons.fiber_manual_record,
                size: 14,
                color: Mau.nguyCap,
              ),
              const SizedBox(width: 4),
            ],
            Text(
              dk.dangGhi
                  ? 'Đang ghi, ${dk.banGhi.length} dòng'
                  : '${dk.banGhi.length} dòng',
              style: chuPhu,
            ),
          ],
        ),
        const SizedBox(height: 10),
        Row(
          spacing: 8,
          children: [
            Expanded(
              child: OutlinedButton(
                onPressed: dk.batTatGhi,
                child: Text(dk.dangGhi ? 'Dừng ghi' : 'Ghi mới'),
              ),
            ),
            Expanded(
              child: OutlinedButton(
                onPressed: dk.banGhi.isEmpty ? null : _xuatCsv,
                child: const Text('Xuất CSV'),
              ),
            ),
          ],
        ),
      ],
    ),
  );

  Widget _soDo() => Column(
    children: [
      Expanded(
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            for (final (i, l) in cacDaiLuong.indexed) ...[
              if (i > 0) const VerticalDivider(width: 1),
              Expanded(
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(14, 12, 14, 6),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      SoDo(l, dk),
                      const SizedBox(height: 8),
                      Expanded(child: _doThi(l)),
                    ],
                  ),
                ),
              ),
            ],
          ],
        ),
      ),
      const Padding(
        padding: EdgeInsets.fromLTRB(14, 0, 14, 8),
        child: Align(
          alignment: Alignment.centerLeft,
          child: Text(
            'Đồ thị 2 phút gần nhất, rê chuột để xem từng lúc.',
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: TextStyle(fontSize: 12, color: Mau.mo),
          ),
        ),
      ),
    ],
  );

  /// Đồ thị 2 phút gần nhất, rê chuột để xem giá trị từng lúc.
  Widget _doThi(DaiLuong l) {
    final ds = dk.lichSu;
    if (ds.isEmpty) {
      return const Center(child: Text('Đang chờ dữ liệu', style: chuPhu));
    }
    final cuoi = ds.last.thoiGian;
    final caoNhat = ds.map(l.lay).reduce(max);
    // Trục nhảy theo từng bậc để đồ thị không giật mỗi khi có số mới.
    final dinh = caoNhat <= l.dinh
        ? l.dinh
        : (caoNhat / l.dinh).ceil() * l.dinh;
    return LineChart(
      duration: Duration.zero,
      LineChartData(
        minX: -DieuKhien.soDiemDoThi.toDouble(),
        maxX: 0,
        minY: 0,
        maxY: dinh,
        clipData: const FlClipData.all(),
        borderData: FlBorderData(
          border: const Border(bottom: BorderSide(color: Color(0xFF7D939F))),
        ),
        gridData: const FlGridData(show: false),
        titlesData: const FlTitlesData(show: false),
        extraLinesData: ExtraLinesData(
          horizontalLines: [
            if (l.nguong != null)
              HorizontalLine(
                y: l.nguong!,
                color: Mau.nguyCap.withValues(alpha: 0.6),
                strokeWidth: 1,
                dashArray: [4, 4],
              ),
          ],
        ),
        lineTouchData: LineTouchData(
          touchTooltipData: LineTouchTooltipData(
            getTooltipColor: (_) => Mau.muc,
            fitInsideHorizontally: true,
            fitInsideVertically: true,
            getTooltipItems: (cham) => [
              for (final c in cham)
                LineTooltipItem(
                  '${c.y.toStringAsFixed(l.soLe)} ${l.donVi}\n'
                  '${-c.x.round()} giây trước',
                  const TextStyle(fontSize: 12, color: Colors.white),
                ),
            ],
          ),
        ),
        lineBarsData: [
          LineChartBarData(
            spots: [
              for (final d in ds)
                FlSpot(
                  d.thoiGian.difference(cuoi).inMilliseconds / 1000,
                  l.lay(d),
                ),
            ],
            color: Mau.muc,
            barWidth: 2,
            dotData: const FlDotData(show: false),
            belowBarData: BarAreaData(show: true, color: Mau.troi),
          ),
        ],
      ),
    );
  }
}

/// Một phím lái. Đang giữ thì đổi sang nền đậm.
class _Phim extends StatelessWidget {
  final String chu, viec;
  final bool bat, giu;
  const _Phim(this.chu, this.viec, {required this.bat, required this.giu});

  @override
  Widget build(BuildContext context) {
    final mau = giu
        ? Colors.white
        : bat
        ? Mau.muc
        : Mau.mo;
    return Container(
      height: 48,
      padding: const EdgeInsets.symmetric(horizontal: 4),
      decoration: BoxDecoration(
        color: giu
            ? Mau.muc
            : bat
            ? Mau.troi
            : Colors.white,
        borderRadius: BorderRadius.circular(6),
        border: Border.all(color: bat ? Mau.muc : Mau.vien),
      ),
      child: FittedBox(
        fit: BoxFit.scaleDown,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(chu, style: chuSo(18, mau: mau)),
            Text(viec, style: TextStyle(fontSize: 12, color: mau)),
          ],
        ),
      ),
    );
  }
}
