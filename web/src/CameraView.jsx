import { useEffect, useRef, useState } from 'react'
import { getToken } from './api.js'
import { SOURCE } from './labels.js'

// Hình camera do máy chủ phát lại, giống hình mà app và desktop nhận được
export default function CameraView({ camera, boxes, source, setSource }) {
  const canvas = useRef(null)
  const [live, setLive] = useState(false)

  useEffect(() => {
    let ws, timer, idle, closed = false
    const connect = () => {
      ws = new WebSocket(`${location.origin.replace('http', 'ws')}/ws/camera?token=${encodeURIComponent(getToken())}`)
      ws.binaryType = 'blob'
      ws.onmessage = async (e) => {
        const picture = await createImageBitmap(e.data).catch(() => null)
        if (closed || !picture || !canvas.current) return
        canvas.current.getContext('2d').drawImage(picture, 0, 0, 640, 480)
        picture.close()
        setLive(true)
        clearTimeout(idle)
        idle = setTimeout(() => setLive(false), 3000)
      }
      ws.onclose = () => { if (!closed) timer = setTimeout(connect, 2000) }
    }
    connect()
    return () => { closed = true; clearTimeout(timer); clearTimeout(idle); ws.close() }
  }, [])

  const choose = (e) => {
    const kind = e.target.value
    if (kind !== 'video') return setSource({ kind, force: true })
    const pick = Object.assign(document.createElement('input'), { type: 'file', accept: 'video/*' })
    pick.onchange = () => pick.files[0] && setSource({ kind, file: pick.files[0], force: true })
    pick.click()
  }

  return (
    <section>
      <div className="camera">
        <canvas ref={canvas} width="640" height="480" />
        {live && boxes.map(([x, y, w, h, score], i) => (
          <i key={i} style={{ left: `${x * 100}%`, top: `${y * 100}%`, width: `${w * 100}%`, height: `${h * 100}%` }}>
            <b>Người {Math.round(score * 100)}%</b>
          </i>
        ))}
        {live ? <span>{SOURCE[camera?.source] ?? 'Camera'}</span> : <p>Chưa có hình camera</p>}
      </div>
      <label className="inline">Trang này phát
        <select value={source.kind} onChange={choose}>
          <option value="3d">Camera ảo trong cảnh 3D</option>
          <option value="webcam">Webcam của máy này</option>
          <option value="video">Video có sẵn</option>
          <option value="off">Không phát</option>
        </select>
      </label>
      {camera?.on && source.kind !== 'off' && camera.source !== source.kind && (
        <p className="muted">
          Đang xem hình từ nguồn khác: {SOURCE[camera.source] ?? camera.source}.{' '}
          <button onClick={() => setSource({ ...source, force: true })}>Dùng hình của trang này</button>
        </p>
      )}
      {camera && !camera.detector && <p className="muted">Máy chủ chưa bật nhận diện người.</p>}
    </section>
  )
}
