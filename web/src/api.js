const KEY = 'uav-token'
export const getToken = () => localStorage.getItem(KEY)
export const setToken = (t) => (t ? localStorage.setItem(KEY, t) : localStorage.removeItem(KEY))

export async function api(path, { method = 'GET', body } = {}) {
  const res = await fetch('/api' + path, {
    method,
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${getToken()}` },
    body: body && JSON.stringify(body),
  }).catch(() => { throw new Error('Không kết nối được máy chủ') })
  const data = await res.json().catch(() => ({}))
  if (res.status === 401 && path !== '/login') {
    setToken(null)
    location.reload()
  }
  if (res.status >= 500) throw new Error('Máy chủ gặp lỗi, hãy thử lại')
  if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Dữ liệu gửi lên không hợp lệ')
  return data
}

// Mở WebSocket và tự nối lại khi rớt. onReopen chạy mỗi lần nối lại được. Trả về hàm đóng.
export function openSocket(onMessage, onReopen) {
  let ws, timer, closed = false, lost = false
  const connect = () => {
    let opened = false
    ws = new WebSocket(`${location.origin.replace('http', 'ws')}/ws?token=${encodeURIComponent(getToken())}`)
    ws.onopen = () => { opened = true; if (lost) onReopen(); lost = false }
    ws.onmessage = (e) => onMessage(JSON.parse(e.data))
    ws.onclose = () => {
      if (closed) return
      lost = true
      onMessage({ type: 'status', data: { online: false } })
      timer = setTimeout(connect, 2000)
      // Trình duyệt không cho biết vì sao bị từ chối. Nếu do phiên hết hạn thì api() đưa về trang đăng nhập
      if (!opened) api('/uavs').catch(() => {})
    }
  }
  connect()
  return () => { closed = true; clearTimeout(timer); ws.close() }
}
