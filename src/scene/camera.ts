import * as THREE from 'three'

/** 灶前固定站位允许的转头范围。 */
export const LOOK_LIMITS = {
  /** 左右各能转头的角度，单位为弧度。 */
  yaw: THREE.MathUtils.degToRad(60),
  /** 从初始方向向上看的角度，单位为弧度。 */
  up: THREE.MathUtils.degToRad(35),
  /** 从初始方向向下看的角度，单位为弧度。 */
  down: THREE.MathUtils.degToRad(29),
}

/** 相机相对灶前初始方向的转头角度。 */
export interface LookAngles {
  /** 左右转头的弧度，正值朝左。 */
  yaw: number
  /** 上下转头的弧度，正值朝上。 */
  pitch: number
}

/** 限制环视范围，玩家始终站在灶前。 */
export function constrainLook(yaw: number, pitch: number): LookAngles {
  return {
    yaw: THREE.MathUtils.clamp(yaw, -LOOK_LIMITS.yaw, LOOK_LIMITS.yaw),
    pitch: THREE.MathUtils.clamp(pitch, -LOOK_LIMITS.down, LOOK_LIMITS.up),
  }
}

/** 从炉前看向窗台，短横屏稍微低头，让两口锅落在操作栏上方。 */
export function frameKitchenCamera(camera: THREE.PerspectiveCamera, width: number, height: number): number {
  camera.aspect = width / height
  const horizontal = camera.aspect < 0.8
    ? 61
    : camera.aspect > 2
      ? 108
      : 94
  const vertical = 2 * Math.atan(Math.tan(THREE.MathUtils.degToRad(horizontal / 2)) / camera.aspect)
  camera.fov = THREE.MathUtils.clamp(THREE.MathUtils.radToDeg(vertical), 52, 104)
  camera.position.set(-0.08, 1.69, 2.22)
  const pitch = camera.aspect > 2
    ? -0.434
    : camera.aspect >= 1
      ? -0.336
      : -0.29
  camera.rotation.set(pitch, 0, 0, 'YXZ')
  camera.updateProjectionMatrix()
  return pitch
}

/** 根据当前取景范围，把像素移动换算为相机角度。 */
export function lookSensitivity(camera: THREE.PerspectiveCamera, width: number, height: number): THREE.Vector2 {
  const vertical = THREE.MathUtils.degToRad(camera.fov)
  const horizontal = 2 * Math.atan(Math.tan(vertical / 2) * camera.aspect)
  return new THREE.Vector2(horizontal / Math.max(width, 1), vertical / Math.max(height, 1))
}

/** 在总渲染像素范围内提高小屏清晰度，quality 用于慢设备降低分辨率。 */
export function renderPixelRatio(width: number, height: number, deviceRatio: number, touch: boolean, quality = 1): number {
  const pixels = touch ? 1_200_000 : 8_294_400
  const maximum = Math.min(deviceRatio, touch ? 2.2 : 2, Math.sqrt(pixels / Math.max(1, width * height)))
  const minimum = touch
    ? 0.9
    : Math.min(0.8, Math.sqrt(2_800_000 / Math.max(1, width * height)))
  return Math.max(Math.min(maximum, minimum), maximum * quality)
}
