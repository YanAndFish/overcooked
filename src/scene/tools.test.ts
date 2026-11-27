import { readFile } from 'node:fs/promises'
import * as THREE from 'three'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { describe, expect, it } from 'vitest'
import { COOKWARE, potInteriorRadius } from './cookware'
import { createFallbackTool, placeCookingTool, STIR_DURATION, updateCookingToolPose } from './tools'

/** 读取发布的工具模型。测试使用完整几何，贴图用空纹理代替。 */
async function loadTool(name: string): Promise<THREE.Group> {
  const loader = new GLTFLoader().register(() => ({
    name: 'geometry-check',
    loadTexture: async () => new THREE.Texture(),
  }))
  const path = new URL(`../../public/models/${name}.glb`, import.meta.url)
  const data = await readFile(path)
  return (await loader.parseAsync(Uint8Array.from(data).buffer, '')).scene
}

describe('烹饪工具', () => {
  it.each([
    ['wok', 'wok-spatula'],
    ['stockpot', 'soup-ladle'],
  ] as const)('%s 的工具从锅口进出并沿锅内移动', async (id, name) => {
    const shape = COOKWARE[id]
    const [rimRadius, rimY, rimTube] = shape.rim
    const rimTop = rimY + rimTube
    const bottom = shape.inner[0][1]
    const source = await loadTool(name)

    for (const model of [
      source,
      createFallbackTool(id),
    ]) {
      const tool = new THREE.Group()
      tool.add(placeCookingTool(model, id, true))
      tool.updateMatrixWorld(true)
      const points: THREE.Vector3[] = []
      const edges: [THREE.Vector3, THREE.Vector3][] = []
      tool.traverse((object) => {
        if (!(object instanceof THREE.Mesh))
          return
        const positions = object.geometry.getAttribute('position')
        const vertices = Array.from({ length: positions.count }, (_, i) =>
          new THREE.Vector3().fromBufferAttribute(positions, i).applyMatrix4(object.matrixWorld))
        points.push(...vertices)
        const indices = object.geometry.getIndex()
        for (let i = 0; i < (indices?.count ?? vertices.length); i += 3) {
          const a = vertices[indices?.getX(i) ?? i]
          const b = vertices[indices?.getX(i + 1) ?? i + 1]
          const c = vertices[indices?.getX(i + 2) ?? i + 2]
          edges.push([a, b], [b, c], [c, a])
        }
      })
      const point = new THREE.Vector3()
      const transformed = new Map(points.map(vertex => [
        vertex,
        new THREE.Vector3(),
      ]))

      for (const surfaceY of [shape.foodY + 0.035, shape.liquidY, shape.liquidY + 0.024]) {
        let clearance = Infinity
        let lowest = Infinity
        let ends = Infinity
        let dipped = false
        for (let frame = 0; frame <= 160; frame++) {
          updateCookingToolPose(tool, id, frame * STIR_DURATION / 160, surfaceY)
          tool.updateMatrix()
          for (const [vertex, sample] of transformed) {
            sample.copy(vertex).applyMatrix4(tool.matrix)
            if (frame === 0 || frame === 160)
              ends = Math.min(ends, sample.y)
            if (sample.y > rimTop)
              continue
            dipped ||= sample.y < Math.min(surfaceY, rimY) - 0.01
            lowest = Math.min(lowest, sample.y)
            const wall = Math.min(potInteriorRadius(id, sample.y), rimRadius - rimTube)
            clearance = Math.min(clearance, wall - Math.hypot(sample.x, sample.z))
          }
          // 三角形跨过锅沿时也检查截线两端。
          for (const [a, b] of edges) {
            const start = transformed.get(a)!
            const end = transformed.get(b)!
            if ((start.y > rimTop) === (end.y > rimTop))
              continue
            point.lerpVectors(start, end, (rimTop - start.y) / (end.y - start.y))
            clearance = Math.min(clearance, rimRadius - rimTube - Math.hypot(point.x, point.z))
          }
        }
        expect(ends).toBeGreaterThan(rimTop + 0.02)
        expect(dipped).toBe(true)
        expect(lowest).toBeGreaterThan(bottom + 0.002)
        expect(clearance).toBeGreaterThan(0.003)
      }
    }
  })
})
