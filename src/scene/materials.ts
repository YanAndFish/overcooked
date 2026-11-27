import * as THREE from 'three'

/** 斜看地面、石墙与长案时沿纹理方向采样，使表面细纹延伸到远处。 */
export function filterRoomTextures(model: THREE.Object3D, samples: number): void {
  model.traverse((part) => {
    if (!(part instanceof THREE.Mesh))
      return
    const materials = Array.isArray(part.material)
      ? part.material
      : [part.material]
    for (const material of materials) {
      if (!(material instanceof THREE.MeshStandardMaterial))
        continue
      for (const texture of [material.map, material.normalMap, material.roughnessMap]) {
        if (texture && texture.anisotropy < samples) {
          texture.anisotropy = samples
          texture.needsUpdate = true
        }
      }
    }
  })
}

/** 创建细密且深浅不均的旧铁锤纹。 */
function ironTexture(): THREE.CanvasTexture {
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = 128
  const context = canvas.getContext('2d')!
  context.fillStyle = '#b3b3b3'
  context.fillRect(0, 0, 128, 128)
  for (let i = 0; i < 120; i++) {
    const x = ((i * 79) % 127)
    const y = ((i * 47) % 127)
    const radius = 4 + (i % 5)
    const gradient = context.createRadialGradient(x, y, 0, x, y, radius)
    gradient.addColorStop(0, '#797979')
    gradient.addColorStop(0.65, '#a4a4a4')
    gradient.addColorStop(1, '#bcbcbc')
    context.fillStyle = gradient
    context.fillRect(x - radius, y - radius, radius * 2, radius * 2)
  }
  const texture = new THREE.CanvasTexture(canvas)
  texture.wrapS = texture.wrapT = THREE.RepeatWrapping
  texture.repeat.set(6, 2.4)
  return texture
}

/** 创建沿握柄延伸的红棕旧木纹。 */
function woodTexture(): THREE.CanvasTexture {
  const canvas = document.createElement('canvas')
  canvas.width = 128
  canvas.height = 512
  const context = canvas.getContext('2d')!
  context.fillStyle = '#663721'
  context.fillRect(0, 0, 128, 512)
  for (let i = 0; i < 110; i++) {
    context.strokeStyle = i % 3
      ? 'rgba(36,17,8,.22)'
      : 'rgba(184,116,67,.24)'
    context.lineWidth = 0.45 + (i % 3) * 0.5
    context.beginPath()
    for (let j = 0; j <= 16; j++) {
      const x = i * 1.2 + Math.sin(j * 0.4 + i * 1.8) * 1.8
      if (j === 0)
        context.moveTo(x, 0)
      else context.lineTo(x, j * 32)
    }
    context.stroke()
  }
  const texture = new THREE.CanvasTexture(canvas)
  texture.colorSpace = THREE.SRGBColorSpace
  texture.wrapS = texture.wrapT = THREE.RepeatWrapping
  return texture
}

/** 给没有贴图坐标的锅体生成圆柱坐标，握柄则沿最长方向展开。 */
function addSurfaceUV(mesh: THREE.Mesh, wood: boolean): void {
  const geometry = mesh.geometry as THREE.BufferGeometry
  if (geometry.attributes.uv)
    return
  geometry.computeBoundingBox()
  const bounds = geometry.boundingBox!
  const center = bounds.getCenter(new THREE.Vector3())
  const size = bounds.getSize(new THREE.Vector3())
  const vertices = geometry.attributes.position as THREE.BufferAttribute
  const uv = new Float32Array(vertices.count * 2)
  const alongX = wood && size.x > size.y && size.x > size.z
  const alongZ = wood && size.z > size.y && size.z > size.x
  for (let i = 0; i < vertices.count; i++) {
    const x = vertices.getX(i) - center.x
    const y = vertices.getY(i) - center.y
    const z = vertices.getZ(i) - center.z
    uv[i * 2] = Math.atan2(alongX ? y : x, alongZ ? y : z) / (Math.PI * 2) + 0.5
    uv[i * 2 + 1] = alongX
      ? x / size.x
      : alongZ
        ? z / size.z
        : y / Math.max(size.y, 0.01)
  }
  geometry.setAttribute('uv', new THREE.BufferAttribute(uv, 2))
}

/** 让铁锅带轻微锤纹和磨亮的口沿，让木柄呈现旧红棕木纹。 */
export function ageCookware(kitchen: THREE.Object3D): void {
  const iron = ironTexture()
  const wood = woodTexture()
  let ironUsed = false
  let woodUsed = false
  for (const id of ['wok', 'stockpot']) {
    kitchen.getObjectByName(`pot_${id}`)?.traverse((object) => {
      if (!(object instanceof THREE.Mesh))
        return
      const isWood = object.name.includes('木')
      const rim = object.name.includes('边缘')
      addSurfaceUV(object, isWood)
      const sources = Array.isArray(object.material)
        ? object.material
        : [object.material]
      const materials = sources.map((source) => {
        const material = source.clone() as THREE.MeshStandardMaterial
        if (material.map || material.normalMap || material.roughnessMap)
          return material
        material.color.set(isWood
          ? '#d0a688'
          : rim ? '#716554' : '#514638')
        material.metalness = isWood
          ? 0
          : rim ? 0.68 : 0.5
        material.roughness = isWood
          ? 0.76
          : rim ? 0.38 : 0.78
        material.map = isWood ? wood : null
        material.roughnessMap = isWood ? null : iron
        material.bumpMap = iron
        material.bumpScale = isWood ? 0.002 : 0.0035
        ironUsed = true
        woodUsed ||= isWood
        return material
      })
      object.material = Array.isArray(object.material)
        ? materials
        : materials[0]
    })
  }
  if (!ironUsed)
    iron.dispose()
  if (!woodUsed)
    wood.dispose()
}

/** 把番茄果肉调成熟红色，同时保留绿色萼片。 */
export function ripenTomato(model: THREE.Object3D): void {
  model.traverse((object) => {
    if (!(object instanceof THREE.Mesh))
      return
    const sources = Array.isArray(object.material)
      ? object.material
      : [object.material]
    const materials = sources.map((source) => {
      const material = source.clone() as THREE.MeshStandardMaterial
      material.roughness = Math.max(0.47, material.roughness)
      material.onBeforeCompile = (shader) => {
        shader.fragmentShader = shader.fragmentShader.replace('#include <map_fragment>', `
          #include <map_fragment>
          float ripeTomatoMask = smoothstep(0.015, 0.12, diffuseColor.r - diffuseColor.g);
          diffuseColor.rgb *= mix(vec3(1.0), vec3(0.92, 0.24, 0.13), ripeTomatoMask);
        `)
      }
      material.customProgramCacheKey = () => 'ripe-tomato'
      return material
    })
    object.material = Array.isArray(object.material)
      ? materials
      : materials[0]
  })
}
