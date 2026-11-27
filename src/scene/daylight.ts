import * as THREE from 'three'
import { LightProbeGridWebGL } from 'three/addons/lighting/LightProbeGridWebGL.js'
import probeUrl from './daylight.bin?url'
import daylight from './daylight.json'

/** 将烛焰放在蜡烛的灯芯上。点光源的范围只覆盖邻近墙面和铁托。 */
export function lightWallCandles(interior: THREE.Object3D): void {
  for (const side of ['left', 'right']) {
    const wick = interior.getObjectByName(`candle_wick_${side}`)
    if (!wick)
      continue
    const position = wick.getWorldPosition(new THREE.Vector3())
    const light = new THREE.PointLight('#ffac57', 0.19, 1.5, 2)
    const profile = [
      [0, 0],
      [0.004, 0.002],
      [0.006, 0.009],
      [0.0042, 0.018],
      [0.0018, 0.027],
      [0, 0.035],
    ]
    const geometry = new THREE.LatheGeometry(profile.map(([r, y]) => new THREE.Vector2(r, y)), 10)
    const field = geometry.getAttribute('position')
    for (let i = 0; i < field.count; i++)
      field.setX(i, field.getX(i) + 4 * field.getY(i) ** 2)
    const flame = new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({
      color: new THREE.Color().setRGB(5.5, 2.7, 0.6),
    }))
    flame.position.copy(interior.worldToLocal(position))
    light.position.copy(flame.position)
    light.position.y += 0.019
    interior.add(light, flame)
  }
}

/** 将 Blender 烘焙的窗光载入三维纹理。食材移动时会采样所在位置的反射光。 */
async function loadWindowBounce(renderer: THREE.WebGLRenderer) {
  const [nx, ny, nz] = daylight.resolution
  const response = await fetch(probeUrl)
  if (!response.ok)
    throw new Error('厨房窗光数据未能载入')
  const data = new Uint16Array(await response.arrayBuffer())
  const depth = 7 * (nz + 2)
  const volumeLength = nx * ny * depth * 4
  const width = 256
  const height = 128
  if (data.length !== volumeLength + width * height * 4)
    throw new Error('厨房窗光数据尺寸有误')
  const texture = new THREE.Data3DTexture(data.subarray(0, volumeLength), nx, ny, depth)
  texture.type = THREE.HalfFloatType
  texture.format = THREE.RGBAFormat
  texture.magFilter = texture.minFilter = THREE.LinearFilter
  texture.needsUpdate = true
  const bounds = new THREE.Box3(new THREE.Vector3().fromArray(daylight.min), new THREE.Vector3().fromArray(daylight.max))
  const size = bounds.getSize(new THREE.Vector3())
  const grid = new LightProbeGridWebGL(size.x, size.y, size.z, nx, ny, nz)
  bounds.getCenter(grid.position)
  grid.updateBoundingBox()
  grid.texture = texture
  const capture = new THREE.DataTexture(data.subarray(volumeLength), width, height, THREE.RGBAFormat, THREE.HalfFloatType)
  capture.mapping = THREE.EquirectangularReflectionMapping
  capture.magFilter = capture.minFilter = THREE.LinearFilter
  capture.needsUpdate = true
  const pmrem = new THREE.PMREMGenerator(renderer)
  const reflection = pmrem.fromEquirectangular(capture)
  capture.dispose()
  pmrem.dispose()
  return { grid, reflection }
}

/** 在锅的反射环境中放置一扇亮窗，让铁壁的高光随观察方向移动。 */
function windowReflection(renderer: THREE.WebGLRenderer): THREE.WebGLRenderTarget {
  const room = new THREE.Scene()
  room.background = new THREE.Color().setRGB(0.12, 0.085, 0.065)
  const geometry = new THREE.PlaneGeometry(3.32, 1.43)
  const material = new THREE.MeshBasicMaterial({
    color: new THREE.Color().setRGB(6.4, 5.8, 4.7),
    side: THREE.DoubleSide,
  })
  const window = new THREE.Mesh(geometry, material)
  window.position.set(-0.18, 0.96, -1.8)
  room.add(window)
  const pmrem = new THREE.PMREMGenerator(renderer)
  const reflection = pmrem.fromScene(room, 0.035)
  pmrem.dispose()
  material.dispose()
  geometry.dispose()
  return reflection
}

/** 从格窗外向案台投射夕阳，并在屋内使用离线求出的天空光和木石反射光。 */
export async function lightKitchen(scene: THREE.Scene, renderer: THREE.WebGLRenderer, touch: boolean): Promise<() => void> {
  const sun = new THREE.DirectionalLight(daylight.sunColor, daylight.sunIntensity)
  sun.target.position.set(0, 1.1, 0.15)
  sun.position.fromArray(daylight.sunDirection).normalize().multiplyScalar(8.5).add(sun.target.position)
  sun.castShadow = true
  sun.shadow.mapSize.setScalar(touch ? 1024 : 2048)
  Object.assign(sun.shadow.camera, {
    left: -3.9,
    right: 3.9,
    top: 3.3,
    bottom: -3.3,
    near: 0.1,
    far: 16,
  })
  sun.shadow.camera.updateProjectionMatrix()
  sun.shadow.normalBias = 0.0025
  sun.shadow.bias = -0.00012
  sun.shadow.radius = 2
  const sky = new THREE.HemisphereLight('#e9eff0', '#8e694e', 0.38)
  scene.add(sky, sun, sun.target)
  const baked = await loadWindowBounce(renderer).catch(() => null)
  const reflection = baked?.reflection ?? windowReflection(renderer)
  scene.environment = reflection.texture
  scene.environmentIntensity = baked ? 0.9 : 0.46
  if (baked)
    scene.add(baked.grid)
  else
    sky.intensity = 0.85
  return () => {
    baked?.grid.texture?.dispose()
    baked?.grid.dispose()
    sun.dispose()
    reflection.dispose()
  }
}
