import 'package:flutter/material.dart';

import '../dieu_khien.dart';
import 'camera.dart';
import 'chung.dart';

/// App điện thoại: xem trạng thái, ra lệnh nhanh, nhận cảnh báo.
class ManDienThoai extends StatefulWidget {
  final DieuKhien dk;
  const ManDienThoai(this.dk, {super.key});
  @override
  State<ManDienThoai> createState() => _ManDienThoaiState();
}

class _ManDienThoaiState extends State<ManDienThoai> with NgheThongBao {
  @override
  DieuKhien get dk => widget.dk;
  int _the = 0;

  @override
  void dispose() {
    super.dispose();
    dk.dispose();
  }

  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: dk,
    builder: (context, _) => Scaffold(
      appBar: AppBar(
        title: Text(_the == 0 ? 'Điều khiển' : 'Cảnh báo'),
        actions: [NhanKetNoi(dk), NutDangXuat(dk)],
      ),
      body: _the == 0 ? _dieuKhien(context) : DsCanhBao(dk),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _the,
        onDestinationSelected: (i) => setState(() => _the = i),
        destinations: [
          const NavigationDestination(
            icon: Icon(Icons.flight),
            label: 'Điều khiển',
          ),
          NavigationDestination(
            icon: Badge.count(
              count: dk.soChuaXem,
              isLabelVisible: dk.soChuaXem > 0,
              child: const Icon(Icons.notifications),
            ),
            label: 'Cảnh báo',
          ),
        ],
      ),
    ),
  );

  Widget _dieuKhien(BuildContext context) {
    final d = dk.moiNhat;
    final khanCap = d?.trangThai == 'EMERGENCY';
    Widget nut(String chu, IconData hinh, String loai) =>
        FilledButton.tonalIcon(
          onPressed: dk.raLenhDuoc && !khanCap
              ? () => dk.lenh(loai, chu)
              : null,
          icon: Icon(hinh),
          label: Text(chu),
          style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(52)),
        );
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        KhungCamera(dk),
        const SizedBox(height: 12),
        Text('Trạng thái', style: Theme.of(context).textTheme.bodySmall),
        Text(
          d?.tenHienThi ?? 'Chưa có dữ liệu',
          style: Theme.of(context).textTheme.headlineMedium
              ?.copyWith(color: khanCap ? mauMucDo('critical') : null),
        ),
        const SizedBox(height: 12),
        GridView.count(
          crossAxisCount: 2,
          mainAxisSpacing: 8,
          crossAxisSpacing: 8,
          childAspectRatio: 2.1,
          shrinkWrap: true,
          physics: const NeverScrollableScrollPhysics(),
          children: cacOSoLieu(d),
        ),
        const SizedBox(height: 16),
        nut('Cất cánh', Icons.flight_takeoff, 'TAKEOFF'),
        const SizedBox(height: 8),
        nut('Tuần tra', Icons.route, 'START_PATROL'),
        const SizedBox(height: 8),
        nut('Quay về', Icons.home, 'RTL'),
        const SizedBox(height: 8),
        nut('Hạ cánh', Icons.flight_land, 'LAND'),
        const SizedBox(height: 16),
        if (khanCap)
          FilledButton(
            onPressed: dk.raLenhDuoc
                ? () => dk.lenh('RESET', 'Xác nhận an toàn')
                : null,
            style: FilledButton.styleFrom(
              minimumSize: const Size.fromHeight(56),
            ),
            child: const Text('Đã an toàn, cho UAV về trạng thái chờ'),
          )
        else
          // Giữ nút để tránh chạm nhầm làm UAV tắt động cơ giữa trời.
          FilledButton(
            onPressed: dk.noiMayChu ? () {} : null,
            onLongPress: dk.noiMayChu
                ? () => dk.lenh('ESTOP', 'Dừng khẩn cấp')
                : null,
            style: FilledButton.styleFrom(
              minimumSize: const Size.fromHeight(56),
              backgroundColor: mauMucDo('critical'),
              foregroundColor: Colors.white,
            ),
            child: const Text('Giữ để dừng khẩn cấp'),
          ),
      ],
    );
  }
}
