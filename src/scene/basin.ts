import * as THREE from 'three'
import { Reflector } from 'three/addons/objects/Reflector.js'

// 从石槽模型截得。槽底和槽口在局部坐标中的高度约为 0.14 和 0.33。
const waterLevel = 0.245
const waterOutline = [
  [-0.385, -0.106],
  [-0.363, -0.162],
  [-0.327, -0.196],
  [-0.205, -0.202],
  [-0.026, -0.207],
  [0.162, -0.206],
  [0.348, -0.199],
  [0.402, -0.176],
  [0.423, -0.130],
  [0.418, 0.097],
  [0.407, 0.152],
  [0.386, 0.185],
  [0.322, 0.198],
  [0.168, 0.204],
  [-0.032, 0.207],
  [-0.229, 0.202],
  [-0.305, 0.197],
  [-0.352, 0.181],
  [-0.382, 0.111],
  [-0.388, 0.027],
] as const

const waterReflection = {
  uniforms: {
    color: { value: null },
    tDiffuse: { value: null },
    textureMatrix: { value: null },
    waterTime: { value: 0 },
  },
  vertexShader: /* glsl */ `
    uniform mat4 textureMatrix;
    varying vec4 reflectedUv;
    varying vec3 worldPoint;

    void main() {
      reflectedUv = textureMatrix * vec4(position, 1.0);
      worldPoint = (modelMatrix * vec4(position, 1.0)).xyz;
      gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
    }
  `,
  fragmentShader: /* glsl */ `
    uniform sampler2D tDiffuse;
    uniform float waterTime;
    varying vec4 reflectedUv;
    varying vec3 worldPoint;

    void main() {
      vec2 p = worldPoint.xz;
      float waveA = sin(dot(p, vec2(55.0, 28.0)) - waterTime * 1.06);
      float waveB = sin(dot(p, vec2(-46.0, 75.0)) + waterTime * 1.45);
      vec2 ripple = vec2(waveA * 0.87 - waveB * 0.28, waveA * 0.46 + waveB * 0.62);
      vec3 normal = normalize(vec3(ripple.x * 0.023, 1.0, ripple.y * 0.023));
      float facing = clamp(dot(normal, normalize(cameraPosition - worldPoint)), 0.0, 1.0);
      float fresnel = 0.020 + 0.980 * pow(1.0 - facing, 5.0);
      vec2 uv = reflectedUv.xy / reflectedUv.w + ripple * vec2(0.0040, 0.0054);
      vec3 reflection = texture2D(tDiffuse, clamp(uv, 0.0, 1.0)).rgb;
      float reflectedLuma = dot(reflection, vec3(0.2126, 0.7152, 0.0722));
      reflection = mix(reflection, vec3(reflectedLuma), 0.22);
      vec3 reflectedColor = mix(vec3(0.066, 0.103, 0.096), reflection * 1.13, 0.77);
      gl_FragColor = vec4(reflectedColor, 0.19 + 0.86 * fresnel);
      #include <tonemapping_fragment>
      #include <colorspace_fragment>
    }
  `,
}

/** 在石槽内加入浅水，让玩家透过水看到槽底，并在斜视时看到房间倒影。 */
export function addBasinWater(interior: THREE.Object3D): void {
  const basin = interior.getObjectByName('左案手凿石槽')
  if (!basin)
    return

  // 水面边沿落在内壁后方，石材深度会遮住超出不规则槽口的部分。
  const outline = new THREE.Shape(waterOutline.map(([x, z]) => new THREE.Vector2(x, -z)))
  const water = new Reflector(new THREE.ShapeGeometry(outline), {
    shader: waterReflection,
    textureWidth: 384,
    textureHeight: 256,
    multisample: 0,
    clipBias: 0.0005,
  })
  const material = water.material as THREE.ShaderMaterial
  material.transparent = true
  material.depthWrite = false
  material.addEventListener('dispose', () => water.getRenderTarget().dispose())
  water.name = '石槽清水'
  water.rotation.x = -Math.PI / 2
  water.position.y = waterLevel

  const reflect = water.onBeforeRender
  const lastView = new THREE.Matrix4().makeScale(0, 0, 0)
  const lastProjection = new THREE.Matrix4().makeScale(0, 0, 0)
  let lastCapture = -Infinity
  water.onBeforeRender = (renderer, scene, camera, geometry, activeMaterial, group) => {
    const seconds = performance.now() / 1000
    material.uniforms.waterTime.value = seconds
    // 波纹每帧移动。镜头静止时复用倒影，环顾时限制倒影的绘制频率。
    if (seconds - lastCapture < 0.12)
      return
    const moved = camera.matrixWorld.elements.some((value, index) => Math.abs(value - lastView.elements[index]) > 0.002)
    if (!moved && lastProjection.equals(camera.projectionMatrix))
      return
    lastCapture = seconds
    lastView.copy(camera.matrixWorld)
    lastProjection.copy(camera.projectionMatrix)
    reflect.call(water, renderer, scene, camera, geometry, activeMaterial, group)
  }
  basin.add(water)
}
