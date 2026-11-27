import type { PotId } from '../shared'
import * as THREE from 'three'

/** 创建沿 +Y 延伸、铲面朝 +Z 的锅铲或汤勺。 */
export function createFallbackTool(id: PotId): THREE.Group {
  const tool = new THREE.Group()
  const wood = new THREE.MeshStandardMaterial({ color: '#775133', roughness: 0.78 })
  const iron = new THREE.MeshStandardMaterial({
    color: '#555046',
    roughness: 0.48,
    metalness: 0.55,
    side: THREE.DoubleSide,
  })
  const handle = new THREE.Mesh(new THREE.CylinderGeometry(0.025, 0.033, 0.63, 12), wood)
  handle.position.y = 0.315
  tool.add(handle)
  const neck = new THREE.Mesh(new THREE.CylinderGeometry(0.014, 0.018, 0.22, 10), iron)
  neck.position.y = 0.68
  tool.add(neck)
  if (id === 'wok') {
    const shape = new THREE.Shape()
    shape.moveTo(-0.095, 0.76)
    shape.lineTo(-0.145, 0.98)
    shape.quadraticCurveTo(0, 1.035, 0.145, 0.98)
    shape.lineTo(0.095, 0.76)
    shape.closePath()
    for (let i = -1; i <= 1; i++) {
      const slot = new THREE.Path()
      const x = i * 0.055
      slot.moveTo(x - 0.009, 0.83)
      slot.lineTo(x - 0.009, 0.95)
      slot.lineTo(x + 0.009, 0.95)
      slot.lineTo(x + 0.009, 0.83)
      slot.closePath()
      shape.holes.push(slot)
    }
    const blade = new THREE.Mesh(new THREE.ExtrudeGeometry(shape, {
      depth: 0.016,
      bevelEnabled: true,
      bevelSize: 0.006,
      bevelThickness: 0.003,
      bevelSegments: 2,
      steps: 1,
    }), iron)
    blade.position.z = -0.008
    tool.add(blade)
  }
  else {
    const bowlGeometry = new THREE.SphereGeometry(0.12, 24, 14, 0, Math.PI * 2, Math.PI / 2, Math.PI / 2)
    bowlGeometry.rotateX(Math.PI / 2)
    const bowl = new THREE.Mesh(bowlGeometry, iron)
    bowl.scale.z = 0.7
    bowl.position.y = 0.885
    tool.add(bowl)
    const rim = new THREE.Mesh(new THREE.TorusGeometry(0.12, 0.008, 8, 40), iron)
    rim.position.y = 0.885
    tool.add(rim)
  }
  return tool
}

/** 将工具头放在锅内，并让铲面或勺碗朝向玩家。 */
export function placeCookingTool(model: THREE.Group, id: PotId, shared = false): THREE.Group {
  const placement = new THREE.Group()
  const tool = model.clone(true)
  tool.position.set(0, -0.88, 0)
  tool.traverse((object) => {
    if (object instanceof THREE.Mesh) {
      object.castShadow = true
      object.receiveShadow = true
      if (shared)
        object.userData.sharedResources = true
    }
  })
  placement.add(tool)
  placement.scale.setScalar(id === 'wok'
    ? 0.5
    : 0.55)
  const direction = new THREE.Vector3(id === 'wok'
    ? -0.35
    : -0.3, 0.025, -0.43).normalize()
  const face = new THREE.Vector3(0, 0.55, 1)
  face.addScaledVector(direction, -face.dot(direction)).normalize()
  const across = new THREE.Vector3().crossVectors(direction, face).normalize()
  placement.quaternion.setFromRotationMatrix(new THREE.Matrix4().makeBasis(across, direction, face))
  return placement
}
