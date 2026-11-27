import * as THREE from 'three'

const BURNT_COLOR = new THREE.Color('#251a11')

/** 一份可以单独调整焦度的成品模型。 */
export interface DishGraphics {
  /** 经过居中和尺寸调整的菜品。 */
  root: THREE.Group
  /** 材质的初始颜色，用于随焦度变暗。 */
  colors: Map<THREE.MeshStandardMaterial, THREE.Color>
  /** 装入锅或餐盘时使用的缩放比例。 */
  fittedScale: number
}

/** 复用菜品几何体与贴图，创建材质可以独立变色的一份菜。 */
export function createDishGraphics(template: THREE.Group, width: number, height: number, tint: THREE.ColorRepresentation = '#ffffff'): DishGraphics {
  const root = new THREE.Group()
  const food = template.clone(true)
  const colors = new Map<THREE.MeshStandardMaterial, THREE.Color>()
  food.traverse((object) => {
    if (!(object instanceof THREE.Mesh))
      return
    object.userData.sharedGeometry = true
    object.userData.sharedTextures = true
    const sources = Array.isArray(object.material)
      ? object.material
      : [object.material]
    const materials = sources.map((source) => {
      const material = source.clone()
      if (material instanceof THREE.MeshStandardMaterial) {
        material.roughness = Math.max(0.62, material.roughness)
        material.color.multiply(new THREE.Color(tint))
        colors.set(material, material.color.clone())
      }
      return material
    })
    object.material = Array.isArray(object.material)
      ? materials
      : materials[0]
    object.castShadow = true
    object.receiveShadow = true
  })
  const bounds = new THREE.Box3().setFromObject(food)
  const size = bounds.getSize(new THREE.Vector3())
  food.position.sub(bounds.getCenter(new THREE.Vector3()))
  food.position.y += size.y / 2
  root.add(food)
  const fittedScale = Math.min(width / Math.max(size.x, size.z, 0.001), height / Math.max(size.y, 0.001))
  root.scale.setScalar(fittedScale)
  return { root, colors, fittedScale }
}

/** 按实际焦度调暗菜品，零焦度使用模型的原始颜色。 */
export function setDishScorch(dish: DishGraphics, scorch: number): void {
  dish.colors.forEach((base, material) => {
    material.color.copy(base).lerp(BURNT_COLOR, scorch * 0.88)
  })
}
