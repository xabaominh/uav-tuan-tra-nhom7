import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:uav_dieu_khien/dieu_khien.dart';
import 'package:uav_dieu_khien/ket_noi.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:uav_dieu_khien/man_hinh/dang_nhap.dart';
import 'package:uav_dieu_khien/man_hinh/dien_thoai.dart';
import 'package:uav_dieu_khien/man_hinh/giao_dien.dart';
import 'package:uav_dieu_khien/mo_hinh.dart';
import 'package:uav_dieu_khien/man_hinh/may_tinh.dart';
import 'package:web_socket_channel/web_socket_channel.dart';

final lenhDaGui = <Map<String, dynamic>>[];

KetNoi ketNoiGia({int ma = 200, Object? than}) => KetNoi(
  'http://may-chu/',
  client: MockClient((r) async {
    lenhDaGui.add(jsonDecode(r.body) as Map<String, dynamic>);
    return http.Response.bytes(
      utf8.encode(jsonEncode(than ?? {'cmd_id': 'c1'})),
      ma,
    );
  }),
);

String tin(String loai, Map<String, Object> d) =>
    jsonEncode({'type': loai, 'uav': 'uav1', 'data': d});

String bay(String trangThai) => tin('telemetry', {
  'ts': 1798451406.5,
  'lat': 21.0,
  'lon': 105.8,
  'alt': 12,
  'battery': 80,
  'distance': 200,
  'state': trangThai,
});

DieuKhien dkSanSang([KetNoi? k]) => DieuKhien(k ?? ketNoiGia())
  ..uav = 'uav1'
  ..noiMayChu = true
  ..xuLyTin(bay('PATROL'));

class KetNoiDem extends KetNoi {
  int soLanNoi = 0;
  KetNoiDem(super.diaChi, {super.client});

  @override
  WebSocketChannel moLuong() {
    soLanNoi++;
    return super.moLuong();
  }
}

/// Máy chủ nhận đăng nhập, còn lại trả lời theo [traLoi].
Future<KetNoiDem> daDangNhap(
  http.Response Function(http.Request) traLoi,
) async {
  final k = KetNoiDem(
    'http://127.0.0.1:1', // không có gì ở cổng này nên WebSocket luôn bị từ chối
    client: MockClient(
      (r) async => r.url.path == '/api/login'
          ? http.Response('{"token":"t1"}', 200)
          : traLoi(r),
    ),
  );
  await k.dangNhap('admin', 'x');
  return k;
}

http.Response duLieuDau(http.Request r) => http.Response(
  r.url.path == '/api/uavs' ? '[{"id":"uav1","online":true}]' : '[]',
  200,
);

void main() {
  setUp(lenhDaGui.clear);

  void coManHinh(WidgetTester t, double rong, double cao) {
    t.view.physicalSize = Size(rong, cao);
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.reset);
  }

  bool bamDuoc(WidgetTester t, String chu) => t
      .widget<ButtonStyleButton>(
        find.ancestor(
          of: find.text(chu),
          matching: find.byWidgetPredicate((w) => w is ButtonStyleButton),
        ),
      )
      .enabled;

  testWidgets('chỉ cho bấm lệnh hợp với trạng thái bay', (t) async {
    final dk = dkSanSang();
    await t.pumpWidget(MaterialApp(theme: chuDe(), home: ManDienThoai(dk)));
    expect(bamDuoc(t, 'Cất cánh'), isFalse);
    expect(bamDuoc(t, 'Quay về'), isTrue);
    dk.xuLyTin(bay('IDLE'));
    await t.pumpAndSettle();
    expect(bamDuoc(t, 'Cất cánh'), isTrue);
    for (final l in ['Tuần tra', 'Quay về', 'Hạ cánh']) {
      expect(bamDuoc(t, l), isFalse);
    }
    dk.xuLyTin(bay('EMERGENCY'));
    await t.pumpAndSettle();
    expect(bamDuoc(t, 'Cất cánh'), isFalse);
    expect(bamDuoc(t, 'Xác nhận an toàn'), isTrue);
    expect(find.text('Giữ để dừng khẩn cấp'), findsNothing);
    await t.pumpWidget(const SizedBox());
  });

  testWidgets('có số điểm lộ trình thì nói đang bay tới điểm nào', (t) async {
    final dk = dkSanSang();
    await t.pumpWidget(MaterialApp(home: ManDienThoai(dk)));
    expect(find.text('Đang bay theo lộ trình.'), findsOneWidget);
    final j = jsonDecode(bay('PATROL')) as Map<String, dynamic>;
    (j['data'] as Map)['wp'] = 2;
    (j['data'] as Map)['wpCount'] = 8;
    dk.xuLyTin(jsonEncode(j));
    await t.pumpAndSettle();
    expect(find.text('Đang bay tới điểm 3 trong 8 điểm.'), findsOneWidget);
    await t.pumpWidget(const SizedBox());
  });

  // Bản thử trên máy ảo Pixel 6 chạm vào ô này theo tọa độ, xem tests/ci/thu_android.sh.
  testWidgets('đăng nhập: ô Tài khoản nằm đúng chỗ kịch bản máy ảo chạm', (
    t,
  ) async {
    SharedPreferences.setMockInitialValues({});
    t.view.physicalSize = const Size(1080, 2400);
    t.view.devicePixelRatio = 2.625;
    t.view.padding = const FakeViewPadding(top: 128, bottom: 63);
    addTearDown(t.view.reset);
    await t.pumpWidget(MaterialApp(theme: chuDe(), home: const ManDangNhap()));
    await t.pumpAndSettle();
    final o = t.getRect(find.widgetWithText(TextField, 'Tài khoản'));
    expect(o.deflate(12).contains(const Offset(540, 1220) / 2.625), isTrue);
  });

  for (final (ten, rong, cao, man)
      in <(String, double, double, Widget Function(DieuKhien))>[
        ('điện thoại nhỏ', 320, 568, ManDienThoai.new),
        ('điện thoại cầm ngang', 800, 360, ManDienThoai.new),
        ('desktop cửa sổ hẹp', 900, 600, ManMayTinh.new),
        ('desktop màn hình lớn', 1920, 1080, ManMayTinh.new),
      ]) {
    testWidgets('$ten: không tràn, nút dừng khẩn cấp luôn trong màn hình', (
      t,
    ) async {
      coManHinh(t, rong, cao);
      final dk = dkSanSang();
      await t.pumpWidget(MaterialApp(theme: chuDe(), home: man(dk)));
      dk.xuLyTin(
        tin('alert', {
          'id': 1,
          'ts': 1798451406,
          'kind': 'INTRUDER',
          'level': 'critical',
          'message': 'Phát hiện người trong khu vực tuần tra',
        }),
      );
      await t.pump(const Duration(seconds: 1));
      expect(t.takeException(), isNull);
      final nut = t.getRect(
        find.textContaining(RegExp('[Dd]ừng khẩn cấp')).hitTestable(),
      );
      expect(nut.bottom, lessThan(cao));
      await t.pumpWidget(const SizedBox());
    });
  }

  test('cảnh báo cũ hơn hôm nay thì hiện kèm ngày', () {
    final luc = DateTime(2026, 12, 31, 9);
    expect(gioHoacNgay(DateTime(2026, 12, 31, 8, 5, 3), luc), '08:05:03');
    expect(gioHoacNgay(DateTime(2026, 12, 30, 23, 5), luc), '30/12 23:05');
  });

  test('WebSocket bị từ chối vì phiên hết hạn thì thôi nối lại', () async {
    var hetHan = false;
    final k = await daDangNhap(
      (r) => hetHan ? http.Response('{}', 401) : duLieuDau(r),
    );
    final dk = DieuKhien(k);
    final xong = Completer<void>();
    dk.addListener(() {
      if (dk.hetPhien && !xong.isCompleted) xong.complete();
    });
    await dk.batDau();
    hetHan = true;
    await xong.future.timeout(const Duration(seconds: 10));
    expect(dk.raLenhDuoc, isFalse);
    final luc = k.soLanNoi;
    await Future<void>.delayed(const Duration(milliseconds: 2500));
    expect(k.soLanNoi, luc);
    dk.dispose();
  });

  test('máy chủ tắt thì giữ phiên và cứ nối lại', () async {
    var tat = false;
    var soLanHoi = 0;
    final dk = DieuKhien(
      await daDangNhap((r) {
        if (!tat) return duLieuDau(r);
        soLanHoi++;
        throw http.ClientException('máy chủ tắt');
      }),
    );
    final bao = <String>[];
    dk.thongBao.listen(bao.add);
    await dk.batDau();
    tat = true;
    for (var i = 0; i < 100 && soLanHoi < 2; i++) {
      await Future<void>.delayed(const Duration(milliseconds: 100));
    }
    expect(soLanHoi, greaterThanOrEqualTo(2));
    expect(dk.hetPhien, isFalse);
    expect(bao, isEmpty); // không hiện thông báo sau mỗi lần thử
    dk.dispose();
  });

  for (final (ten, man) in <(String, Widget Function(DieuKhien))>[
    ('điện thoại', ManDienThoai.new),
    ('desktop', ManMayTinh.new),
  ]) {
    testWidgets('$ten: phiên hết hạn thì về màn đăng nhập và nói rõ', (
      t,
    ) async {
      SharedPreferences.setMockInitialValues({});
      t.view.physicalSize = const Size(1400, 900);
      t.view.devicePixelRatio = 1;
      addTearDown(t.view.reset);
      final dk = dkSanSang(await daDangNhap((_) => http.Response('{}', 401)));
      final manHinh = man(dk);
      await t.pumpWidget(MaterialApp(home: manHinh));
      await dk.lenh('RTL', 'Quay về');
      await t.pumpAndSettle();
      expect(find.byType(ManDangNhap), findsOneWidget);
      expect(find.text('Phiên đăng nhập đã hết hạn'), findsOneWidget);
      expect(find.byWidget(manHinh), findsNothing);
    });
  }

  testWidgets('desktop: phiên hết hạn mà còn bản ghi thì ở lại để xuất CSV', (
    t,
  ) async {
    SharedPreferences.setMockInitialValues({});
    t.view.physicalSize = const Size(1400, 900);
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.reset);
    final dk = dkSanSang(await daDangNhap((_) => http.Response('{}', 401)));
    await t.pumpWidget(MaterialApp(home: ManMayTinh(dk)));
    dk.batTatGhi();
    dk.xuLyTin(bay('PATROL'));
    await dk.lenh('RTL', 'Quay về');
    await t.pumpAndSettle();
    expect(find.byType(ManDangNhap), findsNothing);
    expect(find.text('Phiên đã hết hạn'), findsOneWidget);
    expect(dk.banGhi, hasLength(1));
    await t.tap(find.byTooltip('Đăng xuất'));
    await t.pumpAndSettle();
    expect(find.byType(ManDangNhap), findsOneWidget);
  });

  test('telemetry cập nhật số liệu và chỉ ghi khi bật ghi', () {
    final dk = dkSanSang();
    expect(dk.moiNhat!.doCao, 12);
    expect(dk.banGhi, isEmpty);
    dk.batTatGhi();
    dk.xuLyTin(bay('RTL'));
    expect(dk.banGhi.single.tenHienThi, 'Quay về');
    dk.dispose();
  });

  test('tin hỏng hoặc của UAV khác bị bỏ qua', () {
    final dk = dkSanSang();
    dk.xuLyTin('không phải json');
    dk.xuLyTin(
      jsonEncode({
        'type': 'status',
        'uav': 'uav2',
        'data': {'online': false},
      }),
    );
    expect(dk.uavTrucTuyen, isTrue);
    dk.dispose();
  });

  test('cảnh báo gửi lại không bị nhân đôi', () {
    final dk = dkSanSang();
    final c = tin('alert', {
      'id': 1,
      'ts': 1,
      'kind': 'INTRUDER',
      'level': 'critical',
    });
    dk.xuLyTin(c);
    dk.xuLyTin(c);
    expect(dk.canhBao.length, 1);
    expect(dk.soChuaXem, 1);
    dk.dispose();
  });

  test('UAV từ chối lệnh thì hiện lý do', () async {
    final dk = dkSanSang();
    final bao = dk.thongBao.first;
    await dk.lenh('TAKEOFF', 'Cất cánh');
    dk.xuLyTin(tin('ack', {'cmd_id': 'c1', 'ok': false, 'reason': 'Pin yếu'}));
    expect(await bao, contains('Pin yếu'));
    dk.dispose();
  });

  test('ack tới trước phản hồi HTTP vẫn được ghi nhận', () async {
    final dk = dkSanSang();
    final bao = dk.thongBao.first;
    dk.xuLyTin(tin('ack', {'cmd_id': 'c1', 'ok': true}));
    await dk.lenh('RTL', 'Quay về');
    expect(await bao, 'UAV đã nhận lệnh: Quay về');
    dk.dispose();
  });

  testWidgets('desktop: UAV tự quay về thì lái tay tắt và không gửi thêm', (
    t,
  ) async {
    t.view.physicalSize = const Size(1400, 900);
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.reset);
    final dk = dkSanSang();
    await t.pumpWidget(MaterialApp(home: ManMayTinh(dk)));
    await t.tap(find.byType(Switch));
    await t.pump(const Duration(milliseconds: 250));
    dk.xuLyTin(bay('MANUAL'));
    await t.sendKeyDownEvent(LogicalKeyboardKey.keyW);
    await t.pump(const Duration(milliseconds: 250));
    dk.xuLyTin(bay('RTL'));
    await t.pump();
    expect(t.widget<Switch>(find.byType(Switch)).value, isFalse);
    lenhDaGui.clear();
    await t.pump(const Duration(seconds: 1));
    expect(lenhDaGui, isEmpty);
    await t.sendKeyUpEvent(LogicalKeyboardKey.keyW);
    await t.pumpWidget(const SizedBox());
  });

  test('địa chỉ gõ thiếu http:// vẫn nối đúng máy chủ', () async {
    for (final (go, dung) in [
      ('192.168.1.5:8000', 'http://192.168.1.5:8000'),
      (' localhost:8000/ ', 'http://localhost:8000'),
      ('https://uav.example.com/', 'https://uav.example.com'),
    ]) {
      final duong = <String>[];
      final k = KetNoi(
        go,
        client: MockClient((r) async {
          duong.add('${r.url}');
          return http.Response('{"token":"t1"}', 200);
        }),
      );
      await k.dangNhap('admin', 'x');
      expect(k.diaChi, dung);
      expect(duong, ['$dung/api/login']);
    }
  });

  test('địa chỉ gõ sai thì báo không kết nối được', () async {
    final k = KetNoi(
      '192.168.1.5:80a0',
      client: MockClient((_) async => http.Response('{"token":"t1"}', 200)),
    );
    await expectLater(
      k.dangNhap('admin', 'x'),
      throwsA(
        isA<LoiApi>().having(
          (e) => e.noiDung,
          'nội dung',
          contains('Không kết nối được'),
        ),
      ),
    );
  });

  test('cảnh báo được xử lý ở máy khác thì ở đây cũng hết chờ', () {
    final dk = dkSanSang();
    for (final id in [1, 2]) {
      dk.xuLyTin(
        tin('alert', {'id': id, 'ts': 1, 'kind': 'CRASH', 'level': 'critical'}),
      );
    }
    dk.xuLyTin(tin('alert_acked', {'id': 1}));
    expect(dk.soChuaXem, 1);
    expect(dk.canhBao.map((c) => c.id), [2, 1]);
    dk.dispose();
  });

  test('lỗi 409 hiện chi tiết từ máy chủ', () async {
    final dk = dkSanSang(
      ketNoiGia(ma: 409, than: {'detail': 'UAV mất kết nối'}),
    );
    final bao = dk.thongBao.first;
    await dk.lenh('RTL', 'Quay về');
    expect(await bao, 'UAV mất kết nối');
    dk.dispose();
  });

  testWidgets('điện thoại: chạm không dừng khẩn cấp, giữ mới dừng', (t) async {
    final dk = dkSanSang();
    await t.pumpWidget(MaterialApp(home: ManDienThoai(dk)));
    final nut = find.text('Giữ để dừng khẩn cấp');
    await t.scrollUntilVisible(
      nut,
      200,
      scrollable: find.byType(Scrollable).first,
    );
    await t.tap(nut);
    await t.pump(const Duration(seconds: 1));
    expect(lenhDaGui, isEmpty);
    await t.longPress(nut);
    await t.pump(const Duration(seconds: 6));
    expect(lenhDaGui.single['type'], 'ESTOP');
    await t.pumpWidget(const SizedBox());
  });

  testWidgets('desktop: giữ W thì gửi lặp, nhả thì gửi 0 rồi thôi', (t) async {
    debugDefaultTargetPlatformOverride = TargetPlatform.windows;
    t.view.physicalSize = const Size(1400, 900);
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.reset);
    final dk = dkSanSang();
    await t.pumpWidget(MaterialApp(home: ManMayTinh(dk)));
    await t.tap(find.byType(Switch));
    await t.pump(const Duration(milliseconds: 250));
    lenhDaGui.clear();
    await t.sendKeyDownEvent(LogicalKeyboardKey.keyW);
    for (var i = 0; i < 4; i++) {
      await t.pump(const Duration(milliseconds: 200));
    }
    expect(lenhDaGui.length, greaterThanOrEqualTo(3));
    expect(lenhDaGui.last['params']['forward'], 1);
    await t.sendKeyUpEvent(LogicalKeyboardKey.keyW);
    for (var i = 0; i < 4; i++) {
      await t.pump(const Duration(milliseconds: 200));
    }
    expect(lenhDaGui.last['params']['forward'], 0);
    expect(lenhDaGui.where((l) => l['params']['forward'] == 0).length, 1);
    // Ra lệnh khác thì lái tay phải tắt.
    await t.tap(find.text('Quay về'));
    await t.pump(const Duration(seconds: 6));
    expect(lenhDaGui.last['type'], 'RTL');
    await t.pumpWidget(const SizedBox());
    debugDefaultTargetPlatformOverride = null;
  });

  testWidgets('camera: nhận khung người, chưa có nguồn thì báo rõ', (t) async {
    final dk = dkSanSang();
    await t.pumpWidget(MaterialApp(home: ManDienThoai(dk)));
    expect(find.textContaining('Chưa có hình camera'), findsOneWidget);
    dk.xuLyTin(
      tin('detection', {
        'boxes': [
          [0.1, 0.2, 0.3, 0.4, 0.9],
          'hỏng',
        ],
      }),
    );
    expect(dk.khungNguoi.single.cao, 0.4);
    dk.xuLyTin(tin('camera', {'on': false}));
    expect(dk.khungNguoi, isEmpty);
  });

  testWidgets('cảnh báo cập nhật thêm ảnh thì không báo lại lần hai', (
    t,
  ) async {
    final dk = dkSanSang();
    var soLanBao = 0;
    dk.canhBaoMoi.listen((_) => soLanBao++);
    Map<String, Object> c(bool anh) => {
      'id': 7,
      'ts': 1798451406,
      'kind': 'INTRUDER',
      'level': 'critical',
      'message': 'Có người',
      'lat': 21.0,
      'lon': 105.8,
      'acked': false,
      'snapshot': anh,
    };
    dk.xuLyTin(tin('alert', c(false)));
    dk.xuLyTin(tin('alert', c(true)));
    await t.pump();
    expect(soLanBao, 1);
    expect(dk.canhBao.single.coAnh, isTrue);
    dk.dispose();
  });

  for (final (ten, ma) in [('máy chủ nhận', 200), ('phiên đã hết hạn', 401)]) {
    testWidgets('điện thoại: đăng xuất về màn đăng nhập, $ten', (t) async {
      SharedPreferences.setMockInitialValues({});
      final yeuCau = <http.Request>[];
      final k = KetNoi(
        'http://may-chu',
        client: MockClient((r) async {
          yeuCau.add(r);
          return r.url.path == '/api/login'
              ? http.Response('{"token":"t1"}', 200)
              : http.Response('{"ok":true}', ma);
        }),
      );
      await k.dangNhap('admin', 'x');
      await t.pumpWidget(MaterialApp(home: ManDienThoai(dkSanSang(k))));
      await t.tap(find.byTooltip('Đăng xuất'));
      await t.pumpAndSettle();
      expect(yeuCau.last.url.path, '/api/logout');
      expect(yeuCau.last.headers['Authorization'], 'Bearer t1');
      expect(find.byType(ManDangNhap), findsOneWidget);
      expect(find.byType(ManDienThoai), findsNothing);
    });
  }

  testWidgets('desktop: đang lái tay mà đăng xuất thì cho UAV đứng yên trước', (
    t,
  ) async {
    SharedPreferences.setMockInitialValues({});
    t.view.physicalSize = const Size(1400, 900);
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.reset);
    final duong = <String>[];
    final dk = dkSanSang(
      KetNoi(
        'http://may-chu',
        client: MockClient((r) async {
          duong.add(r.url.path);
          lenhDaGui.add(jsonDecode(r.body) as Map<String, dynamic>);
          return http.Response('{"cmd_id":"c1"}', 200);
        }),
      ),
    );
    await t.pumpWidget(MaterialApp(home: ManMayTinh(dk)));
    await t.tap(find.byType(Switch));
    await t.pump(const Duration(milliseconds: 250));
    dk.xuLyTin(bay('MANUAL'));
    await t.sendKeyDownEvent(LogicalKeyboardKey.keyW);
    await t.pump(const Duration(milliseconds: 250));
    await t.tap(find.byTooltip('Đăng xuất'));
    await t.pumpAndSettle();
    expect(duong.last, '/api/logout');
    expect(lenhDaGui[lenhDaGui.length - 2]['params']['forward'], 0);
    expect(find.byType(ManDangNhap), findsOneWidget);
    await t.sendKeyUpEvent(LogicalKeyboardKey.keyW);
  });
}
