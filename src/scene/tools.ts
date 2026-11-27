import type { PotId } from '../shared'
import * as THREE from 'three'
import { COOKWARE } from './cookware'

/** 一次翻炒或搅汤的时长，单位为秒。 */
export const STIR_DURATION = 1.25

const toolAxis = new THREE.Vector3()
const toolFace = new THREE.Vector3()
const toolAcross = new THREE.Vector3()
const toolBasis = new THREE.Matrix4()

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

/** 把工具的转动中心移到铲面或勺碗，按实物长度缩放。 */
export function placeCookingTool(model: THREE.Group, id: PotId, shared = false): THREE.Group {
  const placement = new THREE.Group()
  const tool = model.clone(true)
  const bounds = new THREE.Box3().setFromObject(tool, true)
  const head = bounds.getCenter(new THREE.Vector3())
  head.y = THREE.MathUtils.lerp(bounds.min.y, bounds.max.y, 0.88)
  tool.position.sub(head)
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
    ? 0.49
    : 0.53)
  return placement
}

/** 在锅内完成翻炒或搅动。动作两端先把工具头抬过锅沿，再向外移动。 */
export function updateCookingToolPose(tool: THREE.Group, id: PotId, time: number, surfaceY: number): void {
  const position = THREE.MathUtils.clamp(time / STIR_DURATION, 0, 1)
  const travel = THREE.MathUtils.smoothstep(position, 0, 0.26)
    * (1 - THREE.MathUtils.smoothstep(position, 0.72, 1))
  const sweep = THREE.MathUtils.smoothstep(position, 0.19, 0.84)
  const angle = sweep * Math.PI * 2
  const wok = id === 'wok'
  const side = wok
    ? -1
    : 1
  const rest = COOKWARE[id].rim[1] + 0.14
  const depth = wok
    ? 0.184 + Math.sin(angle * 1.5) * 0.018
    : Math.max(0.146, surfaceY - 0.018 + Math.sin(angle) * 0.005)
  tool.position.set(
    side * THREE.MathUtils.lerp(0.14, Math.cos(angle) * (wok ? 0.064 : 0.062), travel),
    THREE.MathUtils.lerp(rest, depth, travel),
    THREE.MathUtils.lerp(0.048, Math.sin(angle) * (wok ? 0.049 : 0.058), travel),
  )

  // 柄从外侧斜向上伸，铲面和勺口朝上并略朝灶前。
  toolAxis.set(-side * (0.53 + 0.13 * Math.sin(angle)), -0.84, -0.18 - 0.075 * Math.cos(angle)).normalize()
  toolFace.set(0, 1, 0.72).addScaledVector(toolAxis, -toolFace.dot(toolAxis)).normalize()
  toolAcross.crossVectors(toolAxis, toolFace)
  tool.quaternion.setFromRotationMatrix(toolBasis.makeBasis(toolAcross, toolAxis, toolFace))
}
