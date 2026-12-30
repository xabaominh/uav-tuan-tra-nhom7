import { useEffect, useRef, useState } from 'react'

// Góc nhìn thứ ba đi theo UAV. Kéo chuột để xoay, lăn chuột để phóng to
export default function View3D() {
  const box = useRef(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let stop = false, frame, clean
    Promise.all([import('three'), import('three/addons/controls/OrbitControls.js'), import('./world.js')])
      .then(([THREE, { OrbitControls }, { getWorld, OVERLAY }]) => {
        if (stop) return
        const world = getWorld()
        const renderer = new THREE.WebGLRenderer({ antialias: true })
        renderer.shadowMap.enabled = true
        renderer.setPixelRatio(Math.min(devicePixelRatio, 1.5))
        box.current.append(renderer.domElement)
        const camera = new THREE.PerspectiveCamera(50, 1, 0.3, 900)
        camera.layers.enable(OVERLAY)
        const target = new THREE.Vector3(world.pose.x, world.pose.y, world.pose.z)
        camera.position.set(target.x - 9, target.y + 8, target.z + 14)
        const controls = new OrbitControls(camera, renderer.domElement)
        Object.assign(controls, { enablePan: false, minDistance: 4, maxDistance: 120, maxPolarAngle: 1.52 })
        controls.target.copy(target)
        const resize = new ResizeObserver(() => {
          const { clientWidth: w, clientHeight: h } = box.current
          if (!w || !h) return
          renderer.setSize(w, h)
          camera.aspect = w / h
          camera.updateProjectionMatrix()
        })
        resize.observe(box.current)
        const draw = () => {
          frame = requestAnimationFrame(draw)
          world.step()
          const { x, y, z } = world.pose
          const move = new THREE.Vector3(x, y, z).sub(controls.target)
          controls.target.add(move)
          camera.position.add(move)
          controls.update()
          renderer.render(world.scene, camera)
        }
        draw()
        clean = () => { cancelAnimationFrame(frame); resize.disconnect(); controls.dispose(); renderer.dispose(); renderer.domElement.remove() }
      })
      .catch((e) => { console.error(e); setError('Trình duyệt này không mở được cảnh 3D. Hãy dùng Bản đồ.') })
    return () => { stop = true; clean?.() }
  }, [])

  return <div className="view3d" ref={box}>{error && <p className="error">{error}</p>}</div>
}
