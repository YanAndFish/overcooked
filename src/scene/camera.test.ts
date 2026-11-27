import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import interior from '../../art/interior-check.json'
import { constrainLook, frameKitchenCamera, lookSensitivity, renderPixelRatio } from './camera'
import { COOKWARE } from './cookware'

/** 把模型上的位置换算为画面坐标。 */
function project(camera: THREE.PerspectiveCamera, point: [number, number, number]): THREE.Vector3 {
  camera.updateMatrixWorld()
  return new THREE.Vector3(...point).project(camera)
}

describe('灶前镜头', () => {
  it('横屏开场时，两边的柴火都露在操作栏上方', () => {
    const camera = new THREE.PerspectiveCamera()
    for (const [width, height, controlsTop] of [
      [1280, 720, 530],
      [817, 298, 234],
    ]) {
      frameKitchenCamera(camera, width, height)
      for (const x of [-0.462, 0.461]) {
        const { y } = project(camera, [x, 0.505, 0.44])
        expect((1 - y) * height / 2).toBeLessThan(controlsTop)
      }
    }
  })

  it('桌面开场同时看得到窗台、烛芯和炉门', () => {
    const camera = new THREE.PerspectiveCamera()
    frameKitchenCamera(camera, 1920, 1080)
    const sill = project(camera, [-0.18, 1.305, -0.87])
    expect((1 - sill.y) / 2).toBeGreaterThan(0.25)
    expect((1 - sill.y) / 2).toBeLessThan(0.37)
    const [x, y, z] = interior.worktopProps.candleWicks.right
    const candle = project(camera, [x, y, z])
    expect(candle.x).toBeLessThan(0.94)
    expect(candle.y).toBeLessThan(0.91)
    const opening = project(camera, [0.461, 0.505, 0.44])
    expect((1 - opening.y) / 2).toBeLessThan(0.76)
  })

  it('桌面 4K 可按原生分辨率渲染，帧率下降时能降低分辨率', () => {
    expect(renderPixelRatio(3840, 2160, 1, false)).toBe(1)
    expect(renderPixelRatio(1920, 1080, 2, false)).toBe(2)
    expect(renderPixelRatio(3840, 2160, 1, false, 0.7)).toBeCloseTo(0.7)
  })

  it('817×298 短屏中，两口锅的底部落在底部控件上方', () => {
    const camera = new THREE.PerspectiveCamera()
    frameKitchenCamera(camera, 817, 298)
    for (const shape of Object.values(COOKWARE)) {
      const [x, y, z] = shape.origin
      const screen = project(camera, [x, y + shape.outer[0][1], z])
      const screenY = (1 - screen.y) * 298 / 2
      expect(screenY).toBeGreaterThan(60)
      expect(screenY).toBeLessThan(131)
    }
  })

  it('手机竖屏能容纳两口锅口的外缘', () => {
    const camera = new THREE.PerspectiveCamera()
    frameKitchenCamera(camera, 390, 844)
    for (const shape of Object.values(COOKWARE)) {
      const [x, y, z] = shape.origin
      const [radius, rimY, thickness] = shape.rim
      const screen = project(camera, [x + Math.sign(x) * (radius + thickness), y + rimY, z])
      expect(Math.abs(screen.x)).toBeLessThan(0.95)
    }
  })

  it('持续拖动会停在左右60度和上下范围内', () => {
    const camera = new THREE.PerspectiveCamera()
    frameKitchenCamera(camera, 817, 298)
    const sensitivity = lookSensitivity(camera, 817, 298)
    const leftUp = constrainLook(6000 * sensitivity.x, 6000 * sensitivity.y)
    const rightDown = constrainLook(-6000 * sensitivity.x, -6000 * sensitivity.y)
    expect(THREE.MathUtils.radToDeg(leftUp.yaw)).toBeCloseTo(60)
    expect(THREE.MathUtils.radToDeg(leftUp.pitch)).toBeCloseTo(35)
    expect(THREE.MathUtils.radToDeg(rightDown.yaw)).toBeCloseTo(-60)
    expect(THREE.MathUtils.radToDeg(rightDown.pitch)).toBeCloseTo(-29)
  })

  it('转屏只调整取景，玩家站位保持一致', () => {
    const camera = new THREE.PerspectiveCamera()
    frameKitchenCamera(camera, 1280, 720)
    const position = camera.position.clone()
    frameKitchenCamera(camera, 817, 298)
    expect(camera.position.equals(position)).toBe(true)
    frameKitchenCamera(camera, 390, 844)
    expect(camera.position.equals(position)).toBe(true)
  })

  it('高DPI短屏提高渲染比例，同时限制总像素', () => {
    for (const [width, height] of [
      [817, 298],
      [390, 844],
    ]) {
      const ratio = renderPixelRatio(width, height, 3, true)
      expect(ratio).toBeGreaterThan(1.35)
      expect(width * height * ratio ** 2).toBeLessThanOrEqual(1_200_001)
      expect(renderPixelRatio(width, height, 3, true, 0.6)).toBeLessThan(ratio)
    }
  })
})
