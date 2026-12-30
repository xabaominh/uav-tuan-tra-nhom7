import { useCallback, useEffect, useRef, useState } from 'react'
import { api, getToken, openSocket, setToken } from './api.js'
import { startSource } from './cameraSource.js'
import CameraView from './CameraView.jsx'
import { COMMAND, FOUND_BY, LEVEL, SITUATION, STATE, time } from './labels.js'
import Map from './Map.jsx'
import Snapshot from './Snapshot.jsx'
import View3D from './View3D.jsx'

const ACK_TIMEOUT = 5000    // mili giây chờ UAV trả lời một lệnh

// Danh sách tải một lần khi mở trang. list là null khi chưa có dữ liệu
function useList(path) {
  const [list, setList] = useState(null)
  const [error, setError] = useState('')
  const load = useCallback(() => api(path).then((l) => { setList(l); setError('') }, (e) => setError(e.message)), [path])
  useEffect(() => { load() }, [load])
  return { list, error, load }
}

// Nói rõ danh sách trống vì chưa có gì, đang tải hay không tải được
function Empty({ list, error, children }) {
  if (error) return <p className="error" role="alert">Không tải được: {error}</p>
  if (!list) return <p className="muted">Đang tải...</p>
  return list.length === 0 && <p className="muted">{children}</p>
}

const withWorld = (fn) => import('./world.js').then(({ getWorld }) => fn(getWorld())).catch(() => {})

export default function App() {
  const [logged, setLogged] = useState(!!getToken())
  return logged ? <Dashboard /> : <Login onDone={() => setLogged(true)} />
}

function Login({ onDone }) {
  const [error, setError] = useState('')
  const submit = async (e) => {
    e.preventDefault()
    const f = new FormData(e.target)
    try {
      const r = await api('/login', { method: 'POST', body: Object.fromEntries(f) })
      setToken(r.token)
      onDone()
    } catch (err) { setError(err.message) }
  }
  return (
    <form className="login" onSubmit={submit}>
      <h1>UAV tuần tra</h1>
      <label>Tên đăng nhập<input name="username" autoComplete="username" required autoFocus /></label>
      <label>Mật khẩu<input name="password" type="password" autoComplete="current-password" required /></label>
      {error && <p className="error" role="alert">{error}</p>}
      <button className="primary">Đăng nhập</button>
    </form>
  )
}

const TABS = { live: 'Giám sát', missions: 'Lộ trình', alerts: 'Cảnh báo', history: 'Lịch sử' }

function Dashboard() {
  const [tab, setTab] = useState('live')
  const [uav, setUav] = useState(null)          // {id, name}
  const [online, setOnline] = useState(false)
  const [tele, setTele] = useState(null)
  const [track, setTrack] = useState([])
  const [alerts, setAlerts] = useState(null)    // null: chưa tải được lần nào
  const [mission, setMission] = useState(null)  // lộ trình vừa giao
  const [notice, setNotice] = useState(null)
  const [camera, setCamera] = useState(null)    // {on, source, detector}
  const [boxes, setBoxes] = useState([])        // khung quanh người trong ảnh
  const [source, setSource] = useState({ kind: '3d' })
  const pending = useRef({})                    // cmd_id -> {name, onOk, timer}, chờ UAV trả lời
  const early = useRef({})                      // trả lời tới trước khi máy chủ báo cmd_id
  const warn = useCallback((e) => setNotice({ bad: true, text: e.message }), [])

  const markAcked = useCallback((id) => setAlerts((a) => a?.map((x) => (x.id === id ? { ...x, acked: true } : x)) ?? a), [])

  const settle = useCallback((id, ack) => {
    const p = pending.current[id]
    delete pending.current[id]
    clearTimeout(p.timer)
    if (ack.ok) p.onOk?.()
    setNotice(ack.ok ? { text: `${p.name}: UAV đã nhận lệnh` } : { bad: true, text: `${p.name}: ${ack.reason}` })
  }, [])

  useEffect(() => {
    const load = () => {
      api('/uavs').then(async ([u]) => {
        setUav(u)
        const s = await api(`/uavs/${u.id}/state`)
        setOnline(s.online)
        if (s.state) setTele(s)
        setMission(s.mission)
      }).catch(warn)
      // Giữ cảnh báo vừa tới qua WebSocket trong lúc chờ danh sách
      api('/alerts').then((list) => setAlerts((a) => [...(a ?? []).filter((x) => x.id > (list[0]?.id ?? 0)), ...list])).catch(warn)
    }
    load()
    let prev = null, stale
    const seen = new Set()
    return openSocket(({ type, data }) => {
      if (type === 'status') setOnline(data.online)
      if (type === 'telemetry') {
        setTele(data)
        if (data.wpCount === 0) setMission(null)   // UAV khởi động lại nên không còn lộ trình
        if (data.state !== 'IDLE') setTrack((t) => (prev === 'IDLE' ? [data] : [...t.slice(-2000), data]))
        prev = data.state
      }
      if (type === 'alert') {
        // Máy chủ gửi lại cùng id khi cảnh báo có thêm ảnh hoặc thêm nguồn phát hiện
        setAlerts((a) => (a?.some((x) => x.id === data.id) ? a.map((x) => (x.id === data.id ? data : x)) : [data, ...(a ?? [])]))
        if (!seen.has(data.id)) setNotice({ bad: data.level !== 'info', text: data.message })
        seen.add(data.id)
      }
      if (type === 'alert_acked') markAcked(data.id)
      if (type === 'mission') setMission(data)       // có thể do trang khác giao
      if (type === 'camera') { setCamera(data); if (!data.on) setBoxes([]) }
      if (type === 'detection') {
        setBoxes(data.boxes)
        clearTimeout(stale)
        stale = setTimeout(() => setBoxes([]), 1000)   // khung cũ không còn khớp với hình
      }
      if (type === 'ack') {
        if (pending.current[data.cmd_id]) settle(data.cmd_id, data)
        else early.current = { [data.cmd_id]: data }
      }
    }, load)     // lúc mất kết nối có thể đã có cảnh báo hoặc lộ trình mới
  }, [settle, warn, markAcked])

  // Camera chạy ở mọi thẻ của trang, để app và desktop vẫn có hình
  useEffect(() => {
    if (source.kind === 'off') return
    return startSource(source, (text) => setNotice({ bad: true, text }))
  }, [source])
  useEffect(() => { if (tele) withWorld((w) => w.setTelemetry(tele)) }, [tele])
  useEffect(() => { withWorld((w) => w.setRoute(mission?.points)) }, [mission])

  useEffect(() => {
    if (!notice) return
    const t = setTimeout(() => setNotice(null), 6000)
    return () => clearTimeout(t)
  }, [notice])

  const send = useCallback(async (path, body, name, onOk) => {
    try {
      const r = await api(`/uavs/${uav.id}${path}`, { method: 'POST', body })
      const timer = setTimeout(() => setNotice({ bad: true, text: `${name}: UAV chưa trả lời, có thể chưa nhận được lệnh` }), ACK_TIMEOUT)
      pending.current[r.cmd_id] = { name, onOk, timer }
      if (early.current[r.cmd_id]) settle(r.cmd_id, early.current[r.cmd_id])
    } catch (e) { warn(e) }
  }, [uav, settle, warn])
  const command = (type) => send('/command', { type, params: {} }, COMMAND[type])
  const assign = (m) => send('/mission', { mission_id: m.id }, `Giao lộ trình ${m.name}`, () => { setMission(m); setTab('live') })
  const situation = (action) =>
    api(`/uavs/${uav.id}/sim`, { method: 'POST', body: { action } }).catch(warn)
  const ack = (id) => api(`/alerts/${id}/ack`, { method: 'POST' }).then(() => markAcked(id), warn)
  const logout = async () => { await api('/logout', { method: 'POST' }).catch(() => {}); setToken(null); location.reload() }
  const waiting = alerts?.filter((a) => !a.acked && a.level !== 'info').length

  return (
    <>
      <header>
        <strong>{uav?.name ?? 'UAV tuần tra'}</strong>
        <span className={online ? 'link on' : 'link'}>{online ? 'Đang kết nối' : 'Mất kết nối'}</span>
        <nav>
          {Object.entries(TABS).map(([k, v]) => (
            <button key={k} aria-current={tab === k ? 'page' : undefined} onClick={() => setTab(k)}>
              {v}{k === 'alerts' && waiting > 0 && <b className="count">{waiting}</b>}
            </button>
          ))}
        </nav>
        <button className="plain" onClick={logout}>Đăng xuất</button>
      </header>
      {notice && <div className={notice.bad ? 'notice bad' : 'notice'} role="status">{notice.text}</div>}
      <main>
        {tab === 'live' && <Live {...{ tele, online, track, mission, command, alerts, camera, boxes, source, setSource }} situation={uav?.sim ? situation : null} />}
        {tab === 'missions' && <Missions assign={assign} />}
        {tab === 'alerts' && <Alerts alerts={alerts} ack={ack} />}
        {tab === 'history' && <History />}
      </main>
    </>
  )
}

function Live({ tele, online, track, mission, command, alerts, camera, boxes, source, setSource, situation }) {
  const [view, setView] = useState('map')
  const s = online ? tele?.state : null
  const flying = s && !['IDLE', 'EMERGENCY'].includes(s)
  const num = (v, unit) => (v == null ? 'Chưa có' : `${v} ${unit}`)
  return (
    <div className="split">
      <div className="stage">
        {view === 'map' ? <Map points={mission?.points} track={track} uav={tele} /> : <View3D />}
        <div className="switch" role="group" aria-label="Cách xem">
          <button aria-pressed={view === 'map'} onClick={() => setView('map')}>Bản đồ</button>
          <button aria-pressed={view === '3d'} onClick={() => setView('3d')}>Cảnh 3D</button>
        </div>
      </div>
      <aside>
        <CameraView {...{ camera, boxes, source, setSource }} />
        <section className={s === 'EMERGENCY' ? 'state danger' : 'state'}>
          <small>Trạng thái</small>
          <h2>{s ? STATE[s] ?? s : 'Không có tín hiệu'}</h2>
          {tele?.wpCount > 0 && <p>Đã qua {tele.wp}/{tele.wpCount} điểm tuần tra</p>}
        </section>
        <dl>
          <div className={tele?.battery < 20 ? 'low' : ''}><dt>Pin</dt><dd>{num(tele?.battery, '%')}</dd></div>
          <div><dt>Độ cao</dt><dd>{num(tele?.alt, 'm')}</dd></div>
          <div><dt>Tốc độ</dt><dd>{num(tele?.speed, 'm/s')}</dd></div>
          <div className={tele?.distance < 80 ? 'low' : ''}><dt>Vật cản</dt><dd>{num(tele?.distance, 'cm')}</dd></div>
          <div className={tele?.gps === false ? 'low' : ''}><dt>GPS</dt><dd>{tele?.gps == null ? '–' : tele.gps ? `${tele.sats} vệ tinh` : 'Mất'}</dd></div>
          <div><dt>Nghiêng</dt><dd>{num(tele?.roll == null ? null : Math.round(Math.hypot(tele.roll, tele.pitch)), '°')}</dd></div>
        </dl>
        <div className="commands">
          <button className="primary" disabled={s !== 'IDLE'} onClick={() => command('TAKEOFF')}>Cất cánh</button>
          <button disabled={s !== 'MANUAL'} onClick={() => command('START_PATROL')}>Tuần tra tiếp</button>
          <button disabled={!flying || s === 'RTL'} onClick={() => command('RTL')}>Quay về</button>
          <button disabled={!flying || s === 'LAND'} onClick={() => command('LAND')}>Hạ cánh</button>
          {s === 'EMERGENCY'
            ? <button className="wide" onClick={() => command('RESET')}>Xóa trạng thái khẩn cấp</button>
            : <StopButton disabled={!s} onStop={() => command('ESTOP')} />}
        </div>
        {situation && (
          <section>
            <h3>Giả lập tình huống</h3>
            <div className="commands">
              {Object.entries(SITUATION).map(([k, v]) => <button key={k} disabled={!online} onClick={() => situation(k)}>{v}</button>)}
            </div>
          </section>
        )}
        <section>
          <h3>Cảnh báo gần đây</h3>
          <Empty list={alerts}>Chưa có cảnh báo.</Empty>
          <ul className="recent">
            {alerts?.slice(0, 5).map((a) => <li key={a.id} className={a.level}>{a.message}<small>{time(a.ts)}</small></li>)}
          </ul>
        </section>
      </aside>
    </div>
  )
}

// Bấm hai lần mới dừng, vì dừng khẩn cấp làm UAV rơi
function StopButton({ disabled, onStop }) {
  const [armed, setArmed] = useState(false)
  useEffect(() => {
    if (!armed) return
    const t = setTimeout(() => setArmed(false), 3000)
    return () => clearTimeout(t)
  }, [armed])
  return (
    <button className="wide stop" disabled={disabled} onClick={() => { setArmed(!armed); if (armed) onStop() }}>
      {armed ? 'Bấm lần nữa để dừng khẩn cấp' : 'Dừng khẩn cấp'}
    </button>
  )
}

function Missions({ assign }) {
  const { list, error: loadError, load } = useList('/missions')
  const [points, setPoints] = useState([])
  const [error, setError] = useState('')
  const save = async (e) => {
    e.preventDefault()
    const f = new FormData(e.target)
    try {
      await api('/missions', { method: 'POST', body: { name: f.get('name'), alt: Number(f.get('alt')), points } })
      e.target.reset(); setPoints([]); setError(''); load()
    } catch (err) { setError(err.message) }
  }
  const remove = (m) => {
    if (!confirm(`Xóa lộ trình "${m.name}"?`)) return
    api(`/missions/${m.id}`, { method: 'DELETE' }).then(load, (e) => setError(e.message))
  }
  return (
    <div className="split">
      <Map points={points} onPick={(p) => setPoints((ps) => (ps.length < 16 ? [...ps, p] : ps))} />
      <aside>
        <form onSubmit={save}>
          <h3>Tạo lộ trình</h3>
          <p className="muted">Bấm lên bản đồ để thêm điểm, tối đa 16 điểm. Đã chọn {points.length}.</p>
          <label>Tên lộ trình<input name="name" required maxLength={80} /></label>
          <label>Độ cao bay (m)<input name="alt" type="number" min="3" max="50" defaultValue="10" required /></label>
          {error && <p className="error" role="alert">{error}</p>}
          <div className="row">
            <button className="primary" disabled={!points.length}>Lưu lộ trình</button>
            <button type="button" disabled={!points.length} onClick={() => setPoints((p) => p.slice(0, -1))}>Bỏ điểm cuối</button>
          </div>
        </form>
        <section>
          <h3>Đã lưu</h3>
          <Empty list={list} error={loadError}>Chưa có lộ trình nào.</Empty>
          <ul className="list">
            {list?.map((m) => (
              <li key={m.id}>
                <span>{m.name}<small>{m.points.length} điểm, cao {m.alt} m</small></span>
                <button onClick={() => assign(m)}>Giao cho UAV</button>
                <button className="plain" onClick={() => remove(m)}>Xóa</button>
              </li>
            ))}
          </ul>
        </section>
      </aside>
    </div>
  )
}

function Alerts({ alerts, ack }) {
  if (!alerts?.length) return <div className="page"><Empty list={alerts}>Chưa có cảnh báo. Cảnh báo từ UAV sẽ hiện ở đây.</Empty></div>
  return (
    <div className="page">
      <table>
        <thead><tr><th>Thời gian</th><th>Mức độ</th><th>Nội dung</th><th>Ảnh</th><th>Vị trí</th><th>Xử lý</th></tr></thead>
        <tbody>
          {alerts.map((a) => (
            <tr key={a.id}>
              <td>{time(a.ts)}</td>
              <td><span className={`level ${a.level}`}>{LEVEL[a.level] ?? a.level}</span></td>
              <td>{a.message}{FOUND_BY[a.source] && <small>{FOUND_BY[a.source]}</small>}</td>
              <td>{a.snapshot && <Snapshot id={a.id} />}</td>
              <td>{a.lat.toFixed(5)}, {a.lon.toFixed(5)}</td>
              <td>{a.acked ? 'Đã xử lý' : <button onClick={() => ack(a.id)}>Đánh dấu đã xử lý</button>}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function History() {
  const flights = useList('/flights')
  const commands = useList('/commands')
  const [chosen, setChosen] = useState(null)
  const [track, setTrack] = useState([])
  const [error, setError] = useState('')
  const open = (f) => {
    setChosen(f.id); setTrack([]); setError('')
    api(`/flights/${f.id}/track`).then(setTrack, (e) => setError(e.message))
  }
  return (
    <div className="split">
      <Map track={track} uav={track.at(-1)} fitTrack />
      <aside>
        <h3>Chuyến bay</h3>
        {error && <p className="error" role="alert">{error}</p>}
        <Empty {...flights}>Chưa có chuyến bay nào.</Empty>
        <ul className="list">
          {flights.list?.map((f) => (
            <li key={f.id} className={chosen === f.id ? 'chosen' : ''}>
              <span>{time(f.started)}
                <small>{f.ended ? `${Math.round(f.ended - f.started)} giây` : 'Đang bay'}, cao nhất {f.max_alt ?? 0} m, pin thấp nhất {f.min_battery ?? 0}%</small>
              </span>
              <button onClick={() => open(f)}>Xem đường bay</button>
            </li>
          ))}
        </ul>
        <h3>Lệnh đã gửi</h3>
        <Empty {...commands}>Chưa gửi lệnh nào.</Empty>
        <ul className="recent">
          {commands.list?.map((c) => (
            <li key={c.id} className={c.ok === 0 ? 'warning' : ''}>
              {COMMAND[c.type] ?? c.type}: {c.ok === 1 ? 'đã nhận' : c.ok === 0 ? c.reason : 'chưa có trả lời'}
              <small>{time(c.ts)}</small>
            </li>
          ))}
        </ul>
      </aside>
    </div>
  )
}
