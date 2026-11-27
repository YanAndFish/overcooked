import type { IngredientId, MarketFoodId } from '../shared'
import * as THREE from 'three'

/** 整个食材与刀工切片在台面上的最长边，单位为米。 */
const wholeWidths: Record<MarketFoodId, number> = {
  'potato': 0.17,
  'carrot': 0.24,
  'bell-pepper': 0.17,
  'eggplant': 0.25,
  'lotus-root': 0.23,
  'corn': 0.23,
}

const cutWidths: Record<MarketFoodId, number> = {
  'potato': 0.097,
  'carrot': 0.073,
  'bell-pepper': 0.087,
  'eggplant': 0.084,
  'lotus-root': 0.10,
  'corn': 0.084,
}

const skinColors: Record<MarketFoodId, string> = {
  'potato': '#b48850',
  'carrot': '#e67122',
  'bell-pepper': '#477929',
  'eggplant': '#573260',
  'lotus-root': '#c4a77e',
  'corn': '#e4b339',
}

/** 判断食材是否有成套的整料和切片模型。 */
export function isMarketFood(id: IngredientId): id is MarketFoodId {
  return Object.hasOwn(wholeWidths, id)
}

/** 为尚在下载的食材保留与其颜色、长短和切法对应的外形。 */
function previewPiece(id: MarketFoodId, cut: boolean, chunky: boolean): THREE.Mesh {
  let geometry: THREE.BufferGeometry
  if (cut && id === 'lotus-root') {
    const disc = new THREE.Shape()
    disc.absarc(0, 0, 0.5, 0, Math.PI * 2, false)
    for (let i = 0; i < 7; i++) {
      const theta = i * Math.PI * 2 / 7
      const hole = new THREE.Path()
      hole.absarc(Math.cos(theta) * 0.29, Math.sin(theta) * 0.29, 0.088, 0, Math.PI * 2, true)
      disc.holes.push(hole)
    }
    geometry = new THREE.ExtrudeGeometry(disc, { depth: 0.13, bevelEnabled: false, curveSegments: 9 })
    geometry.rotateX(-Math.PI / 2)
  }
  else if (cut && id === 'potato') {
    geometry = new THREE.BoxGeometry(1, chunky ? 0.63 : 0.13, chunky ? 0.79 : 0.13)
  }
  else if (id === 'carrot' || id === 'corn') {
    geometry = new THREE.CylinderGeometry(0.44, id === 'carrot' && !cut
      ? 0.06
      : 0.42, cut ? 0.38 : 1.65, 16)
    geometry.rotateZ(cut ? 0.27 : 1.4)
  }
  else {
    geometry = new THREE.SphereGeometry(0.5, 14, 10)
    geometry.scale(id === 'eggplant'
      ? 1.7
      : 1.1, cut ? 0.46 : 0.88, cut ? 0.67 : 0.93)
  }
  const color = cut && id === 'potato'
    ? '#eed18d'
    : skinColors[id]
  return new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({ color, roughness: 0.55 }))
}

/** 复制实例材质，让一口锅内的焦色只作用于这份食材。 */
function portion(id: MarketFoodId, cut: boolean, source?: THREE.Object3D, chunky = false): THREE.Group {
  const original = (chunky && id === 'potato'
    ? source?.getObjectByName('chunk')
    : undefined)
  ?? source?.getObjectByName(cut ? 'cut' : 'whole')
  const item = original
    ? original.clone(true)
    : previewPiece(id, cut, chunky)
  item.traverse((child) => {
    if (!(child instanceof THREE.Mesh))
      return
    if (original) {
      child.userData.sharedGeometry = true
      child.userData.sharedTextures = true
      child.material = Array.isArray(child.material)
        ? child.material.map(material => material.clone())
        : child.material.clone()
    }
    child.castShadow = true
    child.receiveShadow = true
  })
  const bounds = new THREE.Box3().setFromObject(item)
  const center = bounds.getCenter(new THREE.Vector3())
  const size = bounds.getSize(new THREE.Vector3())
  if (!cut)
    center.y = bounds.min.y
  item.position.sub(center)
  const root = new THREE.Group()
  root.add(item)
  const length = cut ? cutWidths[id] : wholeWidths[id]
  root.scale.setScalar(length / Math.max(size.x, size.y, size.z, 0.001))
  return root
}

/** 把整料放在原点上方，可直接摆上料碟或拿在手中。 */
export function createMarketWhole(id: MarketFoodId, source?: THREE.Object3D): THREE.Group {
  return portion(id, false, source)
}

/** 创建以自身为中心的一块切片。汤菜和地三鲜可选择块状土豆。 */
export function createMarketCut(id: MarketFoodId, source?: THREE.Object3D, variant = 0, style?: 'chunk'): THREE.Group {
  const cut = portion(id, true, source, style === 'chunk')
  cut.children[0].rotation.y += variant * 0.51
  return cut
}
