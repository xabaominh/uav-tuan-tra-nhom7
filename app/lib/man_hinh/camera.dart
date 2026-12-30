import 'dart:async';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:web_socket_channel/web_socket_channel.dart';

import '../dieu_khien.dart';
import '../mo_hinh.dart';
import 'giao_dien.dart';

const _tenNguon = {
  '3d': 'Camera mô phỏng',
  'webots': 'Camera mô phỏng Webots',
  'webcam': 'Webcam',
  'video': 'Video có sẵn',
};

/// Hình camera do máy chủ phát, kèm khung quanh người được nhận diện.
/// Chỉ nhận ảnh khi khung này đang hiện trên màn hình, để đỡ tốn mạng.
class KhungCamera extends StatefulWidget {
  final DieuKhien dk;

  /// Tỉ lệ khung lúc chưa có hình. Điện thoại dùng khung thấp hơn để đỡ tốn chỗ.
  final double tyLeTrong;
  const KhungCamera(this.dk, {this.tyLeTrong = 4 / 3, super.key});
  @override
  State<KhungCamera> createState() => _KhungCameraState();
}

class _KhungCameraState extends State<KhungCamera> {
  WebSocketChannel? _luong;
  StreamSubscription<dynamic>? _nghe;
  Uint8List? _anh;

  @override
  void initState() {
    super.initState();
    widget.dk.addListener(_theoDoi);
    _theoDoi();
  }

  /// Có nguồn camera thì mở luồng, hết nguồn hoặc mất máy chủ thì đóng.
  void _theoDoi() {
    final nenMo = widget.dk.noiMayChu && widget.dk.coCamera;
    if (nenMo && _luong == null) {
      final l = _luong = widget.dk.ketNoi.moCamera();
      l.ready.ignore(); // Lỗi nối cũng báo qua luồng bên dưới.
      _nghe = l.stream.listen(
        (tin) {
          if (tin is List<int> && mounted) {
            setState(() => _anh = Uint8List.fromList(tin));
          }
        },
        onError: (_) => _dong(),
        onDone: _dong,
      );
    } else if (!nenMo && _luong != null) {
      _dong();
    }
  }

  void _dong() {
    _nghe?.cancel();
    _luong?.sink.close();
    _nghe = null;
    _luong = null;
    if (mounted) setState(() => _anh = null);
  }

  @override
  void dispose() {
    widget.dk.removeListener(_theoDoi);
    _nghe?.cancel();
    _luong?.sink.close();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final soNguoi = widget.dk.khungNguoi.length;
    return AspectRatio(
      aspectRatio: _anh == null ? widget.tyLeTrong : 4 / 3,
      child: ColoredBox(
        color: Mau.khungHinh,
        child: _anh == null
            ? const _ChuaCoHinh()
            : Stack(
                fit: StackFit.expand,
                children: [
                  Image.memory(_anh!, gaplessPlayback: true, fit: BoxFit.fill),
                  CustomPaint(painter: _VeKhung(widget.dk.khungNguoi)),
                  Positioned(
                    left: 12,
                    bottom: 12,
                    child: _Nhan(
                      _tenNguon[widget.dk.nguonCamera] ?? 'Camera',
                      const Color(0xB312303F),
                    ),
                  ),
                  if (soNguoi > 0)
                    Positioned(
                      right: 12,
                      bottom: 12,
                      child: _Nhan('Thấy $soNguoi người', Mau.nguyCap),
                    ),
                ],
              ),
      ),
    );
  }
}

class _ChuaCoHinh extends StatelessWidget {
  const _ChuaCoHinh();

  @override
  Widget build(BuildContext context) => const Center(
    child: Padding(
      padding: EdgeInsets.all(16),
      child: FittedBox(
        fit: BoxFit.scaleDown,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(Icons.videocam_off_outlined, size: 32, color: Mau.dat),
            SizedBox(height: 8),
            Text(
              'Chưa có hình camera',
              style: TextStyle(
                fontSize: 16,
                fontWeight: FontWeight.w500,
                color: Colors.white,
              ),
            ),
            SizedBox(height: 4),
            Text(
              'Mở website trên máy tính để phát hình.',
              style: TextStyle(fontSize: 14, color: Mau.dat),
            ),
          ],
        ),
      ),
    ),
  );
}

class _Nhan extends StatelessWidget {
  final String chu;
  final Color nen;
  const _Nhan(this.chu, this.nen);

  @override
  Widget build(BuildContext context) => DecoratedBox(
    decoration: BoxDecoration(
      color: nen,
      borderRadius: BorderRadius.circular(4),
    ),
    child: Padding(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
      child: Text(
        chu,
        style: const TextStyle(
          fontSize: 13,
          fontWeight: FontWeight.w500,
          color: Colors.white,
        ),
      ),
    ),
  );
}

class _VeKhung extends CustomPainter {
  final List<KhungNguoi> khung;
  _VeKhung(this.khung);

  @override
  void paint(Canvas canvas, Size s) {
    const mau = Color(0xFFFF4D3D);
    final but = Paint()
      ..color = mau
      ..style = PaintingStyle.stroke
      ..strokeWidth = 2.5;
    for (final k in khung) {
      final o = Rect.fromLTWH(
        k.x * s.width,
        k.y * s.height,
        k.rong * s.width,
        k.cao * s.height,
      );
      canvas.drawRect(o, but);
      final chu = TextPainter(
        text: TextSpan(
          text: 'Người ${(k.diem * 100).round()}%',
          style: const TextStyle(
            fontFamily: 'Roboto',
            fontSize: 12,
            fontWeight: FontWeight.w700,
            color: Color(0xFF3A0500),
          ),
        ),
        textDirection: TextDirection.ltr,
      )..layout();
      // Khung sát mép trên thì đặt nhãn vào trong khung.
      final tren = o.top >= chu.height + 4 ? o.top - chu.height - 4 : o.top;
      canvas.drawRect(
        Rect.fromLTWH(o.left - 1.25, tren, chu.width + 10, chu.height + 4),
        Paint()..color = mau,
      );
      chu.paint(canvas, Offset(o.left + 4, tren + 2));
      chu.dispose();
    }
  }

  @override
  bool shouldRepaint(_VeKhung cu) => cu.khung != khung;
}
