import 'dart:async';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:web_socket_channel/web_socket_channel.dart';

import '../dieu_khien.dart';
import '../mo_hinh.dart';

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
  const KhungCamera(this.dk, {super.key});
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
  Widget build(BuildContext context) => ClipRRect(
    borderRadius: BorderRadius.circular(12),
    child: AspectRatio(
      aspectRatio: 4 / 3,
      child: ColoredBox(
        color: const Color(0xFF1D2623),
        child: _anh == null
            ? const Center(
                child: Text(
                  'Chưa có hình camera.\nHãy mở website trên máy tính.',
                  textAlign: TextAlign.center,
                  style: TextStyle(color: Colors.white),
                ),
              )
            : Stack(
                fit: StackFit.expand,
                children: [
                  Image.memory(_anh!, gaplessPlayback: true, fit: BoxFit.fill),
                  CustomPaint(painter: _VeKhung(widget.dk.khungNguoi)),
                  Positioned(
                    left: 8,
                    bottom: 8,
                    child: ColoredBox(
                      color: Colors.black54,
                      child: Padding(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 8,
                          vertical: 2,
                        ),
                        child: Text(
                          _tenNguon[widget.dk.nguonCamera] ?? 'Camera',
                          style: const TextStyle(color: Colors.white),
                        ),
                      ),
                    ),
                  ),
                ],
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
    final but = Paint()
      ..color = const Color(0xFFFF4D3D)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 2;
    for (final k in khung) {
      canvas.drawRect(
        Rect.fromLTWH(
          k.x * s.width,
          k.y * s.height,
          k.rong * s.width,
          k.cao * s.height,
        ),
        but,
      );
    }
  }

  @override
  bool shouldRepaint(_VeKhung cu) => cu.khung != khung;
}
