// Các kiểu dữ liệu trao đổi với máy chủ. Tên trường khớp với API-APP.md.

double _so(dynamic v) => v is num ? v.toDouble() : 0;

DateTime _gio(dynamic v) =>
    DateTime.fromMillisecondsSinceEpoch((_so(v) * 1000).round());

const tenTrangThai = {
  'IDLE': 'Đang chờ',
  'TAKEOFF': 'Cất cánh',
  'PATROL': 'Tuần tra',
  'AVOID': 'Tránh vật cản',
  'MANUAL': 'Lái tay',
  'RTL': 'Quay về',
  'LAND': 'Hạ cánh',
  'EMERGENCY': 'Khẩn cấp',
};

const tenCanhBao = {
  'INTRUDER': 'Phát hiện người',
  'OBSTACLE': 'Có vật cản',
  'AVOID_TIMEOUT': 'Không tránh được vật cản',
  'GEOFENCE': 'Ra ngoài vùng bay',
  'LOW_BATTERY': 'Pin yếu',
  'CRASH': 'Va chạm hoặc lật',
  'LINK_LOST': 'Mất kết nối',
  'GPS_LOST': 'Mất GPS',
  'EMERGENCY': 'Dừng khẩn cấp',
  'MISSION_DONE': 'Tuần tra xong',
};

/// Một bản tin dữ liệu bay.
class DuLieuBay {
  final DateTime thoiGian;
  final double lat, lon, doCao, roll, pitch, huong, tocDo, pin, khoangCach;
  final String trangThai;

  /// Số điểm lộ trình đã qua và tổng số điểm. Máy chủ không gửi thì để null.
  final int? diemDaQua, soDiem;

  const DuLieuBay({
    required this.thoiGian,
    required this.lat,
    required this.lon,
    required this.doCao,
    required this.roll,
    required this.pitch,
    required this.huong,
    required this.tocDo,
    required this.pin,
    required this.khoangCach,
    required this.trangThai,
    this.diemDaQua,
    this.soDiem,
  });

  factory DuLieuBay.fromJson(Map<String, dynamic> j) => DuLieuBay(
    thoiGian: _gio(j['ts']),
    lat: _so(j['lat']),
    lon: _so(j['lon']),
    doCao: _so(j['alt']),
    roll: _so(j['roll']),
    pitch: _so(j['pitch']),
    huong: _so(j['heading']),
    tocDo: _so(j['speed']),
    pin: _so(j['battery']),
    khoangCach: _so(j['distance']),
    trangThai: '${j['state'] ?? 'IDLE'}',
    diemDaQua: (j['wp'] as num?)?.toInt(),
    soDiem: (j['wpCount'] as num?)?.toInt(),
  );

  String get tenHienThi => tenTrangThai[trangThai] ?? trangThai;
}

class CanhBao {
  final int id;
  final DateTime thoiGian;
  final String loai, mucDo, noiDung;
  final double lat, lon;
  final bool daXem;
  final bool coAnh; // có ảnh camera chụp lúc phát hiện

  const CanhBao({
    required this.id,
    required this.thoiGian,
    required this.loai,
    required this.mucDo,
    required this.noiDung,
    required this.lat,
    required this.lon,
    required this.daXem,
    this.coAnh = false,
  });

  factory CanhBao.fromJson(Map<String, dynamic> j) => CanhBao(
    id: _so(j['id']).toInt(),
    thoiGian: _gio(j['ts']),
    loai: '${j['kind'] ?? ''}',
    mucDo: '${j['level'] ?? 'info'}',
    noiDung: '${j['message'] ?? ''}',
    lat: _so(j['lat']),
    lon: _so(j['lon']),
    daXem: j['acked'] == true || j['acked'] == 1,
    coAnh: j['snapshot'] == true,
  );

  CanhBao danhDauDaXem() => CanhBao(
    id: id,
    thoiGian: thoiGian,
    loai: loai,
    mucDo: mucDo,
    noiDung: noiDung,
    lat: lat,
    lon: lon,
    daXem: true,
    coAnh: coAnh,
  );

  String get tieuDe => tenCanhBao[loai] ?? loai;
}

/// Khung quanh một người trong ảnh camera, tính theo tỉ lệ 0..1 của ảnh.
class KhungNguoi {
  final double x, y, rong, cao, diem;
  const KhungNguoi(this.x, this.y, this.rong, this.cao, this.diem);

  static List<KhungNguoi> danhSach(dynamic j) => [
    if (j is List)
      for (final k in j)
        if (k is List && k.length == 5)
          KhungNguoi(_so(k[0]), _so(k[1]), _so(k[2]), _so(k[3]), _so(k[4])),
  ];
}

String haiSo(int n) => n.toString().padLeft(2, '0');

String gioPhutGiay(DateTime t) =>
    '${haiSo(t.hour)}:${haiSo(t.minute)}:${haiSo(t.second)}';

/// Hôm nay thì chỉ cần giờ, ngày khác thì kèm ngày.
String gioHoacNgay(DateTime t, [DateTime? luc]) {
  final n = luc ?? DateTime.now();
  return t.year == n.year && t.month == n.month && t.day == n.day
      ? gioPhutGiay(t)
      : '${haiSo(t.day)}/${haiSo(t.month)} ${haiSo(t.hour)}:${haiSo(t.minute)}';
}

/// Đổi dữ liệu bay đã ghi thành CSV, mở được bằng Excel.
String taoCsv(List<DuLieuBay> ds) {
  final b = StringBuffer(
    'sep=,\r\n' // Để Excel tiếng Việt tách đúng cột.
    'thoi_gian,trang_thai,lat,lon,do_cao_m,roll,pitch,huong,toc_do_ms,pin_phan_tram,khoang_cach_cm\r\n',
  );
  for (final d in ds) {
    b.write(
      '${d.thoiGian.toIso8601String()},${d.trangThai},${d.lat},${d.lon},'
      '${d.doCao},${d.roll},${d.pitch},${d.huong},${d.tocDo},${d.pin},${d.khoangCach}\r\n',
    );
  }
  return b.toString();
}
