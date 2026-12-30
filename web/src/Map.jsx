import { useEffect, useRef } from 'react'
import L from 'leaflet'
import * as geo from './geo.js'

const ll = (p) => [p.lat, p.lon]
const HOME = ll(geo.HOME)

// points: các điểm lộ trình; track: đường đã bay; uav: telemetry mới nhất; onPick: bấm để thêm điểm; fitTrack: phóng tới đường bay
export default function Map({ points = [], track = [], uav, onPick, fitTrack }) {
  const el = useRef(null)
  const ctx = useRef(null)
  const pick = useRef(onPick)
  useEffect(() => { pick.current = onPick })

  useEffect(() => {
    const map = L.map(el.current).setView(HOME, 17)
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19, attribution: '&copy; OpenStreetMap',
    }).addTo(map)
    map.on('click', (e) => pick.current?.({ lat: e.latlng.lat, lon: e.latlng.lng }))
    ctx.current = {
      map,
      plan: L.layerGroup().addTo(map),
      path: L.polyline([], { color: '#0b6e4f', weight: 3 }).addTo(map),
      uav: null,
    }
    return () => {
      map._animatingZoom = false      // Leaflet 1.9 không hủy hẹn giờ phóng to, để nguyên thì nó chạy tiếp trên bản đồ đã gỡ
      map.remove()
    }
  }, [])

  useEffect(() => {
    const { plan, map } = ctx.current
    plan.clearLayers()
    if (!points.length) return
    L.polyline(points.map(ll), { color: '#c2410c', weight: 2, dashArray: '6 6' }).addTo(plan)
    points.forEach((p, i) =>
      L.marker(ll(p), { icon: L.divIcon({ className: 'wp', html: String(i + 1), iconSize: [24, 24] }) }).addTo(plan))
    if (!pick.current) map.fitBounds(L.latLngBounds([HOME, ...points.map(ll)]).pad(0.3))
  }, [points])

  useEffect(() => {
    const { path, map } = ctx.current
    path.setLatLngs(track.map(ll))
    if (fitTrack && track.length) map.fitBounds(path.getBounds().pad(0.3))
  }, [track, fitTrack])

  useEffect(() => {
    const c = ctx.current
    if (uav?.lat == null) return
    if (!c.uav) {
      const html = '<svg viewBox="0 0 24 24" width="34" height="34"><path d="M12 2l7 19-7-4-7 4z" fill="#0b6e4f" stroke="#fff" stroke-width="1.5"/></svg>'
      c.uav = L.marker(ll(uav), { icon: L.divIcon({ className: 'uav', html, iconSize: [34, 34] }), zIndexOffset: 1000 }).addTo(c.map)
    }
    c.uav.setLatLng(ll(uav))
    const svg = c.uav.getElement()?.querySelector('svg')
    if (svg) svg.style.transform = `rotate(${uav.heading ?? 0}deg)`
  }, [uav])

  return <div className="map" ref={el} />
}
