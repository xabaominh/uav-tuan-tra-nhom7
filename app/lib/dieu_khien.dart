import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:web_socket_channel/web_socket_channel.dart';

import 'ket_noi.dart';
import 'mo_hinh.dart';

/// Trạng thái chung của cả app lẫn desktop. Màn hình chỉ đọc từ đây.
class DieuKhien extends ChangeNotifier {
  final KetNoi ketNoi;
  DieuKhien(this.ketNoi);

  static const soDiemDoThi = 120; // 2 phút, mỗi giây một điểm
  static const toiDaBanGhi = 36000; // 10 giờ

  String? uav;
  bool uavTrucTuyen = false;
  bool noiMayChu = false;
  bool hetPhien = false; // phải đăng nhập lại
  DuLieuBay? moiNhat;
  final List<DuLieuBay> lichSu = [];
  final List<DuLieuBay> banGhi = [];
  List<CanhBao> canhBao = [];
  bool dangGhi = false;
  bool coCamera = false;
  String? nguonCamera;
  List<KhungNguoi> khungNguoi = [];

  final _thongBao = StreamController<String>.broadcast();
  final _canhBaoMoi = StreamController<CanhBao>.broadcast();
  Stream<String> get thongBao => _thongBao.stream;
  Stream<CanhBao> get canhBaoMoi => _canhBaoMoi.stream;

  /// Màn hình lái tay đăng ký để tự tắt khi UAV không nhận lệnh lái.
  void Function()? khiLaiBiTuChoi;

  final Map<String, String> _choXacNhan = {};
  final Set<String> _lenhLai = {};
  // Tin ack có thể tới trước cả phản hồi HTTP, nên giữ lại một lúc để đối chiếu.
  final Map<String, Map<String, dynamic>> _ackSom = {};
  WebSocketChannel? _luong;
  Timer? _hen;
  int _lanThu = 0;
  bool _daDong = false;

  int get soChuaXem => canhBao.where((c) => !c.daXem).length;
  bool get raLenhDuoc => noiMayChu && uavTrucTuyen && !hetPhien;

  Future<void> batDau() async {
    final ds = await ketNoi.dsUav();
    if (ds.isEmpty) throw LoiApi('Máy chủ chưa có UAV nào');
    uav = '${ds.first['id']}';
    uavTrucTuyen = ds.first['online'] == true;
    canhBao = await ketNoi.dsCanhBao();
    notifyListeners();
    unawaited(_moLuong());
  }

  Future<void> _moLuong() async {
    if (_daDong) return;
    var daMo = false;
    final l = _luong = ketNoi.moLuong();
    try {
      await l.ready;
      daMo = true;
      if (_daDong) return;
      final noiLai = _lanThu > 0;
      _lanThu = 0;
      noiMayChu = true;
      notifyListeners();
      if (noiLai) unawaited(_taiLai());
      await for (final tin in l.stream) {
        xuLyTin(tin);
      }
    } catch (_) {
      // Mất kết nối: rơi xuống phần hẹn nối lại bên dưới.
    }
    if (_daDong) return;
    noiMayChu = false;
    notifyListeners();
    if (hetPhien) return;
    _lanThu++;
    _hen = Timer(Duration(seconds: _lanThu.clamp(1, 5)), _moLuong);
    if (!daMo) await _hoiPhien();
  }

  /// WebSocket không cho biết vì sao bị từ chối, nên hỏi qua HTTP xem có phải do hết phiên không.
  Future<void> _hoiPhien() async {
    try {
      await ketNoi.dsUav();
    } on HetPhien catch (e) {
      _loi(e);
    } catch (_) {
      // Máy chủ tắt: cứ nối lại như đã hẹn.
    }
  }

  /// Lấy lại những gì có thể đã bỏ lỡ trong lúc mất kết nối.
  Future<void> _taiLai() async {
    try {
      final ds = await ketNoi.dsUav();
      for (final u in ds) {
        if ('${u['id']}' == uav) uavTrucTuyen = u['online'] == true;
      }
      canhBao = await ketNoi.dsCanhBao();
      if (!_daDong) notifyListeners();
    } on LoiApi catch (e) {
      _loi(e);
    }
  }

  @visibleForTesting
  void xuLyTin(dynamic tin) {
    final Map<String, dynamic> j;
    try {
      j = jsonDecode(tin as String) as Map<String, dynamic>;
    } catch (_) {
      return; // Bỏ qua tin hỏng, không làm đứt luồng.
    }
    if (j['uav'] != null && uav != null && '${j['uav']}' != uav) return;
    final d = j['data'];
    if (d is! Map<String, dynamic>) return;
    switch (j['type']) {
      case 'telemetry':
        final b = DuLieuBay.fromJson(d);
        moiNhat = b;
        uavTrucTuyen = true;
        lichSu.add(b);
        if (lichSu.length > soDiemDoThi) lichSu.removeAt(0);
        if (dangGhi && banGhi.length < toiDaBanGhi) banGhi.add(b);
      case 'alert':
        final c = CanhBao.fromJson(d);
        final cu = canhBao.any((x) => x.id == c.id);
        canhBao = [c, ...canhBao.where((x) => x.id != c.id)];
        if (!cu) _canhBaoMoi.add(c);
      case 'alert_acked': // có người đánh dấu đã xử lý, có thể ở máy khác
        _danhDauDaXem(d['id']);
      case 'status':
        uavTrucTuyen = d['online'] == true;
      case 'camera':
        coCamera = d['on'] == true;
        nguonCamera = d['source'] as String?;
        if (!coCamera) khungNguoi = [];
      case 'detection':
        khungNguoi = KhungNguoi.danhSach(d['boxes']);
      case 'ack':
        final ma = '${d['cmd_id']}';
        if (!_xuLyAck(ma, d)) {
          _ackSom[ma] = d;
          if (_ackSom.length > 50) _ackSom.remove(_ackSom.keys.first);
        }
    }
    notifyListeners();
  }

  bool _xuLyAck(String ma, Map<String, dynamic> d) {
    final lyDo = d['reason'] ?? 'không rõ lý do';
    if (_lenhLai.remove(ma)) {
      if (d['ok'] != true) {
        _bao('UAV không nhận lái tay: $lyDo');
        khiLaiBiTuChoi?.call();
      }
      return true;
    }
    final ten = _choXacNhan.remove(ma);
    if (ten == null) return false;
    _bao(
      d['ok'] == true
          ? 'UAV đã nhận lệnh: $ten'
          : 'UAV từ chối lệnh $ten: $lyDo',
    );
    return true;
  }

  Future<void> lenh(String loai, String ten) async {
    try {
      final ma = await ketNoi.guiLenh(uav!, loai);
      _choXacNhan[ma] = ten;
      final som = _ackSom.remove(ma);
      if (som != null) {
        _xuLyAck(ma, som);
        return;
      }
      // UAV không trả lời thì phải nói rõ, không để người lái tưởng đã xong.
      Timer(const Duration(seconds: 5), () {
        if (_choXacNhan.remove(ma) != null) {
          _bao('UAV chưa phản hồi lệnh: $ten');
        }
      });
    } on LoiApi catch (e) {
      _loi(e);
    }
  }

  /// Lệnh lái gửi 5 lần mỗi giây nên không chờ xác nhận từng lệnh.
  Future<bool> laiTay(Map<String, double> huong) async {
    try {
      final ma = await ketNoi.guiLenh(uav!, 'MANUAL', huong);
      _lenhLai.add(ma);
      if (_lenhLai.length > 50) _lenhLai.remove(_lenhLai.first);
      final som = _ackSom.remove(ma);
      if (som != null) _xuLyAck(ma, som);
      return true;
    } on LoiApi catch (e) {
      _loi(e);
      return false;
    }
  }

  Future<void> xacNhan(CanhBao c) async {
    try {
      await ketNoi.xacNhanCanhBao(c.id);
      _danhDauDaXem(c.id);
      notifyListeners();
    } on LoiApi catch (e) {
      _loi(e);
    }
  }

  void _danhDauDaXem(Object? id) {
    canhBao = [for (final x in canhBao) x.id == id ? x.danhDauDaXem() : x];
  }

  void batTatGhi() {
    dangGhi = !dangGhi;
    if (dangGhi) banGhi.clear();
    notifyListeners();
  }

  void _loi(LoiApi e) {
    if (e is! HetPhien) return _bao(e.noiDung);
    if (_daDong || hetPhien) return;
    hetPhien = true;
    _hen?.cancel();
    notifyListeners();
  }

  void _bao(String s) {
    if (!_daDong) _thongBao.add(s);
  }

  @override
  void dispose() {
    _daDong = true;
    _hen?.cancel();
    _luong?.sink.close();
    ketNoi.dong();
    _thongBao.close();
    _canhBaoMoi.close();
    super.dispose();
  }
}
