import type { PotView } from '../shared'
import * as THREE from 'three'

/** 一口锅的液面，以及随烹饪状态变化的水纹和油膜。 */
export interface BrothSurface {
  /** 放在锅内液面高度的圆盘。 */
  mesh: THREE.Mesh<THREE.CircleGeometry, THREE.MeshPhysicalMaterial>
  /** 更新液体颜色、热对流和工具划过液面后的水纹。 */
  update: (state: PotView, seconds: number, dt: number, radius: number, stirPoint?: THREE.Vector3) => void
}

const surfaceVaryings = /* glsl */ `
  varying vec2 brothPoint;
  varying vec3 brothTangentX;
  varying vec3 brothTangentY;
`

const surfaceWaves = /* glsl */ `
  uniform float brothTime;
  uniform float brothHeat;
  uniform float brothBoil;
  uniform float brothStir;
  uniform float brothOil;
  uniform vec2 brothWake;

  // 局部圆波向外传播，到锅壁前逐渐变平。
  float brothRing(vec2 p, vec2 center, float spacing, float rate) {
    float r = distance(p, center);
    return sin(r * spacing - brothTime * rate) * exp(-r * 2.85) * smoothstep(0.0, 0.11, r);
  }

  float brothHeight(vec2 p) {
    float drift = sin(dot(p, vec2(12.0, 8.0)) - brothTime * 1.8) * 0.0011;
    float convection = brothRing(p, vec2(-0.26, 0.13), 49.0, 8.2) * 0.0041
      + brothRing(p, vec2(0.40, -0.28), 56.0, 10.1) * 0.0035
      + brothRing(p, vec2(0.23, 0.40), 38.0, 6.6) * 0.0039;
    float bubbling = brothRing(p, vec2(0.03, 0.13), 68.0, 13.6) * 0.0031
      + brothRing(p, vec2(-0.48, -0.13), 58.0, 11.9) * 0.0044;
    float wake = brothRing(p, brothWake, 33.0, 12.4) * 0.014;
    float rim = 1.0 - smoothstep(0.87, 1.0, length(p));
    return rim * (drift + brothHeat * convection + brothBoil * bubbling + brothStir * wake);
  }

  // 薄薄的油膜随水慢慢流动，反光集中在分散的小片上。
  float brothOilPatch(vec2 p) {
    vec2 q = p + vec2(sin(p.y * 8.0 - brothTime * 0.53), cos(p.x * 6.0 + brothTime * 0.41)) * 0.13;
    float film = sin(q.x * 23.0 - q.y * 12.0) * sin(q.y * 22.0 + q.x * 4.5)
      + sin(dot(q, vec2(14.5, 22.0))) * 0.43;
    return brothOil * smoothstep(0.30, 1.06, film);
  }
`

const tomatoBroth = new THREE.Color('#c9773e')
const soyBroth = new THREE.Color('#784822')
const scorchedBroth = new THREE.Color('#4d341d')

/** 创建清汤或薄油。调整表面法线，让屋内光源和窗光随水波一起反射。 */
export function createBrothSurface(): BrothSurface {
  const uniforms = {
    brothTime: { value: 0 },
    brothHeat: { value: 0 },
    brothBoil: { value: 0 },
    brothStir: { value: 0 },
    brothOil: { value: 0 },
    brothWake: {
      value: new THREE.Vector2(),
    },
  }
  const material = new THREE.MeshPhysicalMaterial({
    color: '#c08f54',
    ior: 1.333,
    roughness: 0.19,
    specularIntensity: 0.56,
    clearcoat: 0.12,
    clearcoatRoughness: 0.22,
    transparent: true,
    opacity: 0.51,
    depthWrite: false,
  })
  material.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, uniforms)
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', `#include <common>\n${surfaceVaryings}`)
      .replace('#include <begin_vertex>', /* glsl */ `
        #include <begin_vertex>
        brothPoint = position.xy;
        brothTangentX = normalize(normalMatrix * vec3(1.0, 0.0, 0.0));
        brothTangentY = normalize(normalMatrix * vec3(0.0, 1.0, 0.0));
      `)
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', `#include <common>\n${surfaceVaryings}\n${surfaceWaves}`)
      .replace('#include <roughnessmap_fragment>', /* glsl */ `
        #include <roughnessmap_fragment>
        float oilPatch = brothOilPatch(brothPoint);
        roughnessFactor = mix(roughnessFactor, 0.075, oilPatch);
      `)
      .replace('#include <normal_fragment_maps>', /* glsl */ `
        #include <normal_fragment_maps>
        float h = brothHeight(brothPoint);
        float gx = (brothHeight(brothPoint + vec2(0.009, 0.0)) - h) / 0.009;
        float gy = (brothHeight(brothPoint + vec2(0.0, 0.009)) - h) / 0.009;
        normal = normalize(normal - gx * brothTangentX - gy * brothTangentY);
        float grazing = 1.0 - saturate(dot(normal, normalize(vViewPosition)));
        float meniscus = smoothstep(0.96, 1.0, length(brothPoint));
        diffuseColor.a = min(0.82, opacity + 0.32 * pow(grazing, 4.0) + oilPatch * 0.12 + meniscus * 0.13);
        diffuseColor.rgb *= 1.0 + oilPatch * vec3(0.19, 0.08, -0.07);
      `)
      .replace('#include <clearcoat_normal_fragment_maps>', /* glsl */ `
        #include <clearcoat_normal_fragment_maps>
        #ifdef USE_CLEARCOAT
          clearcoatNormal = normal;
        #endif
      `)
  }
  material.customProgramCacheKey = () => 'broth-surface'

  const mesh = new THREE.Mesh(new THREE.CircleGeometry(1, 72), material)
  mesh.name = '锅内汤面'
  mesh.rotation.x = -Math.PI / 2
  mesh.receiveShadow = true
  mesh.visible = false
  return {
    mesh,
    update(state, seconds, dt, radius, stirPoint) {
      uniforms.brothTime.value = seconds
      uniforms.brothHeat.value = THREE.MathUtils.smoothstep(state.temperature, 48, 97)
      uniforms.brothBoil.value = state.boiling ? 1 : 0
      const oil = state.contents.oil ?? 0
      const hasWater = state.water > 0.08
      const soy = Math.min(1, state.contents.soy ?? 0)
      uniforms.brothOil.value = hasWater
        ? Math.min(0.92, 0.22 + oil * 0.32)
        : 1
      if (stirPoint)
        uniforms.brothWake.value.set(stirPoint.x / radius, -stirPoint.z / radius)
      const stirring = stirPoint
        ? 1 - THREE.MathUtils.smoothstep(stirPoint.y - mesh.position.y, 0.018, 0.076)
        : 0
      uniforms.brothStir.value = THREE.MathUtils.damp(uniforms.brothStir.value, stirring, 9, dt)
      material.color.set(hasWater ? '#bd8d53' : '#cea154')
      if (state.contents.tomato)
        material.color.lerp(tomatoBroth, 0.26)
      material.color.lerp(soyBroth, soy * 0.54).lerp(scorchedBroth, state.scorch * 0.77)
      material.opacity = hasWater
        ? 0.51 + soy * 0.12
        : 0.28
    },
  }
}
