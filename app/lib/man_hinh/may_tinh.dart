import 'dart:async';
import 'dart:convert';

import 'package:file_selector/file_selector.dart';
import 'package:fl_chart/fl_chart.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../dieu_khien.dart';
import '../mo_hinh.dart';
import 'camera.dart';
import 'chung.dart';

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
    builder: (context, _) => Focus(
      focusNode: _focus,
      autofocus: true,
      onKeyEvent: _nhanPhim,
      child: Scaffold(
        appBar: AppBar(
          title: Text('Trạm điều khiển UAV ${dk.uav ?? ''}'),
          actions: [
            NhanKetNoi(dk),
            const SizedBox(width: 8),
            NutDangXuat(dk, truocKhiThoat: _dungLaiTay),
            const SizedBox(width: 8),
          ],
        ),
        body: Padding(
          padding: const EdgeInsets.all(16),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              SizedBox(width: 300, child: _cotDieuKhien(context)),
              const SizedBox(width: 16),
              Expanded(child: _cotDoThi()),
              const SizedBox(width: 16),
              SizedBox(
                width: 340,
                child: Column(
                  children: [
                    KhungCamera(dk),
                    const SizedBox(height: 12),
                    Expanded(child: _cotCanhBao(context)),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    ),
  );

  Widget _cotCanhBao(BuildContext context) => Card(
    clipBehavior: Clip.antiAlias,
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Padding(
          padding: const EdgeInsets.all(12),
          child: Text(
            'Cảnh báo (${dk.soChuaXem} chưa xem)',
            style: Theme.of(context).textTheme.titleMedium,
          ),
        ),
        Expanded(
          child: Material(
            type: MaterialType.transparency,
            child: DsCanhBao(dk),
          ),
        ),
      ],
    ),
  );

  Widget _cotDieuKhien(BuildContext context) {
    final d = dk.moiNhat;
    final khanCap = d?.trangThai == 'EMERGENCY';
    final duoc = dk.raLenhDuoc && !khanCap;
    Widget nut(String chu, String loai) => SizedBox(
      width: 146,
      child: FilledButton.tonal(
        onPressed: duoc ? () => _lenh(loai, chu) : null,
        child: Text(chu),
      ),
    );
    return ListView(
      children: [
        Text('Trạng thái', style: Theme.of(context).textTheme.bodySmall),
        Text(
          d?.tenHienThi ?? 'Chưa có dữ liệu',
          style: Theme.of(context).textTheme.headlineSmall
              ?.copyWith(color: khanCap ? mauMucDo('critical') : null),
        ),
        const SizedBox(height: 8),
        GridView.count(
          crossAxisCount: 2,
          mainAxisSpacing: 8,
          crossAxisSpacing: 8,
          childAspectRatio: 1.9,
          shrinkWrap: true,
          physics: const NeverScrollableScrollPhysics(),
          children: cacOSoLieu(d),
        ),
        const SizedBox(height: 12),
        Wrap(
          spacing: 8,
          runSpacing: 8,
          children: [
            nut('Cất cánh', 'TAKEOFF'),
            nut('Tuần tra', 'START_PATROL'),
            nut('Quay về', 'RTL'),
            nut('Hạ cánh', 'LAND'),
          ],
        ),
        const SizedBox(height: 8),
        khanCap
            ? FilledButton(
                onPressed: dk.raLenhDuoc
                    ? () => _lenh('RESET', 'Xác nhận an toàn')
                    : null,
                child: const Text('Đã an toàn, về trạng thái chờ'),
              )
            : FilledButton(
                onPressed: dk.noiMayChu
                    ? () => _lenh('ESTOP', 'Dừng khẩn cấp')
                    : null,
                style: FilledButton.styleFrom(
                  backgroundColor: mauMucDo('critical'),
                  foregroundColor: Colors.white,
                ),
                child: const Text('Dừng khẩn cấp'),
              ),
        const SizedBox(height: 12),
        Card(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              SwitchListTile(
                title: const Text('Lái tay'),
                value: _laiTay,
                onChanged: duoc || _laiTay ? _doiLaiTay : null,
              ),
              Padding(
                padding: const EdgeInsets.fromLTRB(16, 0, 16, 12),
                child: Text(
                  'W/S tiến lùi, A/D sang trái phải\n'
                  'R/F lên xuống, Q/E xoay\n'
                  '${_phim.isEmpty ? 'Chưa giữ phím nào' : 'Đang giữ: ${_phim.map((p) => p.keyLabel).join(' ')}'}',
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 12),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(12),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(
                  dk.dangGhi
                      ? 'Đang ghi: ${dk.banGhi.length} dòng'
                      : 'Nhật ký: ${dk.banGhi.length} dòng',
                ),
                const SizedBox(height: 8),
                OutlinedButton(
                  onPressed: dk.batTatGhi,
                  child: Text(dk.dangGhi ? 'Dừng ghi' : 'Bắt đầu ghi mới'),
                ),
                const SizedBox(height: 8),
                OutlinedButton(
                  onPressed: dk.banGhi.isEmpty ? null : _xuatCsv,
                  child: const Text('Xuất CSV'),
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }

  Widget _cotDoThi() => Column(
    children: [
      Expanded(child: _doThi('Độ cao (m)', (d) => d.doCao, toiThieu: 0)),
      const SizedBox(height: 12),
      Expanded(child: _doThi('Pin (%)', (d) => d.pin, toiThieu: 0, toiDa: 100)),
      const SizedBox(height: 12),
      Expanded(
        child: _doThi(
          'Khoảng cách vật cản (cm)',
          (d) => d.khoangCach,
          toiThieu: 0,
        ),
      ),
    ],
  );

  Widget _doThi(
    String ten,
    double Function(DuLieuBay) lay, {
    double? toiThieu,
    double? toiDa,
  }) {
    final ds = dk.lichSu;
    final cuoi = ds.isEmpty ? null : ds.last.thoiGian;
    return Card(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(12, 10, 20, 8),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(ten, style: Theme.of(context).textTheme.titleSmall),
            const SizedBox(height: 6),
            Expanded(
              child: cuoi == null
                  ? const Center(child: Text('Đang chờ dữ liệu'))
                  : LineChart(
                      duration: Duration.zero,
                      LineChartData(
                        minX: -DieuKhien.soDiemDoThi.toDouble(),
                        maxX: 0,
                        minY: toiThieu,
                        maxY: toiDa,
                        clipData: const FlClipData.all(),
                        borderData: FlBorderData(show: false),
                        gridData: const FlGridData(drawVerticalLine: false),
                        titlesData: FlTitlesData(
                          topTitles: const AxisTitles(),
                          rightTitles: const AxisTitles(),
                          leftTitles: const AxisTitles(
                            sideTitles: SideTitles(
                              showTitles: true,
                              reservedSize: 44,
                              maxIncluded: false,
                            ),
                          ),
                          bottomTitles: AxisTitles(
                            sideTitles: SideTitles(
                              showTitles: true,
                              interval: 30,
                              reservedSize: 30,
                              getTitlesWidget: (v, m) => SideTitleWidget(
                                meta: m,
                                child: Text(v == 0 ? '0 s' : '${v.round()} s'),
                              ),
                            ),
                          ),
                        ),
                        lineBarsData: [
                          LineChartBarData(
                            spots: [
                              for (final d in ds)
                                FlSpot(
                                  d.thoiGian.difference(cuoi).inMilliseconds /
                                      1000,
                                  lay(d),
                                ),
                            ],
                            color: Theme.of(context).colorScheme.primary,
                            barWidth: 2,
                            dotData: const FlDotData(show: false),
                          ),
                        ],
                      ),
                    ),
            ),
          ],
        ),
      ),
    );
  }
}
