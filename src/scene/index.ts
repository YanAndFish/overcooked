import type { DishResult, IngredientId, KitchenView, PotId, PotView } from '../shared'
import type { DishGraphics } from './dish'
import * as THREE from 'three'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js'
import { BACKDROP_CROP, KitchenBackdrop } from './backdrop'
import { createDishGraphics, setDishScorch } from './dish'
import { ageCookware, ripenTomato } from './materials'
import { createFallbackTool, placeCookingTool } from './tools'

/** 三维厨房向游戏层发送的操作。 */
export interface KitchenHandlers {
  /** 点击锅具时选择对应的锅。 */
  onPot: (id: PotId) => void
  /** 点击台面食材时拿起对应食材。 */
  onIngredient: (id: IngredientId) => void
}

/** 管理厨房画面、三维拾取和烹饪动作。 */
export interface KitchenScene {
  /** 根据游戏状态刷新画面，并推进这一帧的动画。 */
  update: (view: KitchenView, selected: PotId, held: IngredientId | null, dt: number) => void
  /** 播放食材从眼前落入锅内的动画。 */
  addIngredient: (pot: PotId, id: IngredientId) => void
  /** 播放木铲翻动食材的动画。 */
  stir: (pot: PotId) => void
  /** 将锅内的菜摆进台面餐盘。 */
  plate: (pot: PotId, result: DishResult) => void
  /** 用已经生成的精细模型替换料盘上的对应食材。 */
  useIngredientModel: (id: IngredientId, url: string) => Promise<void>
  /** 接入柄端在原点、沿 +Y 延伸且正面朝 +Z 的铲勺模型。 */
  useToolModel: (id: PotId, url: string) => Promise<void>
  /** 用真实成品模型呈现熟透的对应菜品，火候和份量来自锅内状态。 */
  useDishModel: (id: 'tomato-eggs' | 'mushroom-tofu-soup', url: string) => Promise<void>
  /** 解除事件监听，并释放场景使用的显卡资源。 */
  dispose: () => void
}

/** 每口锅的位置与可见内容。 */
interface PotGraphics {
  /** 锅内食材与动作的共同父节点。 */
  root: THREE.Group
  /** 固定放在锅内的食材。 */
  food: THREE.Group
  /** 食材的初始颜色，便于按火候着色。 */
  colors: Map<THREE.MeshStandardMaterial, THREE.Color>
  /** 当前食材的字符串，用于判断是否重新创建几何体。 */
  contentKey: string
  /** 最近一次非空的食材，用于盛菜动画。 */
  ingredients: Partial<Record<IngredientId, number>>
  /** 盛出前食材从生到熟的进度。 */
  cookingProgress: number
  /** 盛出前食材焦黑的程度。 */
  scorch: number
  /** 锅中的汤或油。 */
  liquid: THREE.Mesh<THREE.CircleGeometry, THREE.MeshPhysicalMaterial>
  /** 沸腾时出现的气泡。 */
  bubbles: THREE.Mesh[]
  /** 锅下的火苗。 */
  flames: THREE.Mesh[]
  /** 火苗照亮锅底的灯。 */
  firelight: THREE.PointLight
  /** 选中锅具时出现的细亮圈。 */
  selection: THREE.Mesh<THREE.TorusGeometry, THREE.MeshBasicMaterial>
  /** 翻炒时可见的木铲。 */
  paddle: THREE.Group
  /** 翻炒动作剩余的秒数。 */
  stirring: number
  /** 食材翻动的角度。 */
  stirAngle: number
  /** 蒸汽粒子的父节点。 */
  steam: THREE.Group
  /** 蒸汽粒子与各自的循环进度。 */
  wisps: { sprite: THREE.Sprite, phase: number, offset: number }[]
  /** 锅具在世界中的中心位置。 */
  position: THREE.Vector3
  /** 锅内可放食材的半径。 */
  radius: number
  /** 锅内食材的高度。 */
  foodHeight: number
}

/** 正在落入锅里的单份食材。 */
interface FallingFood {
  /** 包含这一份食材的父节点。 */
  object: THREE.Group
  /** 动画开始的位置。 */
  start: THREE.Vector3
  /** 动画结束的位置。 */
  end: THREE.Vector3
  /** 动画已播放的秒数。 */
  age: number
  /** 动画的总秒数。 */
  duration: number
  /** 食材落入的锅。 */
  pot: PotId
}

/** 可以合并绘制的一组静态家具。 */
interface FurnitureBatch {
  /** 已转换到厨房坐标的几何体副本。 */
  geometry: THREE.BufferGeometry[]
  /** 合并成功后隐藏的模型。 */
  sources: THREE.Mesh[]
  /** 这一组家具共用的材质。 */
  material: THREE.Material
}

const POT_IDS: PotId[] = ['wok', 'stockpot']
const INGREDIENT_IDS: IngredientId[] = [
  'tomato',
  'egg',
  'greens',
  'mushroom',
  'tofu',
  'garlic',
  'oil',
  'salt',
  'soy',
  'pepper',
  'water',
]
const SOLID_IDS: IngredientId[] = [
  'tomato',
  'egg',
  'greens',
  'mushroom',
  'tofu',
  'garlic',
]
const TAU = Math.PI * 2
const COOKED_COLOR = new THREE.Color('#a5753c')
const BURNT_COLOR = new THREE.Color('#30251d')

/** 创建与种子对应的固定随机序列，让食材摆放在重新渲染后保持稳定。 */
function randomSequence(seed: number): () => number {
  let state = seed
  return () => {
    state = (state * 1664525 + 1013904223) >>> 0
    return state / 4294967296
  }
}

/** 创建带有柔和高光的食材材质。 */
function foodMaterial(color: THREE.ColorRepresentation, roughness = 0.52): THREE.MeshStandardMaterial {
  return new THREE.MeshStandardMaterial({ color, roughness, metalness: 0 })
}

/** 让模型中的实体参与阴影。 */
function enableShadows(object: THREE.Object3D): void {
  object.traverse((child) => {
    if (child instanceof THREE.Mesh) {
      child.castShadow = true
      child.receiveShadow = true
    }
  })
}

/** 合并同材质的静态家具，减少手机每帧需要绘制的模型数量。 */
function combineFurniture(kitchen: THREE.Object3D): void {
  kitchen.updateWorldMatrix(true, true)
  const inverse = kitchen.matrixWorld.clone().invert()
  const batches = new Map<string, FurnitureBatch>()
  kitchen.traverse((object) => {
    if (!(object instanceof THREE.Mesh) || Array.isArray(object.material))
      return
    let parent: THREE.Object3D | null = object
    while (parent && parent !== kitchen) {
      if (/^(?:pick_|pot_|serve_plate)/.test(parent.name))
        return
      parent = parent.parent
    }
    const sourceGeometry = object.geometry as THREE.BufferGeometry
    const attributes = Object.entries(sourceGeometry.attributes).map(([name, attribute]) => `${name}:${attribute.itemSize}`).sort().join(',')
    const key = `${object.material.uuid}:${Boolean(sourceGeometry.index)}:${attributes}`
    const batch: FurnitureBatch = batches.get(key) ?? { geometry: [], sources: [], material: object.material }
    const geometry = sourceGeometry.clone()
    geometry.applyMatrix4(inverse.clone().multiply(object.matrixWorld))
    batch.geometry.push(geometry)
    batch.sources.push(object)
    batches.set(key, batch)
  })
  for (const batch of batches.values()) {
    if (batch.geometry.length < 2) {
      batch.geometry.forEach(geometry => geometry.dispose())
      continue
    }
    const geometry = mergeGeometries(batch.geometry)
    batch.geometry.forEach(part => part.dispose())
    if (!geometry)
      continue
    const furniture = new THREE.Mesh(geometry, batch.material)
    furniture.name = '合并的静态家具'
    furniture.castShadow = true
    furniture.receiveShadow = true
    kitchen.add(furniture)
    batch.sources.forEach((source) => {
      source.visible = false
    })
  }
}

/** 释放一个临时模型使用的几何体和材质。 */
function releaseObject(object: THREE.Object3D): void {
  object.traverse((child) => {
    if (!(child instanceof THREE.Mesh || child instanceof THREE.Sprite))
      return
    if (child.userData.sharedResources)
      return
    if (child instanceof THREE.Mesh && !child.userData.sharedGeometry)
      child.geometry.dispose()
    const materials = Array.isArray(child.material)
      ? child.material
      : [child.material]
    materials.forEach((material) => {
      Object.values(material).forEach((value) => {
        if (value instanceof THREE.Texture && !child.userData.sharedTextures)
          value.dispose()
      })
      material.dispose()
    })
  })
}

/** 创建一块可辨认的食材，原点位于食材中心。 */
function createFood(id: IngredientId, variant = 0): THREE.Group {
  const group = new THREE.Group()
  const mesh = (geometry: THREE.BufferGeometry, color: THREE.ColorRepresentation, roughness = 0.52) => {
    const part = new THREE.Mesh(geometry, foodMaterial(color, roughness))
    group.add(part)
    return part
  }
  if (id === 'tomato') {
    const wedge = new THREE.Shape()
    wedge.moveTo(-0.054, 0)
    wedge.quadraticCurveTo(-0.047, 0.045, 0, 0.055)
    wedge.quadraticCurveTo(0.047, 0.045, 0.054, 0)
    wedge.quadraticCurveTo(0, 0.016, -0.054, 0)
    const cut = new THREE.ExtrudeGeometry(wedge, {
      depth: 0.018,
      bevelEnabled: true,
      bevelThickness: 0.004,
      bevelSize: 0.003,
      bevelSegments: 2,
      steps: 1,
      curveSegments: 10,
    })
    cut.rotateX(-Math.PI / 2)
    mesh(cut, '#db3f23', 0.3)
    const juicyFace = new THREE.ShapeGeometry(wedge, 10)
    juicyFace.rotateX(-Math.PI / 2)
    const flesh = mesh(juicyFace, '#f06535', 0.27)
    flesh.scale.set(0.86, 1, 0.86)
    flesh.position.set(0, 0.0225, 0.002)
    for (let i = 0; i < 5; i++) {
      const seed = mesh(new THREE.SphereGeometry(0.0035, 5, 4), '#eacc70')
      seed.position.set((i - 2) * 0.013, 0.023, -0.021 - Math.sin(i * 0.8) * 0.012)
      seed.scale.set(0.55, 0.28, 1.2)
    }
  }
  else if (id === 'egg') {
    const curd = mesh(new THREE.IcosahedronGeometry(0.042, 1), variant % 2
      ? '#efb62e'
      : '#f8cf58', 0.61)
    curd.scale.set(1.15, 0.48, 0.79)
    for (let i = 0; i < 3; i++) {
      const fold = mesh(new THREE.IcosahedronGeometry(0.024, 1), i % 2
        ? '#ffe083'
        : '#f8c747', 0.57)
      fold.position.set((i - 1) * 0.02, 0.012 + (i % 2) * 0.011, Math.sin(i * 2) * 0.012)
      fold.scale.set(1.15, 0.3, 0.63)
      fold.rotation.set(0.2 * (i - 1), 0.7 * i, 0.28 * (i - 1))
    }
  }
  else if (id === 'greens') {
    const leaf = mesh(new THREE.SphereGeometry(0.049, 9, 6), variant % 2
      ? '#348347'
      : '#4b9d4b')
    leaf.scale.set(0.7, 0.18, 1.1)
    leaf.rotation.z = 0.18
    const stem = mesh(new THREE.CylinderGeometry(0.006, 0.008, 0.084, 6), '#a6be70')
    stem.rotation.x = Math.PI / 2
    stem.position.set(0, 0.004, 0.014)
  }
  else if (id === 'mushroom') {
    const slice = new THREE.Shape()
    slice.moveTo(-0.047, 0)
    slice.quadraticCurveTo(-0.04, 0.044, 0, 0.047)
    slice.quadraticCurveTo(0.04, 0.044, 0.047, 0)
    slice.lineTo(0.013, 0)
    slice.lineTo(0.01, -0.028)
    slice.lineTo(-0.01, -0.028)
    slice.lineTo(-0.013, 0)
    slice.closePath()
    const cut = new THREE.ExtrudeGeometry(slice, {
      depth: 0.014,
      bevelEnabled: true,
      bevelSize: 0.003,
      bevelThickness: 0.002,
      bevelSegments: 2,
      curveSegments: 9,
    })
    cut.rotateX(-Math.PI / 2)
    mesh(cut, '#e2d1ad', 0.71)
    const edgePoints = Array.from({ length: 13 }, (_, index) => {
      const angle = (index / 12) * Math.PI
      return new THREE.Vector3(Math.cos(angle) * 0.046, 0.014, -Math.sin(angle) * 0.045)
    })
    mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(edgePoints), 18, 0.004, 5, false), '#78523a', 0.7)
    group.rotation.z = variant % 2
      ? 0.11
      : -0.08
  }
  else if (id === 'tofu') {
    const tofu = mesh(new THREE.BoxGeometry(0.065, 0.043, 0.055), '#f5e6bc', 0.75)
    tofu.rotation.y = variant * 0.4
    const surface = mesh(new THREE.PlaneGeometry(0.055, 0.044), '#fff1cd', 0.85)
    surface.rotation.x = -Math.PI / 2
    surface.position.y = 0.022
  }
  else if (id === 'garlic') {
    const garlic = mesh(new THREE.SphereGeometry(0.022, 8, 5), '#f4e4ad')
    garlic.scale.set(1, 0.28, 0.75)
  }
  else if (id === 'water' || id === 'oil' || id === 'soy') {
    const drop = mesh(new THREE.SphereGeometry(0.027, 8, 6), id === 'soy'
      ? '#5b2c13'
      : id === 'oil'
        ? '#eeb84f'
        : '#b5d9da', 0.12)
    drop.scale.set(0.65, 1.25, 0.65)
  }
  else {
    const pinch = mesh(new THREE.SphereGeometry(0.018, 7, 5), id === 'pepper'
      ? '#4b3527'
      : '#fff8dd')
    pinch.scale.y = 0.6
  }
  enableShadows(group)
  return group
}

/** 创建锅铲或汤勺的动作节点，让工具头始终可辨认。 */
function createPaddle(id: PotId): THREE.Group {
  const group = new THREE.Group()
  group.add(placeCookingTool(createFallbackTool(id), id))
  group.visible = false
  enableShadows(group)
  return group
}

/** 生成边缘透明的蒸汽贴图。 */
function createSteamTexture(): THREE.CanvasTexture {
  const canvas = document.createElement('canvas')
  canvas.width = 64
  canvas.height = 64
  const context = canvas.getContext('2d')!
  const gradient = context.createRadialGradient(32, 32, 2, 32, 32, 31)
  gradient.addColorStop(0, 'rgba(255,255,255,.72)')
  gradient.addColorStop(0.4, 'rgba(255,255,255,.34)')
  gradient.addColorStop(1, 'rgba(255,255,255,0)')
  context.fillStyle = gradient
  context.fillRect(0, 0, 64, 64)
  return new THREE.CanvasTexture(canvas)
}

/** 创建锅内液体、火苗和蒸汽，让烹饪状态在三维画面中可见。 */
function createPotGraphics(id: PotId, scene: THREE.Scene, steamTexture: THREE.Texture): PotGraphics {
  const root = new THREE.Group()
  const position = new THREE.Vector3(id === 'wok'
    ? -0.42
    : 0.43, 0.9, id === 'wok'
    ? 0.02
    : -0.13)
  root.position.copy(position)
  scene.add(root)
  const radius = id === 'wok'
    ? 0.225
    : 0.183
  const foodHeight = id === 'wok'
    ? 0.15
    : 0.245
  const food = new THREE.Group()
  food.position.y = foodHeight
  root.add(food)
  const liquid = new THREE.Mesh(
    new THREE.CircleGeometry(radius * (id === 'stockpot'
      ? 1.16
      : 1.05), 56),
    new THREE.MeshPhysicalMaterial({
      color: '#eab768',
      roughness: 0.19,
      metalness: 0.07,
      transparent: true,
      opacity: 0.7,
      clearcoat: 0.9,
      clearcoatRoughness: 0.14,
      side: THREE.DoubleSide,
    }),
  )
  liquid.rotation.x = -Math.PI / 2
  liquid.position.y = foodHeight - 0.014
  liquid.receiveShadow = true
  liquid.visible = false
  root.add(liquid)
  const bubbles: THREE.Mesh[] = []
  for (let i = 0; i < 16; i++) {
    const bubble = new THREE.Mesh(
      new THREE.SphereGeometry(0.012, 7, 5),
      new THREE.MeshPhysicalMaterial({
        color: '#fff1cf',
        roughness: 0.12,
        transparent: true,
        opacity: 0.45,
        metalness: 0.1,
      }),
    )
    bubble.scale.y = 0.45
    bubble.visible = false
    root.add(bubble)
    bubbles.push(bubble)
  }
  const flames: THREE.Mesh[] = []
  for (let i = 0; i < 14; i++) {
    const flame = new THREE.Mesh(
      new THREE.ConeGeometry(0.019, 0.082, 7, 1, true),
      new THREE.MeshBasicMaterial({
        color: i % 3
          ? '#f7a035'
          : '#ffd578',
        transparent: true,
        opacity: 0.82,
        depthWrite: false,
        side: THREE.DoubleSide,
      }),
    )
    flame.position.set((id === 'wok'
      ? 0.03
      : -0.09) + Math.sin(i * 2.4) * 0.09, -0.12, 0.48 - position.z + Math.cos(i * 2.4) * 0.025)
    flame.scale.set(0.65, 2.2, 0.5)
    root.add(flame)
    flames.push(flame)
  }
  const firelight = new THREE.PointLight('#ffb451', 0, 0.85, 2)
  firelight.position.set(0, -0.12, 0.49 - position.z)
  root.add(firelight)
  const selection = new THREE.Mesh(
    new THREE.TorusGeometry(id === 'wok'
      ? 0.305
      : 0.255, 0.004, 6, 72),
    new THREE.MeshBasicMaterial({
      color: '#e8b663',
      transparent: true,
      opacity: 0.8,
      depthWrite: false,
    }),
  )
  selection.rotation.x = -Math.PI / 2
  selection.position.y = id === 'wok'
    ? 0.208
    : 0.238
  root.add(selection)
  const paddle = createPaddle(id)
  paddle.position.y = foodHeight + 0.02
  root.add(paddle)
  const steam = new THREE.Group()
  steam.position.y = foodHeight
  root.add(steam)
  const wisps: PotGraphics['wisps'] = []
  for (let i = 0; i < 22; i++) {
    const sprite = new THREE.Sprite(new THREE.SpriteMaterial({
      map: steamTexture,
      color: '#fffdf5',
      transparent: true,
      opacity: 0,
      depthWrite: false,
      blending: THREE.NormalBlending,
    }))
    steam.add(sprite)
    wisps.push({ sprite, phase: i / 22, offset: i * 2.399 })
  }
  return {
    root,
    food,
    colors: new Map(),
    contentKey: '',
    ingredients: {},
    cookingProgress: 0,
    scorch: 0,
    liquid,
    bubbles,
    flames,
    firelight,
    selection,
    paddle,
    stirring: 0,
    stirAngle: 0,
    steam,
    wisps,
    position,
    radius,
    foodHeight,
  }
}

/** 根据锅内食材重新摆放可见食物。 */
function rebuildFood(pot: PotGraphics, contents: PotView['contents']): void {
  pot.food.children.forEach(releaseObject)
  pot.food.clear()
  pot.colors.clear()
  const random = randomSequence(427)
  for (const id of SOLID_IDS) {
    const amount = contents[id] ?? 0
    const count = Math.min(22, Math.round(amount * (id === 'garlic'
      ? 5
      : id === 'egg'
        ? 13
        : 9)))
    for (let i = 0; i < count; i++) {
      const item = createFood(id, i)
      const angle = random() * TAU
      const distance = Math.sqrt(random()) * pot.radius * 0.82
      const mound = pot.radius > 0.2
        ? (1 - distance / pot.radius) * 0.035
        : 0
      item.position.set(Math.cos(angle) * distance, random() * 0.018 + mound, Math.sin(angle) * distance)
      item.rotation.y = random() * TAU
      item.rotation.x = (random() - 0.5) * 0.25
      item.userData.baseY = item.position.y
      item.userData.phase = random() * TAU
      item.traverse((child) => {
        if (child instanceof THREE.Mesh && child.material instanceof THREE.MeshStandardMaterial) {
          pot.colors.set(child.material, child.material.color.clone())
        }
      })
      pot.food.add(item)
    }
  }
}

/** 在模型载入失败时提供可以直接操作的完整厨房。 */
function createFallbackKitchen(scene: THREE.Scene): THREE.Group {
  const kitchen = new THREE.Group()
  const wood = new THREE.MeshStandardMaterial({ color: '#bf9466', roughness: 0.72 })
  const oak = new THREE.MeshStandardMaterial({ color: '#d4b28b', roughness: 0.68 })
  const cream = new THREE.MeshStandardMaterial({ color: '#e9e4d5', roughness: 0.91 })
  const black = new THREE.MeshStandardMaterial({ color: '#252a29', roughness: 0.37, metalness: 0.42 })
  const metal = new THREE.MeshStandardMaterial({ color: '#b9bdaf', roughness: 0.3, metalness: 0.72 })
  const addBox = (width: number, height: number, depth: number, material: THREE.Material, x: number, y: number, z: number) => {
    const box = new THREE.Mesh(new THREE.BoxGeometry(width, height, depth), material)
    box.position.set(x, y, z)
    kitchen.add(box)
    return box
  }
  addBox(6, 3.2, 0.12, cream, 0, 1.6, -1.22)
  addBox(6, 0.1, 2, oak, 0, 0.85, -0.27)
  addBox(6, 0.79, 1.75, wood, 0, 0.395, -0.3)
  for (let x = -2.55; x < 3; x += 0.85) {
    addBox(0.79, 0.67, 0.025, oak, x, 0.42, 0.59)
    addBox(0.22, 0.018, 0.025, black, x, 0.66, 0.615)
  }
  addBox(1.56, 0.035, 0.79, black, 0, 0.918, -0.07)
  const sky = new THREE.MeshBasicMaterial({ color: '#cedfd5' })
  addBox(1.55, 1.23, 0.02, sky, -1.48, 1.93, -1.135)
  for (const x of [-2.3, -0.66]) addBox(0.075, 1.45, 0.09, oak, x, 1.93, -1.08)
  for (const y of [1.23, 2.63]) addBox(1.72, 0.075, 0.12, oak, -1.48, y, -1.08)
  addBox(0.05, 1.4, 0.1, oak, -1.48, 1.93, -1.08)
  addBox(1.65, 0.05, 0.1, oak, -1.48, 1.93, -1.08)
  addBox(1.65, 0.055, 0.29, oak, -1.48, 1.21, -0.99)
  for (let i = 0; i < 7; i++) {
    const hill = new THREE.Mesh(new THREE.SphereGeometry(0.27 + i * 0.015, 12, 8), new THREE.MeshBasicMaterial({
      color: i % 2
        ? '#a9c3a6'
        : '#b8cfb5',
    }))
    hill.position.set(-2.2 + i * 0.22, 1.44, -1.12)
    hill.scale.y = 0.8
    kitchen.add(hill)
  }
  for (const id of POT_IDS) {
    const pot = new THREE.Group()
    pot.name = `pot_${id}`
    pot.position.set(id === 'wok'
      ? -0.42
      : 0.43, 0.9, id === 'wok'
      ? 0.02
      : -0.13)
    const body = id === 'wok'
      ? new THREE.Mesh(new THREE.SphereGeometry(0.3, 36, 18, 0, TAU, Math.PI / 2, Math.PI / 2), black)
      : new THREE.Mesh(new THREE.CylinderGeometry(0.245, 0.22, 0.18, 36, 1, true), metal)
    if (id === 'wok') {
      body.scale.y = 0.47
      body.position.y = 0.2
      const handle = new THREE.Mesh(new THREE.CylinderGeometry(0.027, 0.032, 0.34, 12), wood)
      handle.rotation.z = Math.PI / 2
      handle.position.set(-0.43, 0.21, 0)
      pot.add(handle)
    }
    else {
      body.position.y = 0.14
      const bottom = new THREE.Mesh(new THREE.CircleGeometry(0.22, 36), black)
      bottom.rotation.x = -Math.PI / 2
      bottom.position.y = 0.05
      pot.add(bottom)
      for (const side of [-1, 1]) {
        const handle = new THREE.Mesh(new THREE.TorusGeometry(0.067, 0.016, 8, 18, Math.PI), metal)
        handle.rotation.set(Math.PI / 2, 0, side < 0
          ? Math.PI / 2
          : -Math.PI / 2)
        handle.position.set(side * 0.26, 0.18, 0)
        pot.add(handle)
      }
    }
    pot.add(body)
    const rim = new THREE.Mesh(new THREE.TorusGeometry(id === 'wok'
      ? 0.3
      : 0.245, 0.011, 8, 64), id === 'wok'
      ? black
      : metal)
    rim.rotation.x = Math.PI / 2
    rim.position.y = id === 'wok'
      ? 0.2
      : 0.23
    pot.add(rim)
    kitchen.add(pot)
  }
  const tray = addBox(0.82, 0.035, 0.42, wood, -1.35, 0.923, 0.3)
  tray.rotation.y = 0.035
  SOLID_IDS.forEach((id, index) => {
    const ingredient = new THREE.Group()
    ingredient.name = `pick_${id}`
    ingredient.position.set(-1.65 + (index % 3) * 0.28, 0.965, 0.12 + Math.floor(index / 3) * 0.27)
    for (let i = 0; i < 5; i++) {
      const piece = createFood(id, i)
      piece.position.set(Math.cos(i * 2.4) * 0.05, 0.02, Math.sin(i * 2.4) * 0.05)
      piece.scale.setScalar(1.4)
      ingredient.add(piece)
    }
    kitchen.add(ingredient)
  })
  const ceramic = new THREE.MeshStandardMaterial({ color: '#eee9d7', roughness: 0.33 })
  const plate = new THREE.Mesh(new THREE.CylinderGeometry(0.265, 0.23, 0.025, 48), ceramic)
  plate.position.set(1.05, 0.925, 0.37)
  plate.name = 'serve_plate'
  kitchen.add(plate)
  const pot = new THREE.Mesh(new THREE.CylinderGeometry(0.13, 0.09, 0.21, 16), new THREE.MeshStandardMaterial({ color: '#bc7554', roughness: 0.9 }))
  pot.position.set(-0.95, 1.34, -0.95)
  kitchen.add(pot)
  for (let i = 0; i < 12; i++) {
    const leaf = new THREE.Mesh(new THREE.SphereGeometry(0.09, 8, 5), new THREE.MeshStandardMaterial({
      color: i % 2
        ? '#63885b'
        : '#7d9a62',
      roughness: 0.8,
    }))
    leaf.position.set(-0.95 + Math.sin(i * 2.3) * 0.12, 1.5 + Math.cos(i) * 0.08, -0.95 + Math.cos(i * 2.3) * 0.09)
    leaf.scale.set(0.45, 1, 0.45)
    leaf.rotation.z = Math.sin(i * 2) * 0.8
    kitchen.add(leaf)
  }
  addBox(1.5, 0.065, 0.24, oak, 1.45, 1.93, -1.03)
  for (let i = 0; i < 4; i++) {
    const jar = new THREE.Mesh(new THREE.CylinderGeometry(0.075, 0.075, 0.2, 16), new THREE.MeshStandardMaterial({ color: [
      '#cbaa7b',
      '#e0cc9f',
      '#b29f70',
      '#c58f62',
    ][i], roughness: 0.6 }))
    jar.position.set(0.95 + i * 0.3, 2.065, -1.02)
    kitchen.add(jar)
  }
  enableShadows(kitchen)
  scene.add(kitchen)
  return kitchen
}

/** 创建固定在灶前的第一人称厨房。 */
export async function createKitchenScene(canvas: HTMLCanvasElement, handlers: KitchenHandlers): Promise<KitchenScene> {
  const renderer = new THREE.WebGLRenderer({
    canvas,
    antialias: true,
    alpha: false,
    powerPreference: 'high-performance',
  })
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.8))
  renderer.outputColorSpace = THREE.SRGBColorSpace
  renderer.toneMapping = THREE.ACESFilmicToneMapping
  renderer.toneMappingExposure = 1.02
  renderer.shadowMap.enabled = true
  renderer.shadowMap.type = THREE.PCFShadowMap
  canvas.style.touchAction = 'none'
  const scene = new THREE.Scene()
  scene.background = new THREE.Color('#e9e1d1')
  scene.fog = new THREE.Fog('#e9e1d1', 7, 20)
  const reflectionRoom = new RoomEnvironment()
  const reflectionGenerator = new THREE.PMREMGenerator(renderer)
  const reflection = reflectionGenerator.fromScene(reflectionRoom, 0.045)
  scene.environment = reflection.texture
  scene.environmentIntensity = 0.24
  reflectionGenerator.dispose()
  reflectionRoom.dispose()
  const camera = new THREE.PerspectiveCamera(55, 1, 0.04, 35)
  camera.rotation.order = 'YXZ'
  scene.add(camera)
  const hemisphere = new THREE.HemisphereLight('#ffeac7', '#51402d', 1.25)
  scene.add(hemisphere)
  const sunlight = new THREE.DirectionalLight('#ffe0a7', 3.25)
  sunlight.position.set(-2.6, 4.8, -1.5)
  sunlight.target.position.set(0, 0.7, -0.15)
  sunlight.castShadow = true
  sunlight.shadow.mapSize.set(2048, 2048)
  sunlight.shadow.camera.left = -3.2
  sunlight.shadow.camera.right = 3.2
  sunlight.shadow.camera.top = 3.2
  sunlight.shadow.camera.bottom = -3.2
  sunlight.shadow.camera.near = 0.1
  sunlight.shadow.camera.far = 12
  sunlight.shadow.normalBias = 0.012
  sunlight.shadow.bias = -0.0001
  sunlight.shadow.radius = 4
  scene.add(sunlight, sunlight.target)
  const fill = new THREE.DirectionalLight('#dbe9e4', 0.65)
  fill.position.set(3.5, 2.4, 1.5)
  scene.add(fill)
  const windowLight = new THREE.PointLight('#ffe9bc', 2.4, 5, 2)
  windowLight.position.set(-1.6, 2.3, -0.65)
  scene.add(windowLight)

  let kitchen: THREE.Object3D
  try {
    const gltf = await new GLTFLoader().loadAsync('/models/kitchen.glb')
    kitchen = gltf.scene
    enableShadows(kitchen)
    scene.add(kitchen)
    combineFurniture(kitchen)
  }
  catch {
    kitchen = createFallbackKitchen(scene)
  }
  ageCookware(kitchen)
  let backdrop: KitchenBackdrop | null = null
  try {
    const texture = await new THREE.TextureLoader().loadAsync('/scene/hearth-room.webp')
    backdrop = new KitchenBackdrop(texture)
    scene.add(backdrop.mesh)
    kitchen.traverse((object) => {
      if (!(object instanceof THREE.Mesh))
        return
      let ancestor: THREE.Object3D | null = object
      while (ancestor && ancestor !== kitchen) {
        if (/^(?:pick_|pot_|serve_plate|tool_)/.test(ancestor.name))
          return
        ancestor = ancestor.parent
      }
      object.visible = false
    })
    const contactShadow = new THREE.Mesh(new THREE.PlaneGeometry(6.2, 2), new THREE.ShadowMaterial({ opacity: 0.36, depthWrite: false }))
    contactShadow.rotation.x = -Math.PI / 2
    contactShadow.position.set(0, 0.904, -0.15)
    contactShadow.receiveShadow = true
    contactShadow.renderOrder = -5
    scene.add(contactShadow)
    const stoveShadow = new THREE.Mesh(new THREE.PlaneGeometry(1.8, 1.02), new THREE.ShadowMaterial({ opacity: 0.48, depthWrite: false }))
    stoveShadow.rotation.x = -Math.PI / 2
    stoveShadow.position.set(0, 0.95, 0.05)
    stoveShadow.receiveShadow = true
    stoveShadow.renderOrder = -4
    scene.add(stoveShadow)
    const placements: Partial<Record<IngredientId, [number, number, number]>> = {
      egg: [-1.46, 0.904, -0.4],
      mushroom: [-1.08, 0.904, -0.63],
      tomato: [1.26, 0.944, -0.32],
      greens: [1.78, 0.904, -0.28],
      salt: [1.38, 0.904, -0.98],
      water: [-1.8, 0.904, -0.92],
      oil: [2.18, 0.904, -0.98],
      soy: [1.98, 0.904, -1.04],
    }
    for (const [id, position] of Object.entries(placements)) {
      const item = kitchen.getObjectByName(`pick_${id}`)
      if (item)
        item.position.set(...position)
    }
    for (const id of ['egg', 'mushroom'])
      kitchen.getObjectByName(`pick_${id}`)?.scale.setScalar(0.8)
    for (const name of [
      'pick_tofu',
      'pick_garlic',
      'pick_pepper',
      'tool_tray',
      'tool_spatula',
      'tool_ladle',
    ]) {
      const object = kitchen.getObjectByName(name)
      if (object)
        object.visible = false
    }
    kitchen.traverse((object) => {
      if (!(object instanceof THREE.Mesh) || !object.name.startsWith('tray_'))
        return
      const sources = Array.isArray(object.material)
        ? object.material
        : [object.material]
      const materials = sources.map((source) => {
        const material = source.clone() as THREE.MeshStandardMaterial
        material.color.set('#dcc5a1')
        material.roughness = 0.63
        material.metalness = 0
        return material
      })
      object.material = Array.isArray(object.material)
        ? materials
        : materials[0]
      if (object.name === 'tray_tomato' || object.name === 'tray_greens') {
        object.geometry.computeBoundingBox()
        const center = object.geometry.boundingBox!.getCenter(new THREE.Vector3())
        object.updateMatrix()
        const before = center.clone().applyMatrix4(object.matrix)
        object.scale.multiplyScalar(0.84)
        object.updateMatrix()
        object.position.add(before.sub(center.applyMatrix4(object.matrix)))
      }
    })
    for (const id of ['oil', 'soy']) {
      kitchen.getObjectByName(`pick_${id}`)?.traverse((object) => {
        if (!(object instanceof THREE.Mesh))
          return
        if (object.name.includes('标签')) {
          object.visible = false
          return
        }
        const sources = Array.isArray(object.material)
          ? object.material
          : [object.material]
        const materials = sources.map((source) => {
          const material = source.clone() as THREE.MeshStandardMaterial
          material.color.set(id === 'oil'
            ? '#76502a'
            : '#492c1d')
          material.roughness = 0.5
          material.metalness = 0
          return material
        })
        object.material = Array.isArray(object.material)
          ? materials
          : materials[0]
      })
    }
  }
  catch {
    // 环境图片暂不可用时，厨房模型提供完整的墙面和工作台。
  }
  const steamTexture = createSteamTexture()
  const pots: Record<PotId, PotGraphics> = {
    wok: createPotGraphics('wok', scene, steamTexture),
    stockpot: createPotGraphics('stockpot', scene, steamTexture),
  }
  const hearthFire: Record<PotId, THREE.Sprite[]> = { wok: [], stockpot: [] }
  let fireTexture: THREE.Texture | null = null
  try {
    fireTexture = await new THREE.TextureLoader().loadAsync('/scene/hearth-flame.webp')
    fireTexture.colorSpace = THREE.SRGBColorSpace
    for (const id of POT_IDS) {
      for (let layer = 0; layer < 2; layer++) {
        const flame = new THREE.Sprite(new THREE.SpriteMaterial({
          map: fireTexture,
          color: '#ffffff',
          transparent: true,
          opacity: layer ? 0.38 : 0.95,
          depthWrite: false,
          toneMapped: false,
          blending: THREE.AdditiveBlending,
        }))
        flame.position.set(id === 'wok'
          ? 0.03
          : -0.09, -0.04, 0.48 - pots[id].position.z + layer * 0.005)
        flame.userData.baseY = flame.position.y
        flame.userData.baseX = flame.position.x
        flame.renderOrder = 3
        pots[id].root.add(flame)
        hearthFire[id].push(flame)
      }
    }
  }
  catch {
    // 火焰图片暂不可用时，炉门内的几何火舌随火力摇动。
  }
  for (const id of POT_IDS) {
    const model = kitchen.getObjectByName(`pot_${id}`)
    const rim = Number(model?.userData.rim_y)
    if (Number.isFinite(rim))
      pots[id].selection.position.y = rim - pots[id].position.y + 0.003
  }
  const hitTargets: THREE.Object3D[] = []
  const ingredientAnchors = new Map<IngredientId, THREE.Vector3>()
  kitchen.traverse((object) => {
    if (object.name.startsWith('pick_')) {
      const id = object.name.slice(5) as IngredientId
      if (!INGREDIENT_IDS.includes(id))
        return
      object.userData.ingredient = id
      hitTargets.push(object)
      ingredientAnchors.set(id, new THREE.Box3().setFromObject(object).getCenter(new THREE.Vector3()))
    }
  })
  for (const id of POT_IDS) {
    const hit = new THREE.Mesh(
      new THREE.CylinderGeometry(id === 'wok'
        ? 0.34
        : 0.28, id === 'wok'
        ? 0.34
        : 0.28, 0.26, 24),
      new THREE.MeshBasicMaterial({ visible: false }),
    )
    hit.position.copy(pots[id].position).add(new THREE.Vector3(0, 0.16, 0))
    hit.userData.pot = id
    scene.add(hit)
    hitTargets.push(hit)
  }
  const heldMarker = new THREE.Mesh(
    new THREE.TorusGeometry(0.11, 0.006, 6, 48),
    new THREE.MeshBasicMaterial({
      color: '#f2c872',
      transparent: true,
      opacity: 0.82,
      depthWrite: false,
    }),
  )
  heldMarker.rotation.x = Math.PI / 2
  heldMarker.visible = false
  scene.add(heldMarker)
  const serving = new THREE.Group()
  const servingAnchor = kitchen.getObjectByName('serve_plate')
  if (servingAnchor && backdrop)
    servingAnchor.position.x = 1.12
  if (servingAnchor)
    servingAnchor.visible = false
  serving.position.copy(servingAnchor
    ? servingAnchor.getWorldPosition(new THREE.Vector3())
    : new THREE.Vector3(1.05, 0.925, 0.37))
  serving.position.y = Math.max(serving.position.y + 0.03, 0.93)
  scene.add(serving)
  serving.visible = false
  const precisionModels = new Map<IngredientId, THREE.Group>()
  const toolModels = new Map<PotId, THREE.Group>()
  let signatureSource: THREE.Group | null = null
  let signatureInPot: DishGraphics | null = null
  let soupSource: THREE.Group | null = null
  let soupInPot: DishGraphics | null = null
  const yawLimit = backdrop ? 0.025 : 0.65
  const pitchLimit = backdrop ? 0.02 : 0.29
  const holdingRig = new THREE.Group()
  const holdingDish = new THREE.Group()
  holdingRig.add(holdingDish)
  camera.add(holdingRig)
  holdingRig.visible = false
  const holdingPosition = new THREE.Vector3()
  let shownIngredient: IngredientId | null = null
  let holdingFood: THREE.Group | null = null
  let emptiedHolding = false
  let holdingAmount = 0
  let pouring = 0
  const falling: FallingFood[] = []
  const raycaster = new THREE.Raycaster()
  const pointer = new THREE.Vector2()
  let yaw = 0
  let pitchOffset = 0
  let targetYaw = 0
  let targetPitch = 0
  let basePitch = -0.34
  let elapsed = 0
  let disposed = false
  let needsRender = true
  let lastSelected: PotId | undefined
  let lastHeld: IngredientId | null | undefined
  let plateAnimation = 0
  let servingLook = 0
  let servingReturnYaw = 0
  let servingReturnPitch = 0
  let drag: { id: number, x: number, y: number, lastX: number, lastY: number, distance: number, time: number } | null = null

  /** 在眼前的小陶碟里摆一份食材，精品食材复用已经加载的模型。 */
  const prepareHolding = (id: IngredientId) => {
    holdingDish.children.forEach(releaseObject)
    holdingDish.clear()
    shownIngredient = id
    emptiedHolding = false
    const spoon = !SOLID_IDS.includes(id)
    const profile = [
      new THREE.Vector2(0, 0),
      new THREE.Vector2(0.075, 0),
      new THREE.Vector2(0.112, 0.026),
      new THREE.Vector2(0.116, 0.04),
      new THREE.Vector2(0.109, 0.043),
      new THREE.Vector2(0.099, 0.028),
      new THREE.Vector2(0.07, 0.012),
      new THREE.Vector2(0, 0.012),
    ]
    const bowl = new THREE.Mesh(new THREE.LatheGeometry(profile, 36), new THREE.MeshStandardMaterial({
      color: spoon ? '#c69d68' : '#ece8d5',
      roughness: spoon ? 0.68 : 0.34,
    }))
    if (spoon) {
      bowl.scale.set(0.62, 0.6, 0.8)
      const handle = new THREE.Mesh(new THREE.CylinderGeometry(0.009, 0.012, 0.23, 8), new THREE.MeshStandardMaterial({ color: '#bc8d53', roughness: 0.72 }))
      handle.rotation.z = -Math.PI / 2
      handle.position.set(0.16, 0.017, 0)
      holdingDish.add(handle)
    }
    holdingDish.add(bowl)
    const content = new THREE.Group()
    holdingFood = content
    holdingDish.add(content)
    const template = precisionModels.get(id)
    if (template && SOLID_IDS.includes(id)) {
      const food = new THREE.Group()
      const replica = template.clone(true)
      replica.position.set(0, 0, 0)
      replica.traverse((object) => {
        object.userData.sharedResources = true
      })
      food.add(replica)
      const bounds = new THREE.Box3().setFromObject(replica)
      const size = bounds.getSize(new THREE.Vector3())
      replica.position.sub(bounds.getCenter(new THREE.Vector3()))
      replica.position.y += size.y / 2
      food.scale.setScalar(Math.min(0.16 / Math.max(size.x, size.z, 0.001), 0.135 / Math.max(size.y, 0.001)))
      food.position.y = 0.014
      content.add(food)
    }
    else if (id === 'oil' || id === 'water' || id === 'soy') {
      const pool = new THREE.Mesh(new THREE.CircleGeometry(0.055, 28), new THREE.MeshPhysicalMaterial({
        color: id === 'oil'
          ? '#d8a646'
          : id === 'soy'
            ? '#56321b'
            : '#b9d8d1',
        roughness: 0.12,
        clearcoat: 1,
        transparent: true,
        opacity: 0.88,
      }))
      pool.rotation.x = -Math.PI / 2
      pool.position.y = 0.019
      content.add(pool)
    }
    else {
      const count = spoon ? 9 : 4
      for (let i = 0; i < count; i++) {
        const item = createFood(id, i)
        item.position.set(Math.cos(i * 2.4) * (spoon ? 0.025 : 0.045), 0.035 + (i % 2) * 0.012, Math.sin(i * 2.4) * (spoon ? 0.021 : 0.038))
        item.scale.setScalar(spoon ? 0.6 : 0.85)
        content.add(item)
      }
    }
    holdingDish.rotation.x = 0.42
    holdingDish.traverse((object) => {
      if (object instanceof THREE.Mesh)
        object.castShadow = false
    })
    needsRender = true
  }

  /** 更新画布大小，并在竖屏时扩大可见灶台的范围。 */
  const resize = () => {
    needsRender = true
    const width = Math.max(1, canvas.clientWidth)
    const height = Math.max(1, canvas.clientHeight)
    const aspect = width / height
    camera.aspect = aspect
    const verticalFromHorizontal = THREE.MathUtils.radToDeg(2 * Math.atan(Math.tan(THREE.MathUtils.degToRad(54) / 2) / aspect))
    const environmentFov = aspect > 1672 / 941
      ? THREE.MathUtils.radToDeg(2 * Math.atan(Math.tan(THREE.MathUtils.degToRad(32)) * (1672 / 941) / aspect))
      : 64
    camera.fov = backdrop && aspect >= 0.8
      ? environmentFov
      : THREE.MathUtils.clamp(verticalFromHorizontal, backdrop ? 64 : 52, 97)
    if (backdrop)
      camera.fov = THREE.MathUtils.radToDeg(2 * Math.atan(Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)) * BACKDROP_CROP))
    const narrow = aspect < 0.8
    camera.position.set(backdrop
      ? -0.1
      : 0, narrow ? 1.64 : 1.6, backdrop ? 1.72 : 1.45)
    basePitch = backdrop
      ? -0.355
      : narrow
        ? -0.37
        : -0.34
    holdingPosition.set(narrow ? 0.2 : 0.43, narrow
      ? -0.21
      : -0.14, narrow
      ? -0.66
      : -0.75)
    camera.updateProjectionMatrix()
    backdrop?.resize(camera, basePitch)
    renderer.setSize(width, height, false)
  }
  const resizeObserver = new ResizeObserver(resize)
  resizeObserver.observe(canvas)
  resize()

  /** 仅将没有拖动的短按解释为点击。 */
  const onPointerDown = (event: PointerEvent) => {
    if (event.button !== 0 || drag)
      return
    servingLook = 0
    drag = {
      id: event.pointerId,
      x: event.clientX,
      y: event.clientY,
      lastX: event.clientX,
      lastY: event.clientY,
      distance: 0,
      time: performance.now(),
    }
    canvas.setPointerCapture(event.pointerId)
  }
  /** 拖动鼠标或手指时围绕固定观察点转头。 */
  const onPointerMove = (event: PointerEvent) => {
    if (!drag || drag.id !== event.pointerId)
      return
    const dx = event.clientX - drag.lastX
    const dy = event.clientY - drag.lastY
    drag.distance += Math.hypot(dx, dy)
    if (drag.distance > 7) {
      targetYaw = THREE.MathUtils.clamp(targetYaw - dx * 0.0018, -yawLimit, yawLimit)
      targetPitch = THREE.MathUtils.clamp(targetPitch - dy * 0.0016, -pitchLimit, pitchLimit)
      canvas.style.cursor = 'grabbing'
    }
    drag.lastX = event.clientX
    drag.lastY = event.clientY
  }
  /** 沿父节点查找食材或锅具名称，允许点击模型的任意组成部分。 */
  const pick = (x: number, y: number) => {
    const rect = canvas.getBoundingClientRect()
    pointer.set(((x - rect.left) / rect.width) * 2 - 1, -((y - rect.top) / rect.height) * 2 + 1)
    raycaster.setFromCamera(pointer, camera)
    const intersections = raycaster.intersectObjects(hitTargets, true)
    for (const intersection of intersections) {
      let ancestor: THREE.Object3D | null = intersection.object
      let visible = true
      while (ancestor) {
        if (!ancestor.visible) {
          visible = false
          break
        }
        ancestor = ancestor.parent
      }
      if (!visible)
        continue
      let object: THREE.Object3D | null = intersection.object
      while (object) {
        if (object.userData.pot) {
          handlers.onPot(object.userData.pot as PotId)
          return
        }
        if (object.userData.ingredient) {
          handlers.onIngredient(object.userData.ingredient as IngredientId)
          return
        }
        object = object.parent
      }
    }
  }
  const onPointerUp = (event: PointerEvent) => {
    if (!drag || drag.id !== event.pointerId)
      return
    const isTap = drag.distance < 8 && Math.hypot(event.clientX - drag.x, event.clientY - drag.y) < 8 && performance.now() - drag.time < 650
    drag = null
    if (canvas.hasPointerCapture(event.pointerId))
      canvas.releasePointerCapture(event.pointerId)
    canvas.style.cursor = 'grab'
    if (isTap)
      pick(event.clientX, event.clientY)
  }
  const onPointerCancel = () => {
    drag = null
    canvas.style.cursor = 'grab'
  }
  canvas.style.cursor = 'grab'
  canvas.addEventListener('pointerdown', onPointerDown)
  canvas.addEventListener('pointermove', onPointerMove)
  canvas.addEventListener('pointerup', onPointerUp)
  canvas.addEventListener('pointercancel', onPointerCancel)

  return {
    update(view, selected, held, dt) {
      if (disposed)
        return
      dt = Math.min(Math.max(dt, 0), 0.08)
      if (dt === 0 && !needsRender && selected === lastSelected && held === lastHeld)
        return
      elapsed += dt
      if (servingLook > 0) {
        servingLook -= dt
        if (servingLook <= 0) {
          targetYaw = servingReturnYaw
          targetPitch = servingReturnPitch
        }
      }
      yaw = THREE.MathUtils.damp(yaw, targetYaw, 15, dt)
      pitchOffset = THREE.MathUtils.damp(pitchOffset, targetPitch, 15, dt)
      camera.rotation.set(basePitch + pitchOffset, yaw, 0, 'YXZ')
      if (held && held !== lastHeld) {
        pouring = 0
        prepareHolding(held)
      }
      if (pouring > 0 && pouring - dt <= 0)
        emptiedHolding = true
      pouring = Math.max(0, pouring - dt)
      const holdingTarget = held || pouring > 0
        ? 1
        : 0
      holdingAmount = THREE.MathUtils.damp(holdingAmount, holdingTarget, 13, dt)
      holdingRig.visible = holdingAmount > 0.015
      holdingRig.position.copy(holdingPosition)
      holdingRig.position.y -= (1 - holdingAmount) * 0.24
      holdingRig.rotation.z = pouring > 0
        ? Math.sin((1 - pouring / 0.72) * Math.PI) * 0.9
        : 0
      holdingRig.scale.setScalar(0.8 + holdingAmount * 0.2)
      if (holdingFood) {
        const slide = pouring > 0
          ? THREE.MathUtils.clamp((1 - pouring / 0.72 - 0.1) / 0.65, 0, 1)
          : 0
        holdingFood.visible = !emptiedHolding
        holdingFood.position.x = -slide * 0.1
        holdingFood.position.y = slide * 0.025
        holdingFood.scale.setScalar(1 - slide * 0.92)
      }
      for (const id of POT_IDS) {
        const pot = pots[id]
        const state = view[id]
        const key = JSON.stringify(state.contents)
        if (key !== pot.contentKey) {
          pot.contentKey = key
          rebuildFood(pot, state.contents)
          if (SOLID_IDS.some(ingredient => (state.contents[ingredient] ?? 0) > 0))
            pot.ingredients = { ...state.contents }
        }
        if (pot.food.children.length > 0) {
          pot.cookingProgress = state.progress
          pot.scorch = state.scorch
        }
        pot.selection.visible = id === selected
        pot.selection.material.opacity = 0.16 + Math.sin(elapsed * 2) * 0.035
        const water = Math.max(0, state.water)
        const oil = state.contents.oil ?? 0
        const soy = state.contents.soy ?? 0
        const signatureVisible = id === 'wok' && signatureInPot !== null
          && state.progress >= 0.7 && (state.contents.tomato ?? 0) > 0 && (state.contents.egg ?? 0) > 0
          && SOLID_IDS.every(ingredient => ingredient === 'tomato' || ingredient === 'egg' || !(state.contents[ingredient] ?? 0))
        const soupVisible = id === 'stockpot' && soupInPot !== null && water > 0.08
          && state.progress >= 0.7 && (state.contents.mushroom ?? 0) > 0 && (state.contents.tofu ?? 0) > 0
          && SOLID_IDS.every(ingredient => ingredient === 'mushroom' || ingredient === 'tofu' || !(state.contents[ingredient] ?? 0))
        pot.food.visible = !signatureVisible && !soupVisible
        if (id === 'wok' && signatureInPot) {
          signatureInPot.root.visible = signatureVisible
          const portion = Math.min(1.07, Math.sqrt(((state.contents.tomato ?? 0) + (state.contents.egg ?? 0)) / 2))
          signatureInPot.root.scale.setScalar(signatureInPot.fittedScale * Math.max(0.82, portion))
          signatureInPot.root.position.y = pot.foodHeight - 0.025 + (pot.stirring > 0
            ? Math.abs(Math.sin(elapsed * 13)) * 0.018
            : 0)
          signatureInPot.root.rotation.y = pot.stirAngle
          setDishScorch(signatureInPot, state.scorch)
        }
        pot.liquid.visible = water > 0.02 || oil > 0
        pot.liquid.position.y = pot.foodHeight - 0.025 + Math.min(water, 3) * 0.008
        pot.liquid.material.color.set(soy
          ? '#a16c34'
          : state.contents.tomato
            ? '#ddaa64'
            : water > 0.1
              ? '#a4773e'
              : '#cc9d3e')
        pot.liquid.material.opacity = water > 0.1
          ? 0.83
          : 0.43
        pot.food.position.y = id === 'stockpot' && water > 0.08
          ? pot.liquid.position.y - 0.003
          : pot.foodHeight
        if (id === 'stockpot' && soupInPot) {
          soupInPot.root.visible = soupVisible
          soupInPot.root.position.y = pot.liquid.position.y - 0.017 + Math.sin(elapsed * 2.1) * 0.002
          soupInPot.root.rotation.y = pot.stirAngle * 0.5
          setDishScorch(soupInPot, state.scorch)
        }
        for (const [material, base] of pot.colors) {
          material.color.copy(base).lerp(COOKED_COLOR, Math.max(0, state.progress - 0.5) * 0.25).lerp(BURNT_COLOR, state.scorch * 0.85)
          material.roughness = 0.48 + state.scorch * 0.36
        }
        pot.stirring = Math.max(0, pot.stirring - dt)
        if (id !== selected)
          pot.stirring = 0
        if (pot.stirring > 0)
          pot.stirAngle += dt * 4.3
        pot.food.rotation.y = pot.stirAngle
        pot.paddle.visible = pot.stirring > 0
        const actionTime = 1.25 - pot.stirring
        const wristLift = actionTime < 0.25
          ? actionTime / 0.25
          : actionTime < 0.68
            ? 1
            : Math.max(0, 1 - (actionTime - 0.68) / 0.5)
        pot.paddle.position.set(Math.sin(pot.stirAngle * 2) * 0.045, pot.foodHeight + 0.055 + wristLift * 0.145, 0.13 + wristLift * 0.04)
        pot.paddle.rotation.y = Math.sin(pot.stirAngle * 2) * 0.12
        pot.food.children.forEach((item, index) => {
          const movement = pot.stirring > 0
            ? Math.abs(Math.sin(elapsed * 15 + index)) * 0.045
            : state.boiling
              ? Math.sin(elapsed * 6 + index) * 0.004
              : 0
          item.position.y = Number(item.userData.baseY ?? 0) + movement
          item.rotation.z = pot.stirring > 0
            ? Math.sin(elapsed * 12 + index) * 0.17
            : 0
        })
        pot.flames.forEach((flame, index) => {
          flame.visible = state.heat > 0 && !fireTexture
          flame.scale.y = (0.55 + state.heat * 0.28) * (0.9 + Math.sin(elapsed * 11 + index * 2.7) * 0.22)
          flame.position.y = -0.12 + state.heat * 0.003
          flame.rotation.z = Math.sin(elapsed * 8 + index * 2.3) * 0.2
        })
        pot.firelight.intensity = state.heat * (0.7 + Math.sin(elapsed * 11 + (id === 'wok'
          ? 0
          : 1.7)) * 0.065)
        hearthFire[id].forEach((flame, index) => {
          flame.visible = state.heat > 0
          const flutter = Math.sin(elapsed * 11 + index * 2.3 + (id === 'wok'
            ? 0
            : 1.4))
          const height = (0.12 + state.heat * 0.035) * (1 + flutter * 0.065)
          flame.scale.set((0.32 + state.heat * 0.04) * (index ? 0.65 : 1) * (1 - flutter * 0.025), height * (index ? 0.8 : 1), 1)
          flame.position.y = Number(flame.userData.baseY) + (height - 0.155) * 0.44
          flame.position.x = Number(flame.userData.baseX) + Math.sin(elapsed * 5 + index) * 0.008 + index * 0.035
          flame.material.rotation = Math.sin(elapsed * 6 + index * 2) * 0.035
        })
        const heat = THREE.MathUtils.clamp((state.temperature - 48) / 78, 0, 1)
        const steamAmount = water > 0.04
          ? heat * 0.88
          : pot.food.children.length > 0
            ? heat * (state.contents.tomato ? 0.36 : 0.24)
            : 0
        const smoke = state.scorch > 0.5
          ? state.scorch * 0.6
          : 0
        pot.steam.visible = steamAmount > 0 || smoke > 0
        pot.wisps.forEach((wisp, index) => {
          const phase = (wisp.phase + elapsed * (0.13 + (index % 3) * 0.018)) % 1
          wisp.sprite.position.set(Math.cos(wisp.offset + phase * 1.6) * (0.06 + phase * 0.13), 0.025 + phase * 0.65, Math.sin(wisp.offset) * 0.08)
          const size = 0.09 + phase * 0.28
          wisp.sprite.scale.set(size * 0.8, size * 1.5, 1)
          wisp.sprite.material.opacity = Math.sin(phase * Math.PI) * Math.max(steamAmount, smoke) * 0.43
          wisp.sprite.material.color.set(smoke > steamAmount
            ? '#8b8277'
            : '#fffdf5')
          wisp.sprite.material.rotation = Math.sin(wisp.offset + phase) * 0.35
        })
        pot.bubbles.forEach((bubble, index) => {
          bubble.visible = state.boiling && water > 0.08
          const phase = (elapsed * 1.5 + index * 0.618) % 1
          const angle = index * 2.399
          bubble.position.set(Math.cos(angle) * pot.radius * (0.2 + (index % 4) * 0.18), pot.liquid.position.y + 0.003, Math.sin(angle) * pot.radius * (0.2 + (index % 4) * 0.18))
          bubble.scale.setScalar(0.2 + Math.sin(phase * Math.PI) * 0.85)
          bubble.scale.y *= 0.45
        })
      }
      for (let i = falling.length - 1; i >= 0; i--) {
        const item = falling[i]
        item.age += dt
        item.object.visible = item.age >= 0
        if (item.age < 0)
          continue
        const t = Math.min(item.age / item.duration, 1)
        item.object.position.lerpVectors(item.start, item.end, t)
        item.object.position.y += Math.sin(t * Math.PI) * 0.18
        item.object.rotation.x += dt * 3.2
        item.object.rotation.z += dt * 1.4
        item.object.scale.setScalar(t > 0.86
          ? Math.max(0.1, (1 - t) / 0.14)
          : 1)
        if (t >= 1) {
          scene.remove(item.object)
          releaseObject(item.object)
          falling.splice(i, 1)
        }
      }
      const anchor = held
        ? ingredientAnchors.get(held)
        : null
      heldMarker.visible = Boolean(anchor)
      if (anchor) {
        heldMarker.position.copy(anchor)
        heldMarker.position.y = 0.947
        heldMarker.scale.setScalar(1 + Math.sin(elapsed * 3) * 0.04)
      }
      if (plateAnimation > 0) {
        plateAnimation = Math.max(0, plateAnimation - dt)
        serving.scale.setScalar(1 + Math.sin((1 - plateAnimation) * Math.PI) * 0.08)
      }
      renderer.render(scene, camera)
      needsRender = false
      lastSelected = selected
      lastHeld = held
    },
    addIngredient(potId, id) {
      const pot = pots[potId]
      if (shownIngredient !== id)
        prepareHolding(id)
      pouring = 0.72
      holdingAmount = Math.max(holdingAmount, 0.8)
      holdingRig.position.copy(holdingPosition)
      camera.updateWorldMatrix(true, true)
      const pourStart = holdingRig.getWorldPosition(new THREE.Vector3())
      const random = randomSequence(Math.floor(elapsed * 1000) + 1)
      const count = [
        'oil',
        'water',
        'soy',
        'salt',
        'pepper',
      ].includes(id)
        ? 7
        : 5
      for (let i = 0; i < count; i++) {
        const object = createFood(id, i)
        const start = pourStart.clone().add(new THREE.Vector3((random() - 0.5) * 0.08, 0.06 + random() * 0.04, (random() - 0.5) * 0.06))
        const end = pot.position.clone().add(new THREE.Vector3((random() - 0.5) * pot.radius, pot.foodHeight + 0.02, (random() - 0.5) * pot.radius))
        object.position.copy(start)
        scene.add(object)
        falling.push({
          object,
          start,
          end,
          age: -i * 0.035,
          duration: 0.56 + random() * 0.1,
          pot: potId,
        })
      }
    },
    stir(potId) {
      for (const id of POT_IDS)
        pots[id].stirring = 0
      pots[potId].stirring = 1.25
    },
    plate(potId, result) {
      if (servingAnchor)
        servingAnchor.visible = true
      serving.visible = true
      serving.children.forEach(releaseObject)
      serving.clear()
      const pot = pots[potId]
      const ids = SOLID_IDS.filter(id => (pot.ingredients[id] ?? 0) > 0)
      const random = randomSequence(82)
      const count = Math.min(28, Math.max(10, ids.length * 7))
      const signatureVisible = signatureSource && potId === 'wok' && (result.recipeId === 'tomato-eggs'
        || (pot.cookingProgress >= 0.7 && ids.length === 2 && ids.includes('tomato') && ids.includes('egg')))
      const soupVisible = soupSource && potId === 'stockpot' && (result.recipeId === 'mushroom-tofu-soup'
        || (pot.cookingProgress >= 0.7 && ids.length === 2 && ids.includes('mushroom') && ids.includes('tofu')))
      const foodLift = potId === 'stockpot'
        ? 0.085
        : 0
      if (potId === 'stockpot') {
        const profile = [
          new THREE.Vector2(0, 0),
          new THREE.Vector2(0.13, 0),
          new THREE.Vector2(0.18, 0.025),
          new THREE.Vector2(0.227, 0.095),
          new THREE.Vector2(0.23, 0.115),
          new THREE.Vector2(0.219, 0.117),
          new THREE.Vector2(0.21, 0.093),
          new THREE.Vector2(0.165, 0.03),
          new THREE.Vector2(0.12, 0.015),
          new THREE.Vector2(0, 0.015),
        ]
        const bowl = new THREE.Mesh(new THREE.LatheGeometry(profile, 48), new THREE.MeshStandardMaterial({ color: '#eee9d7', roughness: 0.28, metalness: 0.01 }))
        bowl.castShadow = true
        bowl.receiveShadow = true
        serving.add(bowl)
      }
      if (signatureVisible && signatureSource) {
        const dish = createDishGraphics(signatureSource, 0.4, 0.13, '#ffd18a')
        setDishScorch(dish, pot.scorch)
        serving.add(dish.root)
      }
      if (soupVisible && soupSource) {
        const dish = createDishGraphics(soupSource, 0.35, 0.06)
        dish.root.position.y = foodLift - 0.01
        setDishScorch(dish, pot.scorch)
        serving.add(dish.root)
      }
      const dynamicCount = signatureVisible || soupVisible
        ? 0
        : count
      for (let i = 0; i < dynamicCount; i++) {
        const item = createFood(ids[i % ids.length] ?? 'egg', i)
        const angle = random() * TAU
        const radius = Math.sqrt(random()) * 0.18
        item.position.set(Math.cos(angle) * radius, foodLift + 0.012 + random() * 0.045, Math.sin(angle) * radius)
        item.rotation.y = random() * TAU
        item.traverse((object) => {
          if (object instanceof THREE.Mesh && object.material instanceof THREE.MeshStandardMaterial) {
            object.material.color.lerp(COOKED_COLOR, Math.max(0, pot.cookingProgress - 0.5) * 0.25)
            object.material.color.lerp(BURNT_COLOR, pot.scorch * 0.85)
          }
        })
        serving.add(item)
      }
      if (potId === 'stockpot') {
        const soup = new THREE.Mesh(new THREE.CircleGeometry(0.207, 48), new THREE.MeshPhysicalMaterial({
          color: pot.scorch > 0.5
            ? '#59412e'
            : '#d1a36c',
          roughness: 0.2,
          clearcoat: 1,
          transparent: true,
          opacity: 0.88,
        }))
        soup.rotation.x = -Math.PI / 2
        soup.position.y = foodLift + 0.008
        serving.add(soup)
      }
      plateAnimation = 1
      serving.userData.dishName = result.name
      pot.ingredients = {}
      servingReturnYaw = targetYaw
      servingReturnPitch = targetPitch
      const dishDirection = serving.position.clone().sub(camera.position)
      targetYaw = THREE.MathUtils.clamp(-Math.atan2(dishDirection.x, -dishDirection.z) * 0.72, -yawLimit, yawLimit)
      targetPitch = THREE.MathUtils.clamp(Math.atan2(dishDirection.y, Math.hypot(dishDirection.x, dishDirection.z)) - basePitch - 0.04, -pitchLimit, pitchLimit)
      servingLook = backdrop ? 0 : 3.6
      if (backdrop) {
        targetYaw = servingReturnYaw
        targetPitch = servingReturnPitch
      }
    },
    async useIngredientModel(id, url) {
      const anchor = kitchen.getObjectByName(`pick_${id}`)
      if (!anchor || disposed)
        return
      if (id === 'water')
        anchor.position.set(-1.8, 0.904, -0.92)
      if (id === 'salt')
        anchor.position.set(1.38, 0.904, -0.98)
      const gltf = await new GLTFLoader().loadAsync(url)
      if (disposed) {
        releaseObject(gltf.scene)
        return
      }
      if (id === 'tomato')
        ripenTomato(gltf.scene)
      const source = kitchen.getObjectByName(`food_${id}`)
      const sourceBox = new THREE.Box3().setFromObject(source ?? anchor)
      const target = sourceBox.getCenter(new THREE.Vector3())
      target.y = sourceBox.min.y
      const box = new THREE.Box3().setFromObject(gltf.scene)
      const size = box.getSize(new THREE.Vector3())
      const center = box.getCenter(new THREE.Vector3())
      const width = id === 'greens'
        ? 0.23
        : id === 'water'
          ? 0.24
          : 0.19
      const height = id === 'water'
        ? 0.32
        : id === 'salt'
          ? 0.22
          : 0.23
      const scale = Math.min(width / Math.max(size.x, size.z, 0.001), height / Math.max(size.y, 0.001))
      const wrapper = new THREE.Group()
      wrapper.name = `precision_${id}`
      gltf.scene.position.sub(center)
      gltf.scene.position.y += size.y / 2
      wrapper.add(gltf.scene)
      wrapper.scale.setScalar(scale)
      anchor.updateWorldMatrix(true, false)
      wrapper.position.copy(anchor.worldToLocal(target))
      const previous = anchor.getObjectByName(`precision_${id}`)
      if (previous) {
        previous.removeFromParent()
        releaseObject(previous)
      }
      if (source) {
        source.visible = false
      }
      else {
        anchor.children.forEach((child) => {
          child.visible = false
        })
      }
      enableShadows(wrapper)
      anchor.add(wrapper)
      precisionModels.set(id, wrapper)
      ingredientAnchors.set(id, new THREE.Box3().setFromObject(wrapper).getCenter(new THREE.Vector3()))
      if (shownIngredient === id)
        prepareHolding(id)
    },
    async useToolModel(id, url) {
      let model = toolModels.get(id)
      if (!model) {
        const gltf = await new GLTFLoader().loadAsync(url)
        model = gltf.scene
        toolModels.set(id, model)
      }
      const paddle = pots[id].paddle
      paddle.children.forEach(releaseObject)
      paddle.clear()
      paddle.add(placeCookingTool(model, id, true))
      const placeholder = kitchen.getObjectByName(id === 'wok'
        ? 'tool_spatula'
        : 'tool_ladle')
      if (placeholder)
        placeholder.visible = false
      needsRender = true
    },
    async useDishModel(id, url) {
      const gltf = await new GLTFLoader().loadAsync(url)
      if (disposed) {
        releaseObject(gltf.scene)
        return
      }
      if (id === 'mushroom-tofu-soup') {
        if (soupInPot) {
          soupInPot.root.removeFromParent()
          releaseObject(soupInPot.root)
        }
        if (soupSource)
          releaseObject(soupSource)
        soupSource = gltf.scene
        soupInPot = createDishGraphics(soupSource, 0.35, 0.065)
        soupInPot.root.visible = false
        pots.stockpot.root.add(soupInPot.root)
        needsRender = true
        return
      }
      if (signatureInPot) {
        signatureInPot.root.removeFromParent()
        releaseObject(signatureInPot.root)
      }
      if (signatureSource)
        releaseObject(signatureSource)
      signatureSource = gltf.scene
      signatureInPot = createDishGraphics(signatureSource, 0.44, 0.14, '#ffd18a')
      signatureInPot.root.position.y = pots.wok.foodHeight - 0.025
      signatureInPot.root.visible = false
      pots.wok.root.add(signatureInPot.root)
      needsRender = true
    },
    dispose() {
      if (disposed)
        return
      disposed = true
      resizeObserver.disconnect()
      canvas.removeEventListener('pointerdown', onPointerDown)
      canvas.removeEventListener('pointermove', onPointerMove)
      canvas.removeEventListener('pointerup', onPointerUp)
      canvas.removeEventListener('pointercancel', onPointerCancel)
      releaseObject(scene)
      toolModels.forEach(releaseObject)
      if (signatureSource)
        releaseObject(signatureSource)
      if (soupSource)
        releaseObject(soupSource)
      steamTexture.dispose()
      reflection.dispose()
      renderer.dispose()
    },
  }
}
