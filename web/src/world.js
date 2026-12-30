// Cảnh 3D dùng chung cho góc nhìn trên website và camera ảo gắn trên UAV.
// Vị trí UAV lấy từ telemetry. Mặt đất, nhà và cây là cảnh minh họa, không phải địa hình thật.
import * as THREE from 'three'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { clone } from 'three/addons/utils/SkeletonUtils.js'
import { distToSegment, toScene } from './geo.js'

const RAD = Math.PI / 180
const SIZE = 700             // cạnh mặt đất, mét
const BLOCK = 50             // khoảng cách giữa hai con đường
const CAMERA_TILT = 45       // camera chúc xuống, độ
const OVERLAY = 1            // lớp chỉ người xem website thấy, camera trên UAV không thấy

const wrap = (d) => ((d + 540) % 360) - 180

function random(seed) {      // cảnh giống nhau ở mọi máy và mọi lần mở
  return () => {
    seed = (seed * 1664525 + 1013904223) % 4294967296
    return seed / 4294967296
  }
}

function groundTexture() {
  const c = document.createElement('canvas')
  c.width = c.height = 256
  const g = c.getContext('2d')
  const r = random(3)
  g.fillStyle = '#7f9d62'
  g.fillRect(0, 0, 256, 256)
  for (let i = 0; i < 1400; i++) {
    g.fillStyle = ['#789659', '#86a368', '#74915a', '#8aa66d'][Math.floor(r() * 4)]
    g.fillRect(r() * 256, r() * 256, 2 + r() * 5, 2 + r() * 5)
  }
  const t = new THREE.CanvasTexture(c)
  t.wrapS = t.wrapT = THREE.RepeatWrapping
  t.repeat.set(SIZE / 20, SIZE / 20)
  t.colorSpace = THREE.SRGBColorSpace
  return t
}

// Tô màu quần áo, da và tóc theo chiều cao cho giống người đi bộ. Mô hình gốc là áo giáp trắng
function dress(scene) {
  const colors = [[0.05, '#2a1d16'], [0.48, '#20283a'], [0.8, '#2f5fa8'], [0.93, '#d9a27c'], [1.01, '#2a1d16']]
    .map(([top, c]) => [top, new THREE.Color(c)])
  scene.traverse((o) => {
    if (!o.isMesh) return
    const at = o.geometry.attributes.position
    o.geometry.computeBoundingBox()
    const { min, max } = o.geometry.boundingBox
    const up = max.z - min.z > max.y - min.y ? 'z' : 'y'
    const get = (up === 'z' ? at.getZ : at.getY).bind(at)
    const rgb = new Float32Array(at.count * 3)
    for (let i = 0; i < at.count; i++) {
      const h = (get(i) - min[up]) / (max[up] - min[up])
      colors.find(([top]) => h < top)[1].toArray(rgb, i * 3)
    }
    o.geometry.setAttribute('color', new THREE.BufferAttribute(rgb, 3))
    o.material = new THREE.MeshLambertMaterial({ vertexColors: true })
  })
}

class World {
  constructor() {
    this.scene = new THREE.Scene()
    this.scene.background = new THREE.Color('#b9d3e6')
    this.scene.fog = new THREE.Fog('#b9d3e6', 150, 420)
    this.scene.add(new THREE.HemisphereLight('#ffffff', '#6d7a5c', 2.2))
    this.sun = new THREE.DirectionalLight('#fff4e0', 2.4)
    this.sun.castShadow = true
    this.sun.shadow.mapSize.set(1024, 1024)
    Object.assign(this.sun.shadow.camera, { left: -45, right: 45, top: 45, bottom: -45, far: 160 })
    this.scene.add(this.sun, this.sun.target)

    this.pose = { x: 0, y: 0, z: 0, heading: 0, pitch: 0, roll: 0 }
    this.from = this.to = null
    this.last = performance.now()
    this.people = []
    this.route = []
    this.motion = false

    this.buildGround()
    this.buildUav()
    this.buildObstacle()
    this.routeGroup = new THREE.Group()
    this.scene.add(this.routeGroup)
    this.uavCamera = new THREE.PerspectiveCamera(30, 4 / 3, 0.2, 600)
    this.place()

    this.model = new GLTFLoader().loadAsync('/mo-hinh/nguoi.glb').then((g) => { dress(g.scene); return g })
    this.model.then(() => this.setPeople(this.peopleAt ?? [], true),
      (e) => console.error('Không tải được mô hình người', e))
  }

  buildGround() {
    const flat = (w, h, material, y) => {
      const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), material)
      m.rotation.x = -Math.PI / 2
      m.position.y = y
      m.receiveShadow = true
      this.scene.add(m)
      return m
    }
    flat(SIZE, SIZE, new THREE.MeshLambertMaterial({ map: groundTexture() }), 0)
    const asphalt = new THREE.MeshLambertMaterial({ color: '#82868a' })
    // Đường lệch nửa ô để nơi xuất phát nằm trên bãi cỏ
    for (let i = -SIZE / 2 + BLOCK / 2; i < SIZE / 2; i += BLOCK) {
      flat(5, SIZE, asphalt, 0.02).position.x = i
      flat(SIZE, 5, asphalt, 0.03).position.z = i
    }
    const pad = new THREE.Mesh(new THREE.CircleGeometry(2.5, 32), new THREE.MeshLambertMaterial({ color: '#e8e4d8' }))
    pad.rotation.x = -Math.PI / 2
    pad.position.y = 0.04
    pad.receiveShadow = true
    this.scene.add(pad)

    const r = random(7)
    this.houses = []
    this.trees = []
    for (let bx = -SIZE / 2 + BLOCK; bx < SIZE / 2; bx += BLOCK) {
      for (let bz = -SIZE / 2 + BLOCK; bz < SIZE / 2; bz += BLOCK) {
        const spot = () => ({ x: bx + (r() - 0.5) * (BLOCK - 18), z: bz + (r() - 0.5) * (BLOCK - 18) })
        if (r() < 0.75) this.houses.push({ ...spot(), w: 6 + r() * 5, d: 6 + r() * 4, h: 3 + r() * 3, c: r() })
        for (let i = 0; i < 4; i++) this.trees.push({ ...spot(), s: 0.7 + r() * 0.6 })
      }
    }
    const instanced = (geo, color, n) => {
      const m = new THREE.InstancedMesh(geo, new THREE.MeshLambertMaterial({ color }), n)
      m.castShadow = m.receiveShadow = true
      m.frustumCulled = false
      this.scene.add(m)
      return m
    }
    const box = new THREE.BoxGeometry(1, 1, 1).translate(0, 0.5, 0)
    const roof = new THREE.ConeGeometry(0.78, 1, 4).rotateY(Math.PI / 4).translate(0, 0.5, 0)
    this.walls = instanced(box, '#ffffff', this.houses.length)
    this.roofs = instanced(roof, '#a8553f', this.houses.length)
    this.trunks = instanced(new THREE.CylinderGeometry(0.16, 0.22, 1.6, 6).translate(0, 0.8, 0), '#6b4a2b', this.trees.length)
    this.crowns = instanced(new THREE.IcosahedronGeometry(1.5, 1).translate(0, 2.8, 0), '#3f7a3c', this.trees.length)
  }

  // Đặt nhà và cây, chừa trống quanh nơi xuất phát, dọc lộ trình và quanh người
  place() {
    const people = this.people.map((p) => p.position)
    const line = [{ x: 0, z: 0 }, ...this.route, { x: 0, z: 0 }]
    const clear = (p, gap) =>
      Math.hypot(p.x, p.z) > gap + 8 &&
      people.every((q) => Math.hypot(p.x - q.x, p.z - q.z) > gap + 6) &&
      line.every((q, i) => !i || distToSegment(p, line[i - 1], q) > gap)
    const m = new THREE.Matrix4()
    const q = new THREE.Quaternion()
    const color = new THREE.Color()
    let n = 0
    for (const h of this.houses) {
      if (!clear(h, 9)) continue
      this.walls.setMatrixAt(n, m.compose(new THREE.Vector3(h.x, 0, h.z), q, new THREE.Vector3(h.w, h.h, h.d)))
      this.walls.setColorAt(n, color.set(['#e6d9bd', '#d8c7a8', '#cfd6d9', '#e4cdb8'][Math.floor(h.c * 4)]))
      this.roofs.setMatrixAt(n, m.compose(new THREE.Vector3(h.x, h.h, h.z), q, new THREE.Vector3(h.w, 1.8, h.d)))
      n++
    }
    this.walls.count = this.roofs.count = n
    n = 0
    for (const t of this.trees) {
      if (!clear(t, 4) || this.houses.some((h) => Math.abs(h.x - t.x) < h.w / 2 + 2 && Math.abs(h.z - t.z) < h.d / 2 + 2)) continue
      m.compose(new THREE.Vector3(t.x, 0, t.z), q, new THREE.Vector3(t.s, t.s, t.s))
      this.trunks.setMatrixAt(n, m)
      this.crowns.setMatrixAt(n, m)
      n++
    }
    this.trunks.count = this.crowns.count = n
    for (const o of [this.walls, this.roofs, this.trunks, this.crowns]) o.instanceMatrix.needsUpdate = true
    if (this.walls.instanceColor) this.walls.instanceColor.needsUpdate = true
  }

  buildUav() {
    this.uav = new THREE.Group()
    this.rotors = []
    const dark = new THREE.MeshLambertMaterial({ color: '#2b3236' })
    const light = new THREE.MeshLambertMaterial({ color: '#f0f2f1' })
    const add = (geo, mat, x, y, z) => {
      const m = new THREE.Mesh(geo, mat)
      m.position.set(x, y, z)
      m.castShadow = true
      this.uav.add(m)
      return m
    }
    add(new THREE.BoxGeometry(0.5, 0.18, 0.7), light, 0, 0, 0)
    add(new THREE.BoxGeometry(0.2, 0.16, 0.2), dark, 0, -0.14, -0.3)
    for (const [x, z] of [[1, 1], [1, -1], [-1, 1], [-1, -1]]) {
      const arm = add(new THREE.BoxGeometry(0.07, 0.06, 0.8), dark, x * 0.38, 0.02, z * 0.38)
      arm.rotation.y = (x * z * Math.PI) / 4
      add(new THREE.CylinderGeometry(0.06, 0.06, 0.14), dark, x * 0.65, 0.08, z * 0.65)
      this.rotors.push(add(new THREE.BoxGeometry(0.72, 0.015, 0.07), dark, x * 0.65, 0.17, z * 0.65))
    }
    this.uav.scale.setScalar(1.3)
    this.uav.traverse((o) => o.layers.set(OVERLAY))
    this.scene.add(this.uav)
  }

  buildObstacle() {
    this.obstacle = new THREE.Mesh(
      new THREE.CylinderGeometry(1, 1, 1, 20).translate(0, 0.5, 0),
      new THREE.MeshLambertMaterial({ color: '#d2542c' }))
    this.obstacle.castShadow = true
    this.obstacle.visible = false
    this.scene.add(this.obstacle)
  }

  setRoute(points) {
    this.route = (points ?? []).map(toScene)
    this.routeGroup.clear()
    const line = [{ x: 0, z: 0 }, ...this.route]
    if (this.route.length) {
      const geo = new THREE.BufferGeometry().setFromPoints(line.map((p) => new THREE.Vector3(p.x, 0.3, p.z)))
      this.routeGroup.add(new THREE.Line(geo, new THREE.LineBasicMaterial({ color: '#c2410c' })))
    }
    for (const p of this.route) {
      const post = new THREE.Mesh(new THREE.CylinderGeometry(0.5, 0.5, 0.3, 20), new THREE.MeshBasicMaterial({ color: '#c2410c' }))
      post.position.set(p.x, 0.3, p.z)
      this.routeGroup.add(post)
    }
    this.routeGroup.traverse((o) => o.layers.set(OVERLAY))
    this.place()
  }

  setTelemetry(t) {
    if (t?.lat == null) return
    const now = performance.now()
    const next = { ...toScene(t), y: t.alt, heading: t.heading ?? 0, pitch: t.pitch ?? 0, roll: t.roll ?? 0, at: now }
    const jumped = !this.to || now - this.to.at > 5000 || Math.hypot(next.x - this.to.x, next.z - this.to.z) > 40
    this.from = jumped ? next : { ...this.pose, at: now }
    this.to = next
    this.flying = !['IDLE', 'EMERGENCY'].includes(t.state)

    const ahead = (m) => ({ x: next.x + Math.sin(next.heading * RAD) * m, z: next.z - Math.cos(next.heading * RAD) * m })
    // UAV ảo gửi vị trí người. Mạch Wokwi thì không, nên khi PIR vừa bật ta đặt một người trước mặt UAV
    if (t.people) this.setPeople(t.people.map(toScene))
    else if (t.motion && !this.motion) this.setPeople([ahead(Math.max(6, next.y))])
    this.motion = t.motion

    // UAV ảo gửi vị trí vật cản. Mạch Wokwi chỉ có số đo của HC-SR04, nên đặt vật cản ở đúng khoảng cách đó
    this.obstacle.visible = this.flying && (t.obstacle ? true : t.obstacle === undefined && t.distance < 400)
    if (this.obstacle.visible) {
      const p = t.obstacle ? toScene(t.obstacle) : ahead(t.distance / 100 + 1)
      this.obstacle.position.set(p.x, 0, p.z)
      this.obstacle.scale.y = next.y + 1.5
    }
  }

  async setPeople(at, force) {
    const key = JSON.stringify(at)
    if (key === this.peopleKey && !force) return
    this.peopleKey = key
    this.peopleAt = at
    const gltf = await this.model.catch(() => null)
    if (!gltf || key !== this.peopleKey) return
    for (const p of this.people) this.scene.remove(p)
    this.people = at.map((p, i) => {
      const body = clone(gltf.scene)
      const height = new THREE.Box3().setFromObject(gltf.scene).getSize(new THREE.Vector3()).y
      const g = new THREE.Group()
      g.add(body)
      g.scale.setScalar(1.75 / height)
      g.position.set(p.x, 0.04, p.z)
      g.rotation.y = 0.8 + i * 1.7
      g.traverse((o) => { if (o.isMesh) { o.castShadow = true; o.frustumCulled = false } })
      g.mixer = new THREE.AnimationMixer(body)
      g.mixer.clipAction(gltf.animations[0]).play()
      this.scene.add(g)
      return g
    })
    this.place()
  }

  // Gọi trước mỗi lần vẽ. Telemetry về mỗi giây một lần nên phải nội suy ở giữa
  step() {
    const now = performance.now()
    const dt = Math.min(0.2, (now - this.last) / 1000)
    this.last = now
    if (this.to) {
      const k = Math.min(1, (now - this.to.at) / 1000)
      const { from: a, to: b, pose } = this
      for (const f of ['x', 'y', 'z', 'pitch', 'roll']) pose[f] = a[f] + (b[f] - a[f]) * k
      // Xoay nhanh hơn dịch chuyển, vì UAV đổi hướng ngay khi tới điểm
      pose.heading = a.heading + wrap(b.heading - a.heading) * Math.min(1, k * 2)
    }
    const { x, y, z, heading, pitch, roll } = this.pose
    this.uav.position.set(x, y + 0.35, z)
    this.uav.rotation.set(pitch * RAD, -heading * RAD, -roll * RAD, 'YXZ')
    if (this.flying) for (const r of this.rotors) r.rotation.y += dt * 40
    for (const p of this.people) p.mixer.update(dt)
    this.sun.position.set(x + 35, 70, z + 25)
    this.sun.target.position.set(x, 0, z)

    // Camera có gimbal nên không nghiêng theo thân. Zoom theo độ cao để người luôn đủ lớn trong ảnh
    const c = this.uavCamera
    const h = Math.max(1, y)
    c.position.set(x, y + 0.2, z)
    c.rotation.set(-CAMERA_TILT * RAD, -heading * RAD, 0, 'YXZ')
    c.fov = Math.max(6, Math.min(50, (2 * Math.atan(2.3 / h)) / RAD))
    c.updateProjectionMatrix()
  }
}

let world
export const getWorld = () => (world ??= new World())
export { OVERLAY }
