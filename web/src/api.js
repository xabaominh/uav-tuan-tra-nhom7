const KEY = 'uav-token'
export const getToken = () => localStorage.getItem(KEY)
export const setToken = (t) => (t ? localStorage.setItem(KEY, t) : localStorage.removeItem(KEY))

export async function api(path, { method = 'GET', body } = {}) {
  const res = await fetch('/api' + path, {
    method,
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${getToken()}` },
    body: body && JSON.stringify(body),
  })
  const data = await res.json().catch(() => ({}))
  if (res.status === 401 && path !== '/login') {
    setToken(null)
    location.reload()
  }
  if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Dữ liệu gửi lên không hợp lệ')
  return data
}

// Mở WebSocket và tự nối lại khi rớt. Trả về hàm đóng.
export function openSocket(onMessage) {
  let ws, timer, closed = false
  const connect = () => {
    ws = new WebSocket(`${location.origin.replace('http', 'ws')}/ws?token=${encodeURIComponent(getToken())}`)
    ws.onmessage = (e) => onMessage(JSON.parse(e.data))
    ws.onclose = () => {
      if (closed) return
      onMessage({ type: 'status', data: { online: false } })
      timer = setTimeout(connect, 2000)
    }
  }
  connect()
  return () => { closed = true; clearTimeout(timer); ws.close() }
}
