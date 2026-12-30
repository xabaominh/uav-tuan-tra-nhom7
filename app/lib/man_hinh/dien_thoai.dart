import 'package:flutter/material.dart';

import '../dieu_khien.dart';
import 'camera.dart';
import 'chung.dart';
import 'giao_dien.dart';
import 'hanh_trinh.dart';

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
  VoidCallback? get xemCanhBao => _the == 1 ? null : () => _doiThe(1);

  void _doiThe(int i) {
    if (mounted) setState(() => _the = i);
  }

  @override
  void dispose() {
    super.dispose();
    dk.dispose();
  }

  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: dk,
    builder: (context, _) {
      final co = MediaQuery.sizeOf(context);
      final ngang = co.width > co.height && co.width >= 600;
      final nenThanh = mauKetNoi(dk);
      return Scaffold(
        appBar: AppBar(
          toolbarHeight: ngang ? 48 : 56,
          backgroundColor: nenThanh,
          foregroundColor: nenThanh == null ? null : Colors.white,
          title: NhanKetNoi(dk),
          actions: [NutDangXuat(dk), const SizedBox(width: 4)],
        ),
        body: ngang ? _manNgang() : _manDoc(),
        bottomNavigationBar: ngang
            ? null
            : Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  _nutKhanCap(),
                  NavigationBar(
                    selectedIndex: _the,
                    onDestinationSelected: _doiThe,
                    destinations: [
                      const NavigationDestination(
                        icon: Icon(Icons.flight),
                        label: 'Điều khiển',
                      ),
                      NavigationDestination(icon: _chuong(), label: 'Cảnh báo'),
                    ],
                  ),
                ],
              ),
      );
    },
  );

  Widget _chuong() => Badge.count(
    count: dk.soChuaXem,
    isLabelVisible: dk.soChuaXem > 0,
    backgroundColor: Mau.nguyCap,
    child: const Icon(Icons.notifications),
  );

  /// Luôn nằm ngoài phần cuộn để lúc nào cũng bấm được.
  Widget _nutKhanCap() => DecoratedBox(
    decoration: const BoxDecoration(
      color: Colors.white,
      border: Border(top: BorderSide(color: Mau.vien)),
    ),
    child: Padding(
      padding: const EdgeInsets.fromLTRB(16, 10, 16, 6),
      child: NutKhanCap(dk, dk.lenh, phaiGiu: true),
    ),
  );

  Widget _manDoc() => _the == 1
      ? DsCanhBao(dk)
      : ListView(
          children: [
            KhungCamera(dk, tyLeTrong: 5 / 2),
            ..._bangDieuKhien(),
          ],
        );

  /// Cầm ngang: hình camera bên trái, điều khiển bên phải dưới ngón cái.
  Widget _manNgang() => SafeArea(
    top: false,
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        NavigationRail(
          selectedIndex: _the,
          onDestinationSelected: _doiThe,
          labelType: NavigationRailLabelType.all,
          destinations: [
            const NavigationRailDestination(
              icon: Icon(Icons.flight),
              label: Text('Điều khiển'),
            ),
            NavigationRailDestination(
              icon: _chuong(),
              label: const Text('Cảnh báo'),
            ),
          ],
        ),
        Expanded(
          child: _the == 1 ? DsCanhBao(dk) : Center(child: KhungCamera(dk)),
        ),
        SizedBox(
          width: 340,
          child: Column(
            children: [
              Expanded(child: ListView(children: _bangDieuKhien(caoHinh: 52))),
              _nutKhanCap(),
            ],
          ),
        ),
      ],
    ),
  );

  List<Widget> _bangDieuKhien({double caoHinh = 76}) => [
    HanhTrinh(dk, chieuCao: caoHinh),
    Padding(
      padding: const EdgeInsets.fromLTRB(16, 12, 16, 16),
      child: HangLenh(dk, dk.lenh),
    ),
    Padding(
      padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
      child: Row(
        spacing: 12,
        children: [for (final l in cacDaiLuong) Expanded(child: SoDo(l, dk))],
      ),
    ),
  ];
}
