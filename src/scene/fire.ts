import type { Heat, PotId } from '../shared'
import * as THREE from 'three'

/** 炉膛里的火焰、炭火亮度和飞起的火星。 */
export interface HearthFire {
  /** 以柴堆中的火焰起点为原点，放入场景。 */
  root: THREE.Group
  /** 此刻用于照亮锅孔的火光强度。关火时为零。 */
  readonly reflectedLight: number
  /** 读取炉膛模型里的火焰位置和炭缝材质。 */
  align: (kitchen: THREE.Object3D, hasStoneRange: boolean) => void
  /** 按火力更新火苗形状、暖光和火星。 */
  update: (heat: Heat, elapsed: number, dt: number) => void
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
  uniform float fireTime;
  uniform float fireHeat;
  uniform mat4 fireToClip;
  varying vec3 vPoint;
  varying vec3 vEye;

  const vec3 volumeLow = vec3(-0.194, -0.018, -0.098);
  const vec3 volumeHigh = vec3(0.194, 0.275, 0.098);

  float hash(vec3 p) {
    p = fract(p * vec3(0.1031, 0.11369, 0.13787));
    p += dot(p, p.yzx + 19.19);
    return fract((p.x + p.y) * p.z);
  }

  float noise3(vec3 p) {
    vec3 cell = floor(p);
    vec3 f = fract(p);
    vec3 w = f * f * (3.0 - 2.0 * f);
    vec2 yz = mix(
      vec2(hash(cell), hash(cell + vec3(0, 0, 1))),
      vec2(hash(cell + vec3(0, 1, 0)), hash(cell + vec3(0, 1, 1))), w.y
    );
    vec2 yz2 = mix(
      vec2(hash(cell + vec3(1, 0, 0)), hash(cell + vec3(1, 0, 1))),
      vec2(hash(cell + vec3(1, 1, 0)), hash(cell + vec3(1, 1, 1))), w.y
    );
    vec2 z = mix(yz, yz2, w.x);
    return mix(z.x, z.y, w.z);
  }

  vec2 tongue(vec2 p, vec2 center, float width, float y, float reach, float curl) {
    float rise = y / reach;
    float taper = pow(max(0.0, 1.0 - rise), 0.67);
    float along = (p.x - center.x) / max(0.015, width * taper);
    float fold = (sin(along * 1.9 + curl) * 0.29 + along * 0.08) * taper;
    float distance = abs(p.y - center.y - fold);
    float thickness = mix(0.105, 0.255, taper);
    float profile = 1.0 - smoothstep(0.69, 1.15, abs(along));
    float density = profile * (1.0 - smoothstep(thickness * 0.20, thickness * 1.3, distance));
    density *= (1.0 - smoothstep(0.85, 1.01, rise));
    float vein = along - 0.41 * sin(curl + 0.9) - 0.15;
    float core = exp(-vein * vein * 19.0) * (1.0 - smoothstep(0.35, 0.83, rise));
    return vec2(density, core * density);
  }

  // 涡流从柴堆向上移动。火焰中部彼此交叠，越高越容易拉成细丝。
  vec4 fuel(vec3 p) {
    float height = mix(0.034, 0.255, pow(fireHeat, 1.15));
    float y = max(0.0, p.y) / height;
    if (y > 1.18) return vec4(0.0);
    vec2 q = vec2(p.x / mix(0.105, 0.166, fireHeat), p.z / 0.079);
    float travel = p.y * 15.0 - fireTime * (2.5 + fireHeat * 1.65);
    vec3 flow = vec3(q.x * 2.35, travel, q.y * 1.85);
    float swirl = noise3(flow) - 0.5;
    float detail = noise3(flow * 2.15 + vec3(3.1, fireTime * 0.47, 8.1)) - 0.5;
    float unrest = y * (0.22 + fireHeat * 0.48);
    vec2 bend = vec2(
      swirl * 0.78 + sin(travel * 2.4 + q.y * 2.8) * 0.17,
      detail * 0.47 + sin(travel * 1.8 + q.x * 3.9) * 0.15
    );
    q += bend * (0.12 + unrest);
    float flutter = fireTime * 5.8;
    vec2 left = tongue(q, vec2(-0.47 - 0.29 * sin(y * 7.0 + flutter * 0.24) * y, 0.42 + y * 0.33),
      0.39, y, 0.68 + 0.17 * sin(flutter + 0.7) + swirl * 0.22, flutter * 0.42 + y * 8.2);
    vec2 center = tongue(q, vec2(0.025 + 0.38 * sin(y * 7.9 + flutter * 0.23) * y, -0.10 + y * 0.88),
      0.49, y, 1.00 + 0.14 * sin(flutter * 0.64 + 2.1) + swirl * 0.17, flutter * 0.33 + y * 7.1);
    vec2 right = tongue(q, vec2(0.49 + 0.31 * y * cos(y * 6.5 + flutter * 0.30), 0.28 + y * 0.58),
      0.38, y, 0.64 + 0.19 * sin(flutter * 0.83 - 1.7) + detail * 0.21, flutter * -0.39 + y * 8.9);
    float base = exp(-dot(q * vec2(1.46, 1.71), q * vec2(1.46, 1.71))) * 0.28
      * (1.0 - smoothstep(0.03, 0.31, y));
    float body = max(center.x, max(left.x, right.x)) + base;
    float vein = max(center.y, max(left.y, right.y));
    float filament = smoothstep(-0.34, 0.10, swirl + detail * 0.72);
    float lowerEdge = smoothstep(-0.015, 0.009, p.y + swirl * 0.025);
    float density = body * lowerEdge * (0.56 + filament * 0.47);
    float glow = (vein + base * 0.65) * (0.66 + 0.34 * filament);
    vec3 color = mix(vec3(0.62, 0.022, 0.001), vec3(1.0, 0.23, 0.008), sqrt(body));
    color = mix(color, vec3(1.0, 0.60, 0.05), smoothstep(0.12, 0.61, glow));
    color = mix(color, vec3(1.0, 0.92, 0.62), smoothstep(0.57, 0.90, glow));
    return vec4(color, density);
  }

  void main() {
    vec3 ray = normalize(vPoint - vEye);
    vec3 face = mix(volumeLow, volumeHigh, step(0.0, ray));
    vec3 safeRay = sign(ray) * max(abs(ray), vec3(0.00001));
    vec3 exitDist = abs((face - vPoint) / (safeRay + vec3(0.0000001)));
    float rayLength = min(exitDist.x, min(exitDist.y, exitDist.z));
    float stepLength = rayLength / 26.0;
    vec3 color = vec3(0.0);
    float opacity = 0.0;
    vec3 depthPoint = vPoint;
    for (int i = 0; i < 26; ++i) {
      vec3 p = vPoint + ray * (float(i) + 0.5) * stepLength;
      vec4 heat = fuel(p);
      float density = 1.0 - exp(-heat.a * stepLength * (59.0 + 17.0 * fireHeat));
      float contribution = (1.0 - opacity) * density;
      color += heat.rgb * contribution;
      if (opacity < 0.055 && contribution > 0.0001) depthPoint = p;
      opacity += contribution;
      if (opacity > 0.985) break;
    }
    if (opacity < 0.017) discard;
    // 用火焰本身的深度遮挡。柴木可以横在火焰前面，火根会出现在柴缝里。
    vec4 clip = fireToClip * vec4(depthPoint, 1.0);
    gl_FragDepth = clip.z / clip.w * 0.5 + 0.5;
    gl_FragColor = vec4(color / opacity, opacity * min(1.0, fireHeat * 5.0));
    #include <colorspace_fragment>
  }
`

const heatLevels = [0, 0.37, 0.68, 1] as const
const sparkCounts = [0, 3, 7, 13] as const

/** 创建体积火焰。炉砖和木柴按深度遮住火焰，火力越大，火舌越高。 */
export function createHearthFire(id: PotId): HearthFire {
  const root = new THREE.Group()
  const seed = id === 'wok'
    ? 0
    : 3.91
  root.name = `hearth_effect_${id}`
  const fireToClip = new THREE.Matrix4()
  const material = new THREE.ShaderMaterial({
    uniforms: {
      fireTime: { value: 0 },
      fireHeat: { value: 0 },
      fireToClip: { value: fireToClip },
    },
    vertexShader: fireVertex,
    fragmentShader: fireFragment,
    transparent: true,
    depthWrite: false,
    toneMapped: false,
  })
  const flame = new THREE.Mesh(new THREE.BoxGeometry(0.388, 0.293, 0.196).translate(0, 0.1285, 0), material)
  flame.name = '炉膛体积火焰'
  flame.visible = false
  flame.onBeforeRender = (_renderer, _scene, camera) => {
    fireToClip.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse).multiply(flame.matrixWorld)
  }
  root.add(flame)

  const light = new THREE.PointLight('#ff9f4a', 0, 0.34, 2)
  light.position.set(0, 0.078, 0.038)
  light.name = '炉膛跳动暖光'
  root.add(light)

  const sparks = new THREE.InstancedMesh(new THREE.IcosahedronGeometry(1, 0), new THREE.MeshBasicMaterial({
    color: '#fff7c5',
    toneMapped: false,
  }), sparkCounts[3])
  sparks.instanceMatrix.setUsage(THREE.DynamicDrawUsage)
  sparks.frustumCulled = false
  sparks.count = 0
  root.add(sparks)
  const sparkTransform = new THREE.Object3D()
  const sparkColor = new THREE.Color()
  const coalMaterials = new Set<THREE.MeshStandardMaterial>()
  let intensity = 0
  let coalHeat = 0
  let reflectedLight = 0

  return {
    root,
    get reflectedLight() {
      return reflectedLight
    },
    align(kitchen, hasStoneRange) {
      const fuel = kitchen.getObjectByName(`stove_fire_${id}`)
      const anchor = fuel?.getObjectByName(`stove_flame_origin_${id}`)
      const fallbackX = id === 'wok'
        ? -0.42
        : 0.43
      const stoneX = id === 'wok'
        ? -0.462
        : 0.461
      if (fuel && anchor) {
        fuel.position.x = fallbackX + (hasStoneRange
          ? 0
          : fallbackX - stoneX)
        fuel.position.y = 0.685 + (hasStoneRange ? 0 : 0.104)
        anchor.getWorldPosition(root.position)
      }
      else {
        if (fuel)
          fuel.position.y = 0.685 - (hasStoneRange ? 0.088 : 0)
        root.position.set(hasStoneRange ? stoneX : fallbackX, hasStoneRange ? 0.501 : 0.615, 0.440)
      }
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
      flame.visible = intensity > 0.045
      material.uniforms.fireTime.value = time
      material.uniforms.fireHeat.value = intensity
      const flicker = 0.98 + Math.sin(time * 9.2) * 0.10 + Math.sin(time * 17.3 + 0.6) * 0.08
        + Math.sin(time * 3.9 + 1.5) * 0.09
      reflectedLight = heat === 0
        ? 0
        : intensity ** 1.5 * flicker
      light.position.x = Math.sin(time * 4.8) * 0.028
      light.position.y = 0.036 + intensity * 0.063 + Math.sin(time * 7.4) * intensity * 0.012
      light.intensity = intensity ** 1.50 * 0.37 * flicker + coalHeat * 0.037
      coalMaterials.forEach((coal) => {
        coal.emissiveIntensity = coalHeat * (0.76 + intensity * 0.81) * flicker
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
