// Kiểm thử phần nối máy chủ của website, không cần cài gì. Chạy: node --test tests/test_web.mjs
import assert from 'node:assert/strict'
import { beforeEach, test } from 'node:test'
import { api, getToken, openSocket } from '../web/src/api.js'

let reloads, reply, sockets
globalThis.WebSocket = class { constructor() { sockets.push(this) } close() {} }

beforeEach(() => {
  const store = { 'uav-token': 't1' }
  globalThis.localStorage = { getItem: (k) => store[k] ?? null, setItem: (k, v) => { store[k] = v }, removeItem: (k) => { delete store[k] } }
  reloads = 0
  sockets = []
  globalThis.location = { origin: 'http://may-chu', reload: () => { reloads++ } }
  globalThis.fetch = async () => reply()
})
const answer = (status, body) => () => ({ ok: status < 400, status, json: async () => body })
const off = () => { throw new TypeError('Failed to fetch') }
const settle = () => new Promise((r) => setTimeout(r, 5))

test('máy chủ tắt thì báo bằng tiếng Việt', async () => {
  reply = off
  await assert.rejects(api('/login', { method: 'POST', body: {} }), { message: 'Không kết nối được máy chủ' })
})

test('máy chủ gặp lỗi thì không đổ cho dữ liệu người dùng gửi', async () => {
  reply = answer(500, {})
  await assert.rejects(api('/flights'), { message: 'Máy chủ gặp lỗi, hãy thử lại' })
})

test('phiên hết hạn thì trang đang mở tự về trang đăng nhập', async () => {
  reply = answer(401, { detail: 'Cần đăng nhập' })
  const close = openSocket(() => {}, () => {})
  sockets[0].onclose()                 // máy chủ từ chối kết nối, trình duyệt không cho biết lý do
  await settle(); close()
  assert.equal(getToken(), null)
  assert.equal(reloads, 1)
})

test('máy chủ tắt thì giữ phiên và nối lại', async () => {
  reply = off
  const seen = []
  const close = openSocket((m) => seen.push(m), () => {})
  sockets[0].onclose()
  await settle(); close()
  assert.equal(getToken(), 't1')
  assert.equal(reloads, 0)
  assert.deepEqual(seen, [{ type: 'status', data: { online: false } }])
})
