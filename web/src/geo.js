// Nơi xuất phát, trùng với HOME_LAT, HOME_LON trong firmware/config.h
export const HOME = { lat: 21.0639, lon: 105.7879 }
const M = 111320
const COS = Math.cos((HOME.lat * Math.PI) / 180)

// Đổi toạ độ sang mét trong cảnh 3D: x hướng đông, z hướng nam
export const toScene = (p) => ({ x: (p.lon - HOME.lon) * M * COS, z: -(p.lat - HOME.lat) * M })

// Khoảng cách từ điểm tới đoạn thẳng a-b
export function distToSegment(p, a, b) {
  const dx = b.x - a.x, dz = b.z - a.z
  const len = dx * dx + dz * dz
  const t = len ? Math.max(0, Math.min(1, ((p.x - a.x) * dx + (p.z - a.z) * dz) / len)) : 0
  return Math.hypot(p.x - a.x - t * dx, p.z - a.z - t * dz)
}
