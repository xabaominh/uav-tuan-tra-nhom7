"""Dựng nhà và cây từ canh.json, cùng vị trí với cảnh 3D trên website.

Mọi nhà cùng màu và mọi cây được gộp thành vài khối lưới, để máy có card đồ họa yếu vẫn vẽ nhanh.
"""
import json
import math

WALLS = ["0.79 0.69 0.51", "0.69 0.57 0.39", "0.62 0.67 0.69", "0.77 0.61 0.48"]
ROOF, TRUNK, CROWN = "0.39 0.09 0.05", "0.15 0.07 0.02", "0.05 0.19 0.045"


def distance_to_segment(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = dx * dx + dy * dy
    t = 0 if not length else min(1, max(0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


class Mesh:
    def __init__(self, color):
        self.color, self.points, self.faces = color, [], []

    def ring(self, x, y, z, rx, ry, sides, turn=0.0):
        """Thêm một vòng đỉnh, trả về chỉ số các đỉnh."""
        first = len(self.points)
        for i in range(sides):
            a = turn + 2 * math.pi * i / sides
            self.points.append((x + rx * math.cos(a), y + ry * math.sin(a), z))
        return list(range(first, first + sides))

    def join(self, low, high):
        for i in range(len(low)):
            j = (i + 1) % len(low)
            self.faces.append((low[i], low[j], high[j], high[i]))

    def cap(self, ring, x, y, z):
        top = len(self.points)
        self.points.append((x, y, z))
        for i in range(len(ring)):
            self.faces.append((ring[i], ring[(i + 1) % len(ring)], top))

    def text(self):
        points = ", ".join(f"{x:.2f} {y:.2f} {z:.2f}" for x, y, z in self.points)
        faces = ", ".join(" ".join(map(str, f)) + " -1" for f in self.faces)
        return (f"Shape {{ appearance PBRAppearance {{ baseColor {self.color} roughness 1 metalness 0 }} "
                f"geometry IndexedFaceSet {{ coord Coordinate {{ point [ {points} ] }} coordIndex [ {faces} ] }} }}")


class Canh:
    def __init__(self, robot, path):
        data = json.loads(path.read_text(encoding="utf-8"))
        self.houses, self.trees = data["nha"], data["cay"]
        self.children = robot.getFromDef("CANH").getField("children")
        self.key = None

    def place(self, route, people):
        """Chừa trống quanh nơi xuất phát, dọc lộ trình và quanh người."""
        key = (tuple(route), tuple(people))
        if key == self.key:
            return
        self.key = key
        line = [(0, 0), *route, (0, 0)]

        def clear(p, gap):
            return (math.hypot(*p) > gap + 8
                    and all(math.hypot(p[0] - q[0], p[1] - q[1]) > gap + 6 for q in people)
                    and all(distance_to_segment(p, a, b) > gap for a, b in zip(line, line[1:])))

        walls = [Mesh(c) for c in WALLS]
        roof, trunk, crown = Mesh(ROOF), Mesh(TRUNK), Mesh(CROWN)
        r = math.sqrt(0.5)       # vòng 4 đỉnh bán kính này là hình vuông cạnh 1
        for i, h in enumerate(self.houses):
            x, y, w, d, top = h["dong"], h["bac"], h["rong_dong"], h["rong_bac"], h["cao"]
            if not clear((x, y), 9):
                continue
            m = walls[i % len(walls)]
            m.join(m.ring(x, y, 0, w * r, d * r, 4, math.pi / 4), m.ring(x, y, top, w * r, d * r, 4, math.pi / 4))
            roof.cap(roof.ring(x, y, top, w * 0.78, d * 0.78, 4, math.pi / 4), x, y, top + 1.8)
        for t in self.trees:
            x, y, s = t["dong"], t["bac"], t["ti_le"]
            if not clear((x, y), 4):
                continue
            trunk.join(trunk.ring(x, y, 0, 0.2 * s, 0.2 * s, 5), trunk.ring(x, y, 1.7 * s, 0.16 * s, 0.16 * s, 5))
            low = crown.ring(x, y, 1.5 * s, 0.7 * s, 0.7 * s, 6)
            middle = crown.ring(x, y, 2.6 * s, 1.5 * s, 1.5 * s, 6, 0.5)
            high = crown.ring(x, y, 3.7 * s, 0.9 * s, 0.9 * s, 6)
            crown.join(low, middle)
            crown.join(middle, high)
            crown.cap(high, x, y, 4.3 * s)

        while self.children.getCount():
            self.children.removeMF(-1)
        for m in (*walls, roof, trunk, crown):
            if m.faces:
                self.children.importMFNodeFromString(-1, m.text())
