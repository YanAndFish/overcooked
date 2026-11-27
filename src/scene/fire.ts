import type { Heat, PotId } from '../shared'
import * as THREE from 'three'
import { COOKWARE } from './cookware'

/** 一座炉子的炉膛火焰、锅底火焰、炭火和火星。 */
export interface HearthFire {
  /** 放入场景的炉火节点。 */
  root: THREE.Group
  /** 锅孔石面收到的炉光强度。关火时为零。 */
  readonly reflectedLight: number
  /** 从厨房模型读取柴堆位置和炭缝材质。 */
  align: (kitchen: THREE.Object3D, hasStoneRange: boolean) => void
  /** 按火力更新火焰、暖光和火星。 */
  update: (heat: Heat, elapsed: number, dt: number) => void
}

/** 单股火苗在各自火口里的大小和位置，尺寸以米为单位。 */
interface FlameTongue {
  /** 相对火口原点的火根坐标。 */
  base: THREE.Vector3
  /** 火根处的半宽。 */
  width: number
  /** 大火时的平均高度。 */
  height: number
  /** 火尖沿 X 轴偏移的距离，正值向右。 */
  lean: number
}

const fireVertex = /* glsl */ `
  varying vec3 vPoint;
  varying vec3 vEye;

  void main() {
    vPoint = position;
    vEye = cameraPosition - modelMatrix[3].xyz;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`

const fireFragment = /* glsl */ `
  uniform float fireHeat;
  uniform float fireTime;
  uniform vec3 volumeLow;
  uniform vec3 volumeHigh;
  uniform vec4 stems[4];
  uniform vec4 tips[4];
  uniform mat4 fireToClip;
  varying vec3 vPoint;
  varying vec3 vEye;

  vec4 fuel(vec3 p) {
    float body = 0.0;
    float core = 0.0;
    float drift = sin(dot(p, vec3(54.0, -26.0, 71.0)) - fireTime * 6.2);
    float flicker = sin(dot(p, vec3(103.0, -49.0, -91.0)) + fireTime * 11.0);
    for (int i = 0; i < 4; i++) {
      vec4 stem = stems[i];
      vec4 tip = tips[i];
      float y = (p.y - stem.y) / tip.z;
      if (y < -0.10 || y >= 1.0) continue;
      float rise = max(0.0, y);
      float width = stem.w * (1.0 - rise) * (1.0 + 0.68 * rise);
      vec2 bend = tip.xy * rise + vec2(-tip.x * 2.2, tip.w) * rise * (1.0 - rise);
      bend += vec2(drift, flicker) * width * (0.10 + rise * 0.26);
      vec2 fromCenter = (p.xz - stem.xz - bend) / max(width, 0.001);
      vec2 crossSection = fromCenter * vec2(1.0, 1.42);
      float d = dot(crossSection, crossSection);
      float root = smoothstep(-0.10, 0.035, y);
      float strand = (1.0 - smoothstep(0.24, 1.0, d)) * root;
      vec2 hotVein = crossSection - vec2(drift * 0.32 - 0.09, 0.11 + flicker * 0.12);
      float vein = (1.0 - smoothstep(0.025, mix(0.30, 0.46, fireHeat), dot(hotVein, hotVein)))
        * root * (1.0 - smoothstep(0.54, 1.0, rise));
      body = max(body, strand);
      core = max(core, vein);
    }
    vec3 color = mix(vec3(0.64, 0.012, 0.001), vec3(1.0, 0.18, 0.006), smoothstep(0.06, 0.75, body));
    color = mix(color, vec3(1.0, 0.69, 0.045), smoothstep(0.07, 0.68, core));
    color = mix(color, vec3(1.0, 0.91, 0.56), smoothstep(0.48, 0.93, core) * (0.69 + fireHeat * 0.31));
    return vec4(color, body * (0.84 + drift * 0.10 + flicker * 0.06));
  }

  void main() {
    vec3 ray = normalize(vPoint - vEye);
    vec3 face = mix(volumeLow, volumeHigh, step(0.0, ray));
    vec3 safeRay = mix(vec3(-1.0), vec3(1.0), step(0.0, ray)) * max(abs(ray), vec3(0.00001));
    vec3 exitDist = (face - vPoint) / safeRay;
    float rayLength = max(0.0, min(exitDist.x, min(exitDist.y, exitDist.z)));
    float stepLength = rayLength / float(FIRE_STEPS);
    // 让相邻像素从略有不同的位置开始取样，压低火舌上的条纹。
    vec3 pixel = fract(gl_FragCoord.xyx * 0.1031);
    pixel += dot(pixel, pixel.yzx + 33.33);
    float sampleOffset = 0.30 + 0.40 * fract((pixel.x + pixel.y) * pixel.z);
    vec3 color = vec3(0.0);
    float opacity = 0.0;
    vec3 depthPoint = vPoint;
    for (int i = 0; i < FIRE_STEPS; ++i) {
      vec3 p = vPoint + ray * (float(i) + sampleOffset) * stepLength;
      vec4 heat = fuel(p);
      float density = 1.0 - exp(-heat.a * stepLength * (83.0 + 52.0 * fireHeat));
      float contribution = (1.0 - opacity) * density;
      color += heat.rgb * contribution;
      if (opacity < 0.055 && contribution > 0.0001) depthPoint = p;
      opacity += contribution;
      if (opacity > 0.985) break;
    }
    if (opacity < 0.024) discard;
    // 用火焰本身的深度测试，木柴和锅架可以挡住火舌的一部分。
    vec4 clip = fireToClip * vec4(depthPoint, 1.0);
    gl_FragDepth = clip.z / clip.w * 0.5 + 0.5;
    gl_FragColor = vec4(color / opacity, opacity * smoothstep(0.025, 0.28, fireHeat));
    #include <colorspace_fragment>
  }
`

const heatLevels = [0, 0.37, 0.68, 1] as const
const sparkCounts = [0, 3, 7, 13] as const

/** 创建局部火焰体积，根据火根宽度和火尖位置计算火舌轮廓。 */
function createFlameVolume(
  name: string,
  low: THREE.Vector3,
  high: THREE.Vector3,
  tongues: readonly FlameTongue[],
  steps: number,
) {
  const fireToClip = new THREE.Matrix4()
  const stems = tongues.map(() => new THREE.Vector4())
  const tips = tongues.map(() => new THREE.Vector4())
  const uniforms = {
    volumeLow: { value: low },
    volumeHigh: { value: high },
    stems: { value: stems },
    tips: { value: tips },
    fireTime: { value: 0 },
    fireHeat: { value: 0 },
    fireToClip: { value: fireToClip },
  }
  const material = new THREE.ShaderMaterial({
    uniforms,
    defines: { FIRE_STEPS: steps },
    vertexShader: fireVertex,
    fragmentShader: fireFragment,
    transparent: true,
    depthWrite: false,
    toneMapped: false,
  })
  const size = high.clone().sub(low)
  const center = high.clone().add(low).multiplyScalar(0.5)
  const mesh = new THREE.Mesh(new THREE.BoxGeometry(size.x, size.y, size.z).translate(center.x, center.y, center.z), material)
  mesh.name = name
  mesh.visible = false
  mesh.onBeforeRender = (_renderer, _scene, camera) => {
    fireToClip.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse).multiply(mesh.matrixWorld)
  }
  return {
    mesh,
    update(heat: number, time: number) {
      mesh.visible = heat > 0.045
      if (!mesh.visible)
        return
      uniforms.fireTime.value = time
      uniforms.fireHeat.value = heat
      tongues.forEach(({ base, width, height, lean }, index) => {
        const phase = time * (4.7 + index * 0.53) + index * 2.69
        const pulse = 0.89 + Math.sin(phase) * 0.11 + Math.sin(phase * 1.93 + index) * 0.11
        stems[index].set(base.x, base.y, base.z, width * (0.72 + heat * 0.28) * (0.96 + Math.sin(phase * 0.78) * 0.12))
        tips[index].set(
          lean + height * Math.sin(phase * 1.11) * 0.15,
          height * Math.sin(phase * 0.92 + 0.9) * 0.18,
          height * (0.43 + heat * 0.57) * pulse,
          height * Math.cos(phase * 0.88 - 0.6) * 0.20,
        )
      })
    },
  }
}

/** 让锅身外壁和炉架用各自的铁材质反射近处的橙红炉光。 */
function lightCookware(model: THREE.Object3D | undefined, glow: THREE.Vector2, source: THREE.Vector3): void {
  model?.traverse((object) => {
    if (!(object instanceof THREE.Mesh))
      return
    const materials = Array.isArray(object.material)
      ? object.material
      : [object.material]
    const replacements = materials.map((surface) => {
      if (!(surface instanceof THREE.MeshStandardMaterial) || (surface.name !== '黑铁锅外壁' && !(object.geometry instanceof THREE.LatheGeometry)))
        return surface
      const material = surface.clone()
      material.onBeforeCompile = (shader) => {
        shader.uniforms.hobGlow = { value: glow }
        shader.uniforms.hobSource = { value: source }
        shader.vertexShader = shader.vertexShader
          .replace('#include <common>', '#include <common>\nvarying vec3 hobSurface;')
          .replace('#include <worldpos_vertex>', /* glsl */ `
            #include <worldpos_vertex>
            hobSurface = (modelMatrix * vec4(transformed, 1.0)).xyz;
          `)
        shader.fragmentShader = shader.fragmentShader
          .replace('#include <common>', /* glsl */ `
            #include <common>
            uniform vec2 hobGlow;
            uniform vec3 hobSource;
            varying vec3 hobSurface;
          `)
          .replace('#include <lights_fragment_end>', /* glsl */ `
            #include <lights_fragment_end>
            if (hobGlow.x > 0.0) {
              vec3 fromFlame = hobSurface - hobSource;
              float closeToFire = (1.0 - smoothstep(0.032, 0.13, fromFlame.y))
                * (1.0 - smoothstep(0.088, 0.24, length(fromFlame.xz)));
              float uneven = 0.70 + 0.18 * sin(fromFlame.x * 32.0 + fromFlame.z * 44.0 + hobGlow.y * 2.3)
                + 0.12 * sin(fromFlame.x * 76.0 - fromFlame.z * 35.0 - hobGlow.y * 3.1);
              for (int i = 0; i < 2; i++) {
                float side = float(i) * 2.0 - 1.0;
                vec3 lightOffset = vec3(side * 0.070, -0.003, 0.062 - side * 0.019);
                vec3 toFlame = lightOffset - fromFlame;
                IncidentLight firelight;
                firelight.direction = normalize(mat3(viewMatrix) * toFlame);
                firelight.color = vec3(1.0, 0.20 + float(i) * 0.095, 0.024)
                  * (0.19 * hobGlow.x * closeToFire * uneven / (dot(toFlame, toFlame) + 0.016));
                firelight.visible = true;
                RE_Direct(firelight, geometryPosition, geometryNormal, geometryViewDir, geometryClearcoatNormal, material, reflectedLight);
              }
              // 暗红炭光照亮朝前的低处。锤纹和磨亮处用铁材质的反射率调制。
              vec3 towardCoals = normalize(mat3(viewMatrix) * vec3(0.0, -0.46, 0.88));
              float scattered = closeToFire * uneven * saturate(dot(geometryNormal, towardCoals));
              reflectedLight.indirectSpecular += material.specularColorBlended * vec3(1.80, 0.32, 0.047) * (hobGlow.x * scattered);
            }
          `)
      }
      material.customProgramCacheKey = () => 'cookware-hob-reflection'
      return material
    })
    object.material = Array.isArray(object.material)
      ? replacements
      : replacements[0]
  })
}

/** 创建一座炉子的火焰，让锅底火和炉膛火按同一档位变化。 */
export function createHearthFire(id: PotId, pot?: THREE.Object3D): HearthFire {
  const root = new THREE.Group()
  const firebox = new THREE.Group()
  const seed = id === 'wok'
    ? 0
    : 3.91
  const mirror = id === 'wok'
    ? 1
    : -1
  root.name = `hearth_effect_${id}`
  root.add(firebox)

  const lower = createFlameVolume('柴堆向上的火舌', new THREE.Vector3(-0.17, -0.014, -0.10), new THREE.Vector3(0.17, 0.282, 0.10), [
    {
      base: new THREE.Vector3(-0.083 * mirror, 0.007, 0.024),
      width: 0.037,
      height: 0.160,
      lean: -0.032 * mirror,
    },
    {
      base: new THREE.Vector3(-0.024 * mirror, 0.012, -0.008),
      width: 0.044,
      height: 0.241,
      lean: 0.048 * mirror,
    },
    {
      base: new THREE.Vector3(0.053 * mirror, 0.011, 0.024),
      width: 0.038,
      height: 0.206,
      lean: 0.023 * mirror,
    },
    {
      base: new THREE.Vector3(-0.019 * mirror, 0.052, -0.009),
      width: 0.023,
      height: 0.154,
      lean: -0.051 * mirror,
    },
  ], 27)
  firebox.add(lower.mesh)

  const shape = COOKWARE[id]
  const [x, y, z] = shape.origin
  const bottom = y + shape.outer[0][1]
  const front = shape.outer[id === 'wok'
    ? 3
    : 2][0]
  const upper = createFlameVolume('锅架之间的火舌', new THREE.Vector3(-0.18, -0.012, 0.09), new THREE.Vector3(0.18, 0.164, 0.286), [
    {
      base: new THREE.Vector3(-0.097 * mirror, 0.009, front - 0.052),
      width: 0.041,
      height: 0.103,
      lean: -0.026 * mirror,
    },
    {
      base: new THREE.Vector3(-0.027 * mirror, 0.019, front - 0.030),
      width: 0.039,
      height: 0.129,
      lean: -0.015 * mirror,
    },
    {
      base: new THREE.Vector3(0.030 * mirror, 0.014, front - 0.026),
      width: 0.045,
      height: 0.115,
      lean: 0.021 * mirror,
    },
    {
      base: new THREE.Vector3(0.088 * mirror, 0.007, front - 0.069),
      width: 0.033,
      height: 0.084,
      lean: 0.029 * mirror,
    },
  ], 22)
  upper.mesh.position.set(x, bottom - 0.071, z)
  root.add(upper.mesh)

  const glow = new THREE.Vector2()
  const source = new THREE.Vector3(x, bottom - 0.031, z + front - 0.028)
  lightCookware(pot, glow, source)

  const light = new THREE.PointLight('#ff9b37', 0, 0.42, 2)
  light.position.set(0, 0.078, 0.045)
  light.name = '炉膛跳动暖光'
  firebox.add(light)

  // 灶口下面的石槛和红砖遮住光束。影子只在炉体装入时绘制。
  const spill = new THREE.SpotLight('#ff963e', 0, 1.56, THREE.MathUtils.degToRad(37), 0.91, 2)
  spill.name = '炉门照向地砖的暖光'
  spill.position.set(0, 0.112, 0.114)
  spill.target.position.set(mirror * 0.034, -0.505, 0.711)
  spill.castShadow = true
  spill.shadow.mapSize.setScalar(256)
  spill.shadow.camera.near = 0.037
  spill.shadow.bias = -0.0006
  spill.shadow.normalBias = 0.004
  spill.shadow.radius = 2.1
  spill.shadow.autoUpdate = false
  firebox.add(spill, spill.target)

  // 地砖把少量暖光反射给靠近灶口的红砖和柜门。
  const floorBounce = new THREE.SpotLight('#e99d64', 0, 0.66, THREE.MathUtils.degToRad(46), 0.95, 2)
  floorBounce.name = '地砖反到炉下柜门的暖光'
  floorBounce.position.set(0, 0, 0.535)
  floorBounce.target.position.set(0, 0, 0.156)
  firebox.add(floorBounce, floorBounce.target)

  const sparks = new THREE.InstancedMesh(new THREE.IcosahedronGeometry(1, 0), new THREE.MeshBasicMaterial({
    color: '#fff7c5',
    toneMapped: false,
  }), sparkCounts[3])
  sparks.instanceMatrix.setUsage(THREE.DynamicDrawUsage)
  sparks.frustumCulled = false
  sparks.count = 0
  firebox.add(sparks)
  const sparkTransform = new THREE.Object3D()
  const sparkColor = new THREE.Color()
  const coalMaterials = new Set<THREE.MeshStandardMaterial>()
  let supportsLit = false
  let intensity = 0
  let coalHeat = 0
  let reflectedLight = 0

  return {
    root,
    get reflectedLight() {
      return reflectedLight
    },
    align(kitchen, hasStoneRange) {
      if (!supportsLit) {
        lightCookware(kitchen.getObjectByName(`stove_support_${id}`), glow, source)
        supportsLit = true
      }
      const fuel = kitchen.getObjectByName(`stove_fire_${id}`)
      const anchor = fuel?.getObjectByName(`stove_flame_origin_${id}`)
      const fallbackX = id === 'wok'
        ? -0.42
        : 0.43
      if (fuel && anchor) {
        fuel.position.x = fallbackX + (hasStoneRange
          ? 0
          : fallbackX - x)
        fuel.position.y = 0.685 + (hasStoneRange ? 0 : 0.104)
        anchor.getWorldPosition(firebox.position)
      }
      else {
        if (fuel)
          fuel.position.y = 0.685 - (hasStoneRange ? 0.088 : 0)
        firebox.position.set(hasStoneRange ? x : fallbackX, hasStoneRange ? 0.501 : 0.615, 0.440)
      }
      const floorY = 0.002 - firebox.position.y
      spill.target.position.y = floorY
      spill.shadow.needsUpdate = true
      floorBounce.position.y = floorY + 0.036
      floorBounce.target.position.y = floorY + 0.208
      coalMaterials.clear()
      fuel?.traverse((part) => {
        if (!(part instanceof THREE.Mesh))
          return
        const materials = Array.isArray(part.material)
          ? part.material
          : [part.material]
        materials.forEach((surface) => {
          if (surface instanceof THREE.MeshStandardMaterial && surface.name.includes('炉内炭缝')) {
            surface.emissiveIntensity = 0
            coalMaterials.add(surface)
          }
        })
      })
    },
    update(heat, elapsed, dt) {
      const target = heatLevels[heat]
      const time = elapsed + seed
      intensity = THREE.MathUtils.damp(intensity, target, heat === 0
        ? 11
        : 8, dt)
      coalHeat = THREE.MathUtils.damp(coalHeat, target, heat === 0
        ? 1.7
        : 3.7, dt)
      lower.update(intensity, time)
      upper.update(intensity, time * 1.12 + 0.78)
      const flicker = 0.98 + Math.sin(time * 9.2) * 0.10 + Math.sin(time * 17.3 + 0.6) * 0.08
        + Math.sin(time * 3.9 + 1.5) * 0.09
      reflectedLight = heat === 0
        ? 0
        : intensity ** 1.04 * flicker
      glow.set(reflectedLight * 0.95 + coalHeat * 0.065, time)
      spill.intensity = reflectedLight * 3.4
      floorBounce.intensity = reflectedLight * 0.28
      light.position.x = Math.sin(time * 4.8) * 0.028
      light.position.y = 0.044 + intensity * 0.069 + Math.sin(time * 7.4) * intensity * 0.012
      light.intensity = intensity ** 1.24 * 0.46 * flicker + coalHeat * 0.065
      coalMaterials.forEach((coal) => {
        coal.emissiveIntensity = coalHeat * (0.81 + intensity * 0.87) * flicker
      })

      sparks.count = sparkCounts[heat]
      for (let i = 0; i < sparks.count; i++) {
        const pace = 0.43 + (i % 4) * 0.11
        const phase = (time * pace + i * 0.618) % 1
        const tumble = Math.floor(time * pace + i * 0.618) + i * 3.71
        const life = Math.sin(Math.PI * phase)
        const size = (0.0014 + (i % 3) * 0.00049) * life * (0.54 + intensity * 0.92)
        sparkTransform.position.set(
          Math.sin(tumble * 6.6) * 0.102 + Math.sin(tumble * 2.4 + phase * 3.3) * phase * 0.055,
          0.012 + phase * (0.067 + intensity * 0.186) * (0.72 + (i % 5) * 0.073),
          Math.cos(tumble * 8.7) * 0.049 + phase * 0.034,
        )
        sparkTransform.scale.set(size, size * (1.25 + intensity * 1.75), size)
        sparkTransform.rotation.z = Math.sin(tumble * 2.4 + phase) * 0.43
        sparkTransform.updateMatrix()
        sparks.setMatrixAt(i, sparkTransform.matrix)
        sparkColor.setRGB(0.49 + life * 0.51, 0.032 + life * 0.46, 0.007 + life * 0.11)
        sparks.setColorAt(i, sparkColor)
      }
      if (sparks.count > 0) {
        sparks.instanceMatrix.needsUpdate = true
        if (sparks.instanceColor)
          sparks.instanceColor.needsUpdate = true
      }
    },
  }
}
