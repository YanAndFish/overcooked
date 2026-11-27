import * as THREE from 'three'

/** 创建有弯曲尖端和冷热颜色变化的实体火舌。 */
export function createFlameGeometry(): THREE.BufferGeometry {
  const vertices: number[] = []
  const colors: number[] = []
  const indices: number[] = []
  const rings = 9
  const sides = 8
  const base = new THREE.Color('#ffc744')
  const tip = new THREE.Color('#f0440d')
  for (let ring = 0; ring <= rings; ring++) {
    const t = ring / rings
    const radius = (1 - t) ** 0.78 * 0.78 + 0.025
    const color = base.clone().lerp(tip, t ** 0.7)
    for (let side = 0; side < sides; side++) {
      const angle = side / sides * Math.PI * 2
      vertices.push(Math.cos(angle) * radius + Math.sin(t * 2.5) * t * 0.45, t, Math.sin(angle) * radius + Math.sin(t * 4) * 0.12)
      colors.push(color.r, color.g, color.b)
      if (ring < rings) {
        const a = ring * sides + side
        const b = ring * sides + (side + 1) % sides
        indices.push(a, b, a + sides, b, b + sides, a + sides)
      }
    }
  }
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(vertices, 3))
  geometry.setAttribute('color', new THREE.Float32BufferAttribute(colors, 3))
  geometry.setIndex(indices)
  geometry.computeVertexNormals()
  return geometry
}
