import * as THREE from 'three'

/** 图片边缘留出的范围，用于轻微转头时显示周边内容。 */
export const BACKDROP_CROP = 0.94

/** 让环境图片随初始镜头铺满画面，同时给轻微环视留出范围。 */
export class KitchenBackdrop {
  /** 背景所在的三维平面。 */
  readonly mesh: THREE.Mesh<THREE.PlaneGeometry, THREE.MeshBasicMaterial>
  /** 图片的原始宽高比。 */
  private readonly imageAspect: number

  /** 创建不受实时灯光影响的环境烘焙面。 */
  constructor(texture: THREE.Texture) {
    texture.colorSpace = THREE.SRGBColorSpace
    texture.wrapS = THREE.ClampToEdgeWrapping
    texture.wrapT = THREE.ClampToEdgeWrapping
    const image = texture.image as HTMLImageElement
    this.imageAspect = image.width / image.height
    this.mesh = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshBasicMaterial({
      map: texture,
      depthWrite: false,
      depthTest: false,
      toneMapped: false,
    }))
    this.mesh.name = '中世纪厨房环境烘焙'
    this.mesh.renderOrder = -1000
    this.mesh.frustumCulled = false
  }

  /** 按初始观察方向调整背景，竖屏时从图片中央裁取画面。 */
  resize(camera: THREE.PerspectiveCamera, pitch: number): void {
    const distance = 7
    const overscan = 1.4
    const rotation = new THREE.Quaternion().setFromEuler(new THREE.Euler(pitch, 0, 0, 'YXZ'))
    this.mesh.quaternion.copy(rotation)
    this.mesh.position.copy(camera.position).add(new THREE.Vector3(0, 0, -distance).applyQuaternion(rotation))
    const height = 2 * distance * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2))
    this.mesh.scale.set(height * camera.aspect * overscan, height * overscan, 1)
    const uv = this.mesh.geometry.attributes.uv as THREE.BufferAttribute
    const cropX = Math.min(1, camera.aspect / this.imageAspect) * BACKDROP_CROP
    const cropY = Math.min(1, this.imageAspect / camera.aspect) * BACKDROP_CROP
    const coordinates = [
      [0, 1],
      [1, 1],
      [0, 0],
      [1, 0],
    ]
    coordinates.forEach(([x, y], index) => {
      uv.setXY(index, 0.5 + (x - 0.5) * overscan * cropX, 0.5 + (y - 0.5) * overscan * cropY)
    })
    uv.needsUpdate = true
  }
}
