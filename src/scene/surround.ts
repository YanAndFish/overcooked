import * as THREE from 'three'

/** 创建完整的墙、顶和地板，在全景加载前承接侧面与上下视野。 */
export function createRoomSurround(): THREE.Group {
  const root = new THREE.Group()
  root.name = '完整厨房外围'
  const stoneCanvas = document.createElement('canvas')
  stoneCanvas.width = stoneCanvas.height = 256
  const context = stoneCanvas.getContext('2d')!
  context.fillStyle = '#66503b'
  context.fillRect(0, 0, 256, 256)
  for (let row = 0; row < 6; row++) {
    for (let column = -1; column < 5; column++) {
      const shade = 102 + ((row * 23 + column * 19 + 70) % 35)
      context.fillStyle = `rgb(${shade + 22},${shade},${shade - 24})`
      context.fillRect(column * 65 + (row % 2) * 32 + 3, row * 43 + 3, 60, 37)
    }
  }
  const stone = new THREE.CanvasTexture(stoneCanvas)
  stone.colorSpace = THREE.SRGBColorSpace
  stone.wrapS = stone.wrapT = THREE.RepeatWrapping
  stone.repeat.set(3, 2)
  const wall = new THREE.MeshStandardMaterial({ map: stone, roughness: 0.96, side: THREE.DoubleSide })
  const wood = new THREE.MeshStandardMaterial({ color: '#67422b', roughness: 0.86, side: THREE.DoubleSide })
  const add = (size: [number, number, number], position: [number, number, number], material: THREE.Material) => {
    const mesh = new THREE.Mesh(new THREE.BoxGeometry(...size), material)
    mesh.position.set(...position)
    mesh.receiveShadow = true
    root.add(mesh)
  }
  add([6.8, 1.2, 0.12], [0, 0.55, -1.3], wall)
  add([6.8, 0.55, 0.12], [0, 3.1, -1.3], wall)
  add([0.8, 2, 0.12], [-2.85, 1.9, -1.3], wall)
  add([0.8, 2, 0.12], [2.85, 1.9, -1.3], wall)
  add([0.12, 3.5, 5.4], [-3.35, 1.7, 1.35], wall)
  add([0.12, 3.5, 5.4], [3.35, 1.7, 1.35], wall)
  add([6.8, 0.1, 5.5], [0, -0.05, 1.35], wood)
  add([6.8, 0.1, 5.5], [0, 3.35, 1.35], wood)
  for (let i = 0; i < 7; i++)
    add([0.13, 0.2, 5.5], [-3 + i, 3.17, 1.35], wood)
  return root
}
