import * as THREE from 'three'

/** 沿窗内的光路采样空气。每层只散射太阳实际照到的光，并受前方实物遮挡。 */
export function createWindowAir(direction: THREE.Vector3, touch: boolean): THREE.Mesh {
  const positions: number[] = []
  const indices: number[] = []
  const layers = touch ? 10 : 18
  const reach = 1.53
  for (let layer = 0; layer < layers; layer++) {
    const distance = (layer + 0.5) / layers * reach
    const dx = distance * direction.x / direction.z
    const dy = distance * direction.y / direction.z
    const start = positions.length / 3
    for (const [x, y] of [
      [-1.81, 1.30],
      [1.45, 1.30],
      [1.45, 2.69],
      [-1.81, 2.69],
    ])
      positions.push(x + dx, y + dy, -0.86 + distance)
    indices.push(start, start + 1, start + 2, start, start + 2, start + 3)
  }
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3))
  geometry.setIndex(indices)
  const material = new THREE.ShaderMaterial({
    lights: true,
    uniforms: THREE.UniformsUtils.merge([
      THREE.UniformsLib.lights,
      {
        layerDepth: { value: reach / layers },
        sunDirection: { value: direction },
      },
    ]),
    vertexShader: /* glsl */ `
      varying vec3 airAt;
      #if defined(USE_SHADOWMAP) && NUM_DIR_LIGHT_SHADOWS > 0
        uniform mat4 directionalShadowMatrix[NUM_DIR_LIGHT_SHADOWS];
        varying vec3 shadowAt;
      #endif
      void main() {
        vec4 p = modelMatrix * vec4(position, 1.0);
        airAt = p.xyz;
        #if defined(USE_SHADOWMAP) && NUM_DIR_LIGHT_SHADOWS > 0
          vec4 shadow = directionalShadowMatrix[0] * p;
          shadowAt = shadow.xyz / shadow.w;
        #endif
        gl_Position = projectionMatrix * viewMatrix * p;
      }
    `,
    fragmentShader: /* glsl */ `
      uniform float layerDepth;
      uniform vec3 sunDirection;
      varying vec3 airAt;
      #if defined(SHADOWMAP_TYPE_PCF) && NUM_DIR_LIGHT_SHADOWS > 0
        uniform highp sampler2DShadow directionalShadowMap[NUM_DIR_LIGHT_SHADOWS];
        varying vec3 shadowAt;
      #endif
      void main() {
        #if defined(SHADOWMAP_TYPE_PCF) && NUM_DIR_LIGHT_SHADOWS > 0
          float sun = texture(directionalShadowMap[0], vec3(shadowAt.xy, shadowAt.z - 0.00002));
          if (sun < 0.002) discard;
          vec3 ray = normalize(airAt - cameraPosition);
          float travel = airAt.z + 0.86;
          vec2 pane = airAt.xy - travel * sunDirection.xy / sunDirection.z;
          vec2 edge = smoothstep(vec2(-1.81, 1.30), vec2(-1.63, 1.44), pane)
                    * (1.0 - smoothstep(vec2(1.28, 2.54), vec2(1.45, 2.69), pane));
          float density = exp(-travel * 1.4) * edge.x * edge.y;
          float forwardScatter = 0.30 + 0.7 * pow(max(0.0, dot(ray, sunDirection)), 3.0);
          float alpha = 0.105 * density * sun * forwardScatter * layerDepth / max(0.35, abs(ray.z));
          gl_FragColor = vec4(1.0, 0.68, 0.34, alpha);
          #include <colorspace_fragment>
        #else
          discard;
        #endif
      }
    `,
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.FrontSide,
    toneMapped: false,
  })
  const volume = new THREE.Mesh(geometry, material)
  volume.name = '格窗内的斜阳'
  volume.receiveShadow = true
  return volume
}
