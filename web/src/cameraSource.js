// Lấy ảnh từ camera ảo, webcam hoặc video rồi gửi lên máy chủ dưới dạng JPEG.
import { getToken } from './api.js'

const FPS = 10
const W = 640, H = 480

// Trình duyệt làm chậm đồng hồ của tab bị che, còn đồng hồ trong Worker thì không
function ticker(fn) {
  const code = URL.createObjectURL(new Blob([`setInterval(() => postMessage(0), ${1000 / FPS})`], { type: 'text/javascript' }))
  const w = new Worker(code)
  w.onmessage = fn
  return () => { w.terminate(); URL.revokeObjectURL(code) }
}

async function openPicture(kind, file) {
  if (kind === '3d') {
    const [THREE, { getWorld }] = await Promise.all([import('three'), import('./world.js')])
    const world = getWorld()
    const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true })
    renderer.shadowMap.enabled = true
    renderer.setSize(W, H, false)
    return {
      canvas: renderer.domElement,
      draw: () => { world.step(); renderer.render(world.scene, world.uavCamera); return true },
      close: () => renderer.dispose(),
    }
  }
  const video = document.createElement('video')
  Object.assign(video, { muted: true, loop: true, playsInline: true })
  let close
  if (kind === 'webcam') {
    if (!navigator.mediaDevices) throw new Error('Webcam chỉ mở được khi vào website bằng http://localhost:8000')
    const stream = await navigator.mediaDevices.getUserMedia({ video: { width: W, height: H } })
      .catch(() => { throw new Error('Không mở được webcam. Hãy cho phép trình duyệt dùng camera.') })
    video.srcObject = stream
    close = () => stream.getTracks().forEach((t) => t.stop())
  } else {
    const url = URL.createObjectURL(file)
    video.src = url
    close = () => { video.pause(); URL.revokeObjectURL(url) }
  }
  await video.play().catch(() => { close(); throw new Error('Không phát được video này. Hãy dùng tệp MP4 (H.264).') })
  const canvas = Object.assign(document.createElement('canvas'), { width: W, height: H })
  const g = canvas.getContext('2d')
  return {
    canvas, close,
    draw: () => {
      if (!video.videoWidth) return false
      const k = Math.min(W / video.videoWidth, H / video.videoHeight)
      const w = video.videoWidth * k, h = video.videoHeight * k
      g.fillStyle = '#000'
      g.fillRect(0, 0, W, H)
      g.drawImage(video, (W - w) / 2, (H - h) / 2, w, h)
      return true
    },
  }
}

// force: người dùng tự chọn nguồn nên giành quyền phát từ máy khác. Trả về hàm dừng.
export function startSource({ kind, file, force }, onError) {
  let stopped = false, ws, timer, picture, stopTicker, busy = false
  const connect = () => {
    const q = new URLSearchParams({ token: getToken(), source: kind, force: force ? '1' : '0' })
    ws = new WebSocket(`${location.origin.replace('http', 'ws')}/ws/camera/in?${q}`)
    force = false          // chỉ giành một lần, tránh hai máy giành qua lại
    ws.onclose = () => { if (!stopped) timer = setTimeout(connect, 4000) }
  }
  openPicture(kind, file).then((p) => {
    if (stopped) return p.close()
    picture = p
    connect()
    stopTicker = ticker(() => {
      if (busy || ws.readyState !== WebSocket.OPEN || ws.bufferedAmount > 300_000 || !p.draw()) return
      busy = true
      p.canvas.toBlob((b) => {
        busy = false
        if (b && ws.readyState === WebSocket.OPEN) ws.send(b)
      }, 'image/jpeg', 0.75)
    })
  }).catch((e) => {
    console.error(e)
    if (!stopped) onError(kind === '3d' ? 'Trình duyệt này không dựng được camera ảo. Hãy chọn webcam hoặc video.' : e.message)
  })
  return () => { stopped = true; clearTimeout(timer); stopTicker?.(); ws?.close(); picture?.close() }
}
