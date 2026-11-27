import * as THREE from 'three'
import { LightProbeGridWebGL } from 'three/addons/lighting/LightProbeGridWebGL.js'
import skyUrl from './courtyard-sky.jpg'
import probeUrl from './daylight.bin?url'
import daylight from './daylight.json'
import { createWindowAir } from './window-air'

/** 按蜡柱表面到灯芯的距离模拟透光，火焰附近的蜂蜡最亮。 */
function warmWax(holder: THREE.Object3D, tip: THREE.Vector3): void {
  holder.traverse((part) => {
    if (!(part instanceof THREE.Mesh))
      return
    const surfaces = Array.isArray(part.material)
      ? part.material
      : [part.material]
    const wax = surfaces.map((surface) => {
      if (!(surface instanceof THREE.MeshStandardMaterial))
        return surface
      const mat = surface.clone()
      mat.onBeforeCompile = (shader) => {
        shader.uniforms.wickTip = { value: tip }
        shader.vertexShader = shader.vertexShader
          .replace('#include <common>', '#include <common>\nvarying vec3 fromWick;\nuniform vec3 wickTip;')
          .replace('#include <worldpos_vertex>', '#include <worldpos_vertex>\nfromWick = (modelMatrix * vec4(transformed, 1.0)).xyz - wickTip;')
        shader.fragmentShader = shader.fragmentShader
          .replace('#include <common>', '#include <common>\nvarying vec3 fromWick;')
          .replace('#include <emissivemap_fragment>', /* glsl */ `
            #include <emissivemap_fragment>
            float wax = (1.0 - smoothstep(0.034, 0.050, length(fromWick.xz)))
              * smoothstep(0.003, 0.015, -fromWick.y) * (1.0 - smoothstep(0.040, 0.104, -fromWick.y));
            totalEmissiveRadiance += wax * vec3(1.04, 0.39, 0.049);
          `)
      }
      mat.customProgramCacheKey = () => 'candle-wax'
      return mat
    })
    part.material = Array.isArray(part.material)
      ? wax
      : wax[0]
  })
}

/** 生成沿火芯向外渐淡的光晕，前方的实物可将其遮住。 */
function candleHalo(): THREE.SpriteMaterial {
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = 96
  const context = canvas.getContext('2d')!
  const glow = context.createRadialGradient(48, 48, 0, 48, 48, 47)
  glow.addColorStop(0, 'rgba(255,230,170,0.66)')
  glow.addColorStop(0.14, 'rgba(255,180,77,0.24)')
  glow.addColorStop(0.46, 'rgba(253,144,51,0.075)')
  glow.addColorStop(1, 'rgba(255,130,42,0)')
  context.fillStyle = glow
  context.fillRect(0, 0, 96, 96)
  const map = new THREE.CanvasTexture(canvas)
  map.colorSpace = THREE.SRGBColorSpace
  return new THREE.SpriteMaterial({
    map,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
    toneMapped: false,
  })
}

/** 在真实灯芯上点火，返回随时间调整火苗和墙面照度的函数。 */
export function lightWallCandles(interior: THREE.Object3D): (seconds: number) => void {
  const lamps: Array<(seconds: number) => void> = []
  for (const side of ['left', 'right']) {
    const wick = interior.getObjectByName(`candle_wick_${side}`)
    if (!wick)
      continue
    const position = wick.getWorldPosition(new THREE.Vector3())
    if (wick.parent)
      warmWax(wick.parent, position.clone())
    const light = new THREE.PointLight('#ff983f', 1.45, 1.75, 2)
    light.castShadow = true
    light.shadow.mapSize.set(256, 256)
    light.shadow.camera.near = 0.025
    light.shadow.camera.far = light.distance
    light.shadow.camera.updateProjectionMatrix()
    light.shadow.bias = -0.0009
    light.shadow.normalBias = 0.003
    // 蜡柱透光，周围石灰岩也会回光。烛托下面能读出较淡的影子。
    light.shadow.intensity = 0.42
    light.shadow.radius = 5.5
    // 烛芯和墙架固定，只需在房间载入后绘制一次它们的投影。
    light.shadow.autoUpdate = false
    light.shadow.needsUpdate = true
    const profile = [
      [0, 0],
      [0.004, 0.002],
      [0.006, 0.009],
      [0.0042, 0.018],
      [0.0018, 0.027],
      [0, 0.035],
    ]
    const geometry = new THREE.LatheGeometry(profile.map(([r, y]) => new THREE.Vector2(r * 1.44, y * 1.52)), 14)
    const field = geometry.getAttribute('position')
    for (let i = 0; i < field.count; i++)
      field.setX(i, field.getX(i) + 4 * field.getY(i) ** 2)
    const flame = new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({
      color: new THREE.Color().setRGB(11.0, 4.5, 0.65),
    }))
    flame.position.copy(interior.worldToLocal(position))
    const core = new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({
      color: new THREE.Color().setRGB(16, 12.4, 4.5),
    }))
    core.scale.set(0.78, 0.68, 0.78)
    core.position.z = 0.0025
    flame.add(core)
    const halo = new THREE.Sprite(candleHalo())
    halo.position.copy(flame.position)
    halo.position.y += 0.026
    halo.scale.set(0.18, 0.21, 1)
    light.position.copy(flame.position)
    light.position.y += 0.039
    interior.add(light, flame, halo)
    const phase = side === 'right'
      ? 2.3
      : 0
    lamps.push((time) => {
      const flicker = 0.70 * Math.sin(time * 6.1 + phase) + 0.30 * Math.sin(time * 13.5 - phase)
      light.intensity = 1.45 + 0.13 * flicker
      halo.material.opacity = 0.90 + 0.08 * flicker
      flame.scale.y = 1.16 + 0.10 * flicker
      flame.rotation.z = flicker * 0.07
    })
  }
  return (seconds) => {
    for (const update of lamps)
      update(seconds)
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

/** 从格窗外投射暖阳，云天、室内漫反射和铁锅的环境反光分别取样。 */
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
  sun.shadow.normalBias = 0.0018
  sun.shadow.bias = -0.00009
  sun.shadow.radius = 0.78
  // 窗内的散射光经过浅色石墙和木案反射，给背光面留一点暖色。
  const sky = new THREE.HemisphereLight('#ffe6c9', '#daa477', 0.68)
  scene.add(sky, sun, sun.target, createWindowAir(new THREE.Vector3().fromArray(daylight.sunDirection).normalize(), touch))
  const [baked, background] = await Promise.all([
    loadWindowBounce(renderer).catch(() => null),
    new THREE.TextureLoader().loadAsync(skyUrl).catch(() => null),
  ])
  if (background) {
    background.colorSpace = THREE.SRGBColorSpace
    background.mapping = THREE.EquirectangularReflectionMapping
    scene.background = background
  }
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
    background?.dispose()
    reflection.dispose()
  }
}
