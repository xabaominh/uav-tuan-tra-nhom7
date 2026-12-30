import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:web_socket_channel/web_socket_channel.dart';

import 'mo_hinh.dart';

class LoiApi implements Exception {
  final String noiDung;
  LoiApi(this.noiDung);
  @override
  String toString() => noiDung;
}

/// Máy chủ không nhận phiên này nữa: hết hạn hoặc đã đổi mật khẩu.
class HetPhien extends LoiApi {
  HetPhien() : super('Phiên đăng nhập đã hết hạn');
}

/// Gọi REST và mở WebSocket tới máy chủ. App và desktop không nối thẳng tới UAV.
class KetNoi {
  final String diaChi; // ví dụ http://192.168.1.5:8000. Người dùng gõ thiếu http:// thì tự thêm
  final http.Client _http;
  String? _token;

  KetNoi(String diaChi, {http.Client? client})
    : diaChi = _chuanHoa(diaChi),
      _http = client ?? http.Client();

  static String _chuanHoa(String s) {
    s = s.trim().replaceAll(RegExp(r'/+$'), '');
    return s.contains('://') ? s : 'http://$s';
  }

  Future<dynamic> _goi(String cach, String duong, [Object? than]) async {
    final dau = {
      'Content-Type': 'application/json',
      if (_token != null) 'Authorization': 'Bearer $_token',
    };
    final http.Response r;
    try {
      // Địa chỉ gõ sai thì báo lỗi ở đây.
      final uri = Uri.parse('$diaChi$duong');
      r =
          await (cach == 'GET'
                  ? _http.get(uri, headers: dau)
                  : _http.post(uri, headers: dau, body: jsonEncode(than ?? {})))
              .timeout(const Duration(seconds: 5));
    } catch (_) {
      throw LoiApi('Không kết nối được máy chủ $diaChi');
    }
    if (r.statusCode == 401) {
      throw _token == null ? LoiApi('Sai tài khoản hoặc mật khẩu') : HetPhien();
    }
    if (r.statusCode >= 400) {
      String? lyDo;
      try {
        final j = jsonDecode(utf8.decode(r.bodyBytes));
        if (j is Map && j['detail'] is String) lyDo = j['detail'] as String;
      } catch (_) {
        // Nội dung lỗi không phải JSON thì chỉ báo mã lỗi.
      }
      throw LoiApi(lyDo ?? 'Máy chủ báo lỗi ${r.statusCode}');
    }
    return jsonDecode(utf8.decode(r.bodyBytes));
  }

  Future<void> dangNhap(String ten, String matKhau) async {
    final j = await _goi('POST', '/api/login', {
      'username': ten,
      'password': matKhau,
    });
    _token = j['token'] as String;
  }

  /// Xóa phiên trên máy chủ. Máy chủ không trả lời thì vẫn quên phiên ở máy này.
  Future<void> dangXuat() async {
    try {
      await _goi('POST', '/api/logout');
    } on LoiApi {
      // Phiên đã hết hạn hoặc mất mạng: vẫn cho thoát.
    }
    _token = null;
  }

  Future<List<Map<String, dynamic>>> dsUav() async =>
      (await _goi('GET', '/api/uavs') as List).cast<Map<String, dynamic>>();

  Future<List<CanhBao>> dsCanhBao() async =>
      (await _goi('GET', '/api/alerts?limit=50') as List)
          .map((e) => CanhBao.fromJson(e as Map<String, dynamic>))
          .toList();

  Future<void> xacNhanCanhBao(int id) => _goi('POST', '/api/alerts/$id/ack');

  /// Trả về mã lệnh để đối chiếu với tin `ack` của UAV.
  Future<String> guiLenh(
    String uav,
    String loai, [
    Map<String, double> thamSo = const {},
  ]) async {
    final j = await _goi('POST', '/api/uavs/$uav/command', {
      'type': loai,
      'params': thamSo,
    });
    return '${j['cmd_id']}';
  }

  WebSocketChannel moLuong() => _moWs('/ws');

  /// Mỗi tin là một ảnh JPEG.
  WebSocketChannel moCamera() => _moWs('/ws/camera');

  String anhCanhBao(int id) => '$diaChi/api/alerts/$id/snapshot';
  Map<String, String> get dauXacThuc => {'Authorization': 'Bearer $_token'};

  WebSocketChannel _moWs(String duong) {
    final u = Uri.parse(diaChi);
    return WebSocketChannel.connect(
      u.replace(
        scheme: u.scheme == 'https' ? 'wss' : 'ws',
        path: duong,
        queryParameters: {'token': _token ?? ''},
      ),
    );
  }

  void dong() => _http.close();
}
