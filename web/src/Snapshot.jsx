import { useEffect, useState } from 'react'
import { getToken } from './api.js'

// Ảnh chụp kèm cảnh báo. Ảnh cần token nên phải tải bằng fetch
export default function Snapshot({ id }) {
  const [url, setUrl] = useState(null)
  const [open, setOpen] = useState(false)
  useEffect(() => {
    let link, gone = false
    fetch(`/api/alerts/${id}/snapshot`, { headers: { Authorization: `Bearer ${getToken()}` } })
      .then((r) => (r.ok ? r.blob() : null))
      .then((b) => { if (b && !gone) setUrl(link = URL.createObjectURL(b)) })
      .catch(() => {})
    return () => { gone = true; if (link) URL.revokeObjectURL(link) }
  }, [id])
  if (!url) return null
  return (
    <>
      <button className="thumb" onClick={() => setOpen(true)} aria-label="Xem ảnh lớn"><img src={url} alt="Ảnh camera lúc cảnh báo" /></button>
      {open && <button className="lightbox" onClick={() => setOpen(false)} aria-label="Đóng ảnh" autoFocus><img src={url} alt="Ảnh camera lúc cảnh báo" /></button>}
    </>
  )
}
