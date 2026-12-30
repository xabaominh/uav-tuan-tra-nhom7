export const STATE = {
  IDLE: 'Đang chờ', TAKEOFF: 'Cất cánh', PATROL: 'Tuần tra', AVOID: 'Tránh vật cản',
  MANUAL: 'Lái tay', RTL: 'Quay về', LAND: 'Hạ cánh', EMERGENCY: 'Khẩn cấp',
}
export const COMMAND = {
  TAKEOFF: 'Cất cánh', START_PATROL: 'Tuần tra tiếp', RTL: 'Quay về', LAND: 'Hạ cánh',
  ESTOP: 'Dừng khẩn cấp', RESET: 'Xóa khẩn cấp', MISSION: 'Giao lộ trình',
}
export const LEVEL = { info: 'Thông tin', warning: 'Cảnh báo', critical: 'Nghiêm trọng' }
export const time = (ts) => (ts ? new Date(ts * 1000).toLocaleString('vi-VN') : '')
export const SOURCE = { '3d': 'Camera mô phỏng', webots: 'Camera mô phỏng Webots', webcam: 'Webcam', video: 'Video có sẵn' }
export const FOUND_BY = { pir: 'Do cảm biến PIR', camera: 'Do camera', 'pir+camera': 'Cả PIR và camera' }
export const SITUATION = { person: 'Thả người phía trước', obstacle: 'Tạo vật cản', low_battery: 'Làm pin yếu', wind: 'Gió mạnh 8 m/s', gps_lost: 'Mất sóng GPS', clear: 'Xóa tình huống' }
