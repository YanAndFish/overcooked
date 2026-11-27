import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import { constrainLook, frameKitchenCamera, lookSensitivity, renderPixelRatio } from './camera'

/** 将真实锅体上的点投影到当前画面。 */
function project(camera: THREE.PerspectiveCamera, point: [number, number, number]): THREE.Vector3 {
  camera.updateMatrixWorld()
  return new THREE.Vector3(...point).project(camera)
}

describe('灶前镜头', () => {
  it('817×298 短屏中，两口锅的底部落在底部控件上方', () => {
    const camera = new THREE.PerspectiveCamera()
    frameKitchenCamera(camera, 817, 298)
    for (const point of [
      [-0.42, 0.97, 0.02],
      [0.43, 0.963, -0.13],
    ] as [number, number, number][]) {
      const screen = project(camera, point)
      const y = (1 - screen.y) * 298 / 2
      expect(y).toBeGreaterThan(60)
      expect(y).toBeLessThan(131)
    }
  })

  it('手机竖屏能容纳两口锅口的外缘', () => {
    const camera = new THREE.PerspectiveCamera()
    frameKitchenCamera(camera, 390, 844)
    for (const point of [
      [-0.723, 1.122, 0.02],
      [0.675, 1.163, -0.13],
    ] as [number, number, number][]) {
      const screen = project(camera, point)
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
    expect(THREE.MathUtils.radToDeg(leftUp.pitch)).toBeCloseTo(25)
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
