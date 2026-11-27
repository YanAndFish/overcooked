import type { DishResult, IngredientId, KitchenView, MarketFoodId, PotId, PotView } from '../shared'
import type { BrothSurface } from './broth'
import type { DishGraphics } from './dish'
import type { HearthFire } from './fire'
import * as THREE from 'three'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { marketFoodIds } from '../shared'
import { addBasinWater } from './basin'
import { createBrothSurface } from './broth'
import { constrainLook, frameKitchenCamera, LOOK_LIMITS, lookSensitivity, renderPixelRatio } from './camera'
import { COOKWARE, potInteriorRadius } from './cookware'
import { lightKitchen, lightWallCandles } from './daylight'
import { createDishGraphics, setDishScorch } from './dish'
import { createHearthFire } from './fire'
import { createMarketCut, createMarketWhole, isMarketFood } from './market'
import { ageCookware, filterRoomTextures, ripenTomato } from './materials'
import { createRoomSurround } from './surround'
import { createFallbackTool, placeCookingTool, STIR_DURATION, updateCookingToolPose } from './tools'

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
  /** 接入与厨房坐标一致的房间补充模型。 */
  useInteriorModel: (url: string) => Promise<void>
  /** 平滑回到正前方的双锅位置，并停止正在进行的环顾。 */
  resetLook: () => void
  /** 解除事件监听，并释放场景使用的显卡资源。 */
  dispose: () => void
}

/** 每口锅的位置与可见内容。 */
interface PotGraphics {
  /** 这组画面对应的锅。 */
  id: PotId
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
  /** 锅中的汤面和油膜。 */
  broth: BrothSurface
  /** 沸腾时出现的气泡。 */
  bubbles: THREE.Mesh[]
  /** 锅下的炉火、炭火和火星。 */
  fire: HearthFire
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

/** 鼠标当前指向的可交互目标。 */
interface KitchenTarget {
  /** 命中的锅，未指向锅时省略。 */
  pot?: PotId
  /** 命中的食材，未指向食材时省略。 */
  ingredient?: IngredientId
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

const POT_IDS: PotId[] = ['wok', 'stockpot']
const STIR_FRY_DISH_Y = COOKWARE.wok.foodY - 0.005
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
  ...marketFoodIds,
]
const SOLID_IDS: IngredientId[] = [
  'tomato',
  'egg',
  'greens',
  'mushroom',
  'tofu',
  'garlic',
  ...marketFoodIds,
]
const TAU = Math.PI * 2
const COOKED_COLOR = new THREE.Color('#a5753c')
const BURNT_COLOR = new THREE.Color('#30251d')

/** 青椒土豆丝使用细丝，其余土豆做法使用块状切片。 */
function potatoCutStyle(pot: PotId, contents: Partial<Record<IngredientId, number>>): 'chunk' | undefined {
  const fine = pot === 'wok' && (contents['bell-pepper'] ?? 0) > 0
    && SOLID_IDS.every(id => id === 'potato' || id === 'bell-pepper' || id === 'garlic' || !(contents[id] ?? 0))
  return fine ? undefined : 'chunk'
}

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

/** 释放一个临时模型使用的几何体和材质。 */
function releaseObject(object: THREE.Object3D): void {
  object.traverse((child) => {
    if (child instanceof THREE.PointLight || child instanceof THREE.SpotLight)
      child.shadow.dispose()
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
function createFood(id: IngredientId, variant = 0, sources?: ReadonlyMap<MarketFoodId, THREE.Object3D>, style?: 'chunk'): THREE.Group {
  if (isMarketFood(id))
    return createMarketCut(id, sources?.get(id), variant, style)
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

/** 让实际炉孔内的石面接收对应火口的反射光。 */
function receiveHearthBounce(range: THREE.Object3D, strength: THREE.Vector2): void {
  const centers = POT_IDS.map((id) => {
    const [x, , z] = COOKWARE[id].origin
    return new THREE.Vector2(x, z)
  })
  const surfaces = new Set<THREE.MeshStandardMaterial>()
  range.traverse((object) => {
    if (!(object instanceof THREE.Mesh))
      return
    const materials = Array.isArray(object.material)
      ? object.material
      : [object.material]
    for (const surface of materials) {
      if (surface instanceof THREE.MeshStandardMaterial)
        surfaces.add(surface)
    }
  })
  for (const surface of surfaces) {
    surface.onBeforeCompile = (shader) => {
      shader.uniforms.hearthStrength = { value: strength }
      shader.uniforms.hearthCenters = { value: centers }
      shader.vertexShader = shader.vertexShader
        .replace('#include <common>', '#include <common>\nvarying vec3 hearthStone;')
        .replace('#include <worldpos_vertex>', /* glsl */ `
          #include <worldpos_vertex>
          hearthStone = (modelMatrix * vec4(transformed, 1.0)).xyz;
        `)
      shader.fragmentShader = shader.fragmentShader
        .replace('#include <common>', /* glsl */ `
          #include <common>
          uniform vec2 hearthStrength;
          uniform vec2 hearthCenters[2];
          varying vec3 hearthStone;

          float hearthBounceAt(vec2 offset) {
            vec2 fromFire = (offset - vec2(0.010, 0.199)) * vec2(6.0, 8.0);
            float bowl = 1.0 - smoothstep(0.238, 0.360, length(offset));
            return bowl * exp(-dot(fromFire, fromFire));
          }
        `)
        .replace('#include <lights_fragment_end>', /* glsl */ `
          #include <lights_fragment_end>
          float cavity = smoothstep(0.825, 0.875, hearthStone.y) * (1.0 - smoothstep(0.925, 0.950, hearthStone.y));
          float left = hearthBounceAt(hearthStone.xz - hearthCenters[0]);
          float right = hearthBounceAt(hearthStone.xz - hearthCenters[1]);
          float heat = dot(hearthStrength, vec2(left, right));
          vec3 stoneNormal = transformDirectionByInverseViewMatrix(normal, viewMatrix);
          float exposure = 0.39 + 0.61 * saturate(stoneNormal.y);
          vec3 warmBounce = vec3(0.72, 0.19, 0.031) * (heat * cavity * exposure);
          reflectedLight.indirectDiffuse += warmBounce * mix(diffuseColor.rgb, vec3(0.105, 0.084, 0.062), 0.30);
        `)
    }
    surface.customProgramCacheKey = () => 'hearth-stone-bounce'
    surface.needsUpdate = true
  }
}

/** 创建锅内液体、火苗和蒸汽，让烹饪状态在三维画面中可见。 */
function createPotGraphics(id: PotId, scene: THREE.Scene, steamTexture: THREE.Texture, model?: THREE.Object3D): PotGraphics {
  const root = new THREE.Group()
  const shape = COOKWARE[id]
  const position = model?.getWorldPosition(root.position) ?? root.position.fromArray(shape.origin)
  scene.add(root)
  const { foodRadius: radius, foodY: foodHeight } = shape
  const food = new THREE.Group()
  food.position.y = foodHeight
  root.add(food)
  const broth = createBrothSurface()
  broth.mesh.position.y = shape.liquidY
  root.add(broth.mesh)
  const bubbles: THREE.Mesh[] = []
  for (let i = 0; i < 12; i++) {
    const bubble = new THREE.Mesh(
      new THREE.SphereGeometry(0.008, 7, 5),
      new THREE.MeshPhysicalMaterial({
        color: '#d2be96',
        roughness: 0.17,
        transparent: true,
        opacity: 0.36,
        depthWrite: false,
      }),
    )
    bubble.scale.y = 0.45
    bubble.visible = false
    root.add(bubble)
    bubbles.push(bubble)
  }
  const fire = createHearthFire(id, model)
  scene.add(fire.root)
  const [rimRadius, rimY, rimTube] = shape.rim
  const selection = new THREE.Mesh(
    new THREE.TorusGeometry(rimRadius, 0.0025, 6, 72),
    new THREE.MeshBasicMaterial({
      color: '#e8b663',
      transparent: true,
      opacity: 0.8,
      depthWrite: false,
    }),
  )
  selection.rotation.x = -Math.PI / 2
  selection.position.y = rimY + rimTube + 0.003
  root.add(selection)
  const paddle = createPaddle(id)
  root.add(paddle)
  const steam = new THREE.Group()
  steam.position.y = rimY - 0.02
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
    id,
    root,
    food,
    colors: new Map(),
    contentKey: '',
    ingredients: {},
    cookingProgress: 0,
    scorch: 0,
    broth,
    bubbles,
    fire,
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
function rebuildFood(pot: PotGraphics, contents: PotView['contents'], sources: ReadonlyMap<MarketFoodId, THREE.Object3D>): void {
  pot.food.children.forEach(releaseObject)
  pot.food.clear()
  pot.colors.clear()
  const random = randomSequence(427)
  const style = potatoCutStyle(pot.id, contents)
  for (const id of SOLID_IDS) {
    const amount = contents[id] ?? 0
    const count = id === 'potato' && !style
      ? Math.min(36, Math.round(amount * 26))
      : Math.min(22, Math.round(amount * (id === 'garlic'
          ? 5
          : id === 'egg'
            ? 13
            : 9)))
    for (let i = 0; i < count; i++) {
      const item = createFood(id, i, sources, style)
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
    const shape = COOKWARE[id]
    pot.name = `pot_${id}`
    pot.position.fromArray(shape.origin)
    const profile = shape.outer.concat([...shape.inner].reverse()).map(([radius, y]) => new THREE.Vector2(radius, y))
    const bodyMaterial = id === 'wok'
      ? black
      : metal
    const body = new THREE.Mesh(new THREE.LatheGeometry(profile, 48), bodyMaterial)
    if (id === 'wok') {
      const handle = new THREE.Mesh(new THREE.CylinderGeometry(0.027, 0.032, 0.34, 12), wood)
      handle.rotation.z = Math.PI / 2
      handle.position.set(-0.43, 0.21, 0)
      pot.add(handle)
    }
    else {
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
    const [rimRadius, rimY, rimTube] = shape.rim
    const rim = new THREE.Mesh(new THREE.TorusGeometry(rimRadius, rimTube, 8, 64), bodyMaterial)
    rim.rotation.x = Math.PI / 2
    rim.position.y = rimY
    pot.add(rim)
    kitchen.add(pot)
  }
  const tray = addBox(0.82, 0.035, 0.42, wood, -1.35, 0.923, 0.3)
  tray.rotation.y = 0.035
  SOLID_IDS.filter(id => !isMarketFood(id)).forEach((id, index) => {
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
  const touchDevice = window.matchMedia('(pointer: coarse)').matches
  const surfaceSamples = Math.min(renderer.capabilities.getMaxAnisotropy(), touchDevice ? 4 : 8)
  let renderQuality = 1
  let slowSeconds = 0
  let fastSeconds = 0
  renderer.setPixelRatio(renderPixelRatio(canvas.clientWidth, canvas.clientHeight, window.devicePixelRatio, touchDevice))
  renderer.outputColorSpace = THREE.SRGBColorSpace
  renderer.toneMapping = THREE.ACESFilmicToneMapping
  renderer.toneMappingExposure = 2.18
  renderer.shadowMap.enabled = true
  renderer.shadowMap.type = THREE.PCFShadowMap
  canvas.style.touchAction = 'none'
  const scene = new THREE.Scene()
  const surround = createRoomSurround()
  scene.add(surround)
  scene.background = new THREE.Color('#88bfed')
  scene.fog = new THREE.Fog('#c4daea', 13, 36)
  const lighting = lightKitchen(scene, renderer, touchDevice)
  const camera = new THREE.PerspectiveCamera(55, 1, 0.04, 35)
  camera.rotation.order = 'YXZ'
  scene.add(camera)
  let kitchen: THREE.Object3D
  try {
    const gltf = await new GLTFLoader().loadAsync('/models/kitchen.glb')
    kitchen = gltf.scene
    filterRoomTextures(kitchen, surfaceSamples)
    enableShadows(kitchen)
    scene.add(kitchen)
  }
  catch {
    kitchen = createFallbackKitchen(scene)
  }
  const releaseLights = await lighting
  ageCookware(kitchen)
  kitchen.traverse((object) => {
    if (object.name.includes('炉火外焰') || object.name.includes('金色火心'))
      object.visible = false
    if (object instanceof THREE.Mesh && object.name.includes('暗红炭火')) {
      const materials = Array.isArray(object.material)
        ? object.material
        : [object.material]
      materials.forEach((material) => {
        if (material instanceof THREE.MeshStandardMaterial)
          material.emissiveIntensity = 0.28
      })
    }
  })
  const marketSources = new Map<MarketFoodId, THREE.Object3D>()
  const retiredMarketSources: THREE.Object3D[] = []
  const hearthBounce = new THREE.Vector2()
  let interiorRoot: THREE.Group | null = null
  let updateCandles: ((seconds: number) => void) | undefined
  const placements: Partial<Record<IngredientId, [number, number, number]>> = {
    egg: [-1.46, 0.904, -0.4],
    mushroom: [-1.08, 0.904, -0.63],
    tomato: [1.26, 0.944, -0.32],
    greens: [1.78, 0.944, -0.28],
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

  const steamTexture = createSteamTexture()
  const pots: Record<PotId, PotGraphics> = {
    wok: createPotGraphics('wok', scene, steamTexture, kitchen.getObjectByName('pot_wok')),
    stockpot: createPotGraphics('stockpot', scene, steamTexture, kitchen.getObjectByName('pot_stockpot')),
  }
  for (const id of POT_IDS)
    pots[id].fire.align(kitchen, false)
  for (const [index, id] of marketFoodIds.entries()) {
    const pick = new THREE.Group()
    pick.name = `pick_${id}`
    pick.position.set(index < 3
      ? -2.75 + index * 0.46
      : 1.78 + (index - 3) * 0.46, 0.906, 0.34)
    const dishProfile = [
      new THREE.Vector2(0, 0),
      new THREE.Vector2(0.11, 0),
      new THREE.Vector2(0.15, 0.017),
      new THREE.Vector2(0.151, 0.024),
      new THREE.Vector2(0.137, 0.027),
      new THREE.Vector2(0.1, 0.012),
      new THREE.Vector2(0, 0.012),
    ]
    const dish = new THREE.Mesh(new THREE.LatheGeometry(dishProfile, 30), new THREE.MeshStandardMaterial({ color: '#d6bc90', roughness: 0.64 }))
    dish.name = `tray_${id}`
    pick.add(dish)
    const food = new THREE.Group()
    food.name = `food_${id}`
    food.position.y = 0.015
    food.add(createMarketWhole(id))
    pick.add(food)
    enableShadows(pick)
    kitchen.add(pick)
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
    const model = kitchen.getObjectByName(`pot_${id}`)
    if (model) {
      model.userData.pot = id
      hitTargets.push(model)
    }
    const [rimRadius, rimY, rimTube] = COOKWARE[id].rim
    const bottomY = COOKWARE[id].outer[0][1]
    const topY = rimY + rimTube + 0.02
    const hit = new THREE.Mesh(
      new THREE.CylinderGeometry(rimRadius + rimTube, rimRadius + rimTube, topY - bottomY, 36),
      new THREE.MeshBasicMaterial({ visible: false }),
    )
    hit.position.copy(pots[id].position)
    hit.position.y += (bottomY + topY) / 2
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
  const yawLimit = LOOK_LIMITS.yaw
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
    if (isMarketFood(id)) {
      const whole = createMarketWhole(id, marketSources.get(id))
      whole.scale.multiplyScalar(0.82)
      whole.position.y = 0.015
      content.add(whole)
    }
    else if (template && SOLID_IDS.includes(id)) {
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

  let hoverTarget: KitchenTarget | null = null
  let pointerKind = touchDevice ? 'touch' : 'mouse'
  let mousePresent = false
  const mousePosition = new THREE.Vector2()
  const pourHint = document.getElementById('pour-hint')

  /** 将命中目标交给原生鼠标样式，触摸时清除鼠标状态。 */
  function paintCursor(carried: IngredientId | null | undefined = lastHeld): void {
    const action = drag && drag.distance > 7
      ? 'drag'
      : hoverTarget?.ingredient
        ? 'pick'
        : hoverTarget?.pot
          ? carried ? 'pour' : 'pot'
          : 'look'
    if (pointerKind === 'touch') {
      delete canvas.dataset.cursor
    }
    else if (canvas.dataset.cursor !== action) {
      canvas.dataset.cursor = action
    }
    if (pourHint) {
      pourHint.hidden = pointerKind === 'touch' || action !== 'pour' || !mousePresent || Boolean(drag)
      if (!pourHint.hidden) {
        const label = hoverTarget?.pot === 'wok'
          ? '放入炒锅'
          : '放入汤锅'
        if (pourHint.textContent !== label)
          pourHint.textContent = label
        pourHint.style.transform = `translate(${Math.min(mousePosition.x + 15, window.innerWidth - 89)}px, ${Math.min(mousePosition.y + 20, window.innerHeight - 31)}px)`
      }
    }
  }

  let viewportWidth = 0
  let viewportHeight = 0

  /** 解除捕获并停止丢失触点留下的转头动作。 */
  function cancelDrag(): void {
    const previous = drag
    drag = null
    if (previous) {
      targetYaw = yaw
      targetPitch = pitchOffset
      if (canvas.hasPointerCapture(previous.id))
        canvas.releasePointerCapture(previous.id)
    }
    paintCursor()
  }

  /** 平滑回中，取消盛盘时的临时观察方向。 */
  const resetLook = () => {
    cancelDrag()
    targetYaw = 0
    targetPitch = 0
    servingLook = 0
    needsRender = true
  }

  /** 更新画布分辨率，界面文字和 SVG 不受这个比例影响。 */
  const refreshPixelRatio = () => {
    const ratio = renderPixelRatio(viewportWidth, viewportHeight, window.devicePixelRatio, touchDevice, renderQuality)
    if (Math.abs(renderer.getPixelRatio() - ratio) > 0.01)
      renderer.setPixelRatio(ratio)
    canvas.dataset.renderDpr = ratio.toFixed(2)
  }

  /** 更新画布大小，并在竖屏时扩大可见灶台的范围。 */
  const resize = () => {
    needsRender = true
    const width = Math.max(1, canvas.clientWidth)
    const height = Math.max(1, canvas.clientHeight)
    if (width !== viewportWidth || height !== viewportHeight)
      cancelDrag()
    viewportWidth = width
    viewportHeight = height
    refreshPixelRatio()
    basePitch = frameKitchenCamera(camera, width, height)
    const narrow = camera.aspect < 0.8
    holdingPosition.set(narrow ? 0.2 : 0.43, narrow
      ? -0.21
      : -0.14, narrow
      ? -0.66
      : -0.75)
    if (!narrow && height < 450) {
      holdingPosition.set(0.36, height <= 360
        ? -0.015
        : -0.06, -0.85)
    }
    renderer.setSize(width, height, false)
  }
  const resizeObserver = new ResizeObserver(resize)
  resizeObserver.observe(canvas)
  resize()

  /** 仅将没有拖动的短按解释为点击。 */
  const onPointerDown = (event: PointerEvent) => {
    if (drag) {
      if (event.pointerId !== drag.id)
        cancelDrag()
      return
    }
    if (event.button !== 0 || !event.isPrimary)
      return
    servingLook = 0
    pointerKind = event.pointerType
    mousePresent = event.pointerType !== 'touch'
    mousePosition.set(event.clientX, event.clientY)
    targetYaw = yaw
    targetPitch = pitchOffset
    canvas.focus({ preventScroll: true })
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
    paintCursor()
  }
  /** 拖动鼠标或手指时围绕固定观察点转头。 */
  const onPointerMove = (event: PointerEvent) => {
    pointerKind = event.pointerType
    if (event.pointerType !== 'touch') {
      mousePresent = true
      mousePosition.set(event.clientX, event.clientY)
    }
    if (!drag) {
      hoverTarget = event.pointerType === 'touch'
        ? null
        : hitTarget(event.clientX, event.clientY)
      paintCursor()
      return
    }
    if (drag.id !== event.pointerId)
      return
    const dx = event.clientX - drag.lastX
    const dy = event.clientY - drag.lastY
    drag.distance += Math.hypot(dx, dy)
    if (drag.distance > 7) {
      const sensitivity = lookSensitivity(camera, viewportWidth, viewportHeight)
      const next = constrainLook(targetYaw - dx * sensitivity.x, targetPitch - dy * sensitivity.y)
      targetYaw = next.yaw
      targetPitch = next.pitch
      needsRender = true
      paintCursor()
    }
    drag.lastX = event.clientX
    drag.lastY = event.clientY
  }
  /** 沿父节点查找食材或锅具名称，允许点击模型的任意组成部分。 */
  function hitTarget(x: number, y: number): KitchenTarget | null {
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
          return { pot: object.userData.pot as PotId }
        }
        if (object.userData.ingredient) {
          return { ingredient: object.userData.ingredient as IngredientId }
        }
        object = object.parent
      }
    }
    return null
  }
  const onPointerUp = (event: PointerEvent) => {
    if (!drag || drag.id !== event.pointerId)
      return
    const isTap = drag.distance < 8 && Math.hypot(event.clientX - drag.x, event.clientY - drag.y) < 8 && performance.now() - drag.time < 650
    drag = null
    if (canvas.hasPointerCapture(event.pointerId))
      canvas.releasePointerCapture(event.pointerId)
    const target = isTap || event.pointerType !== 'touch'
      ? hitTarget(event.clientX, event.clientY)
      : null
    hoverTarget = event.pointerType === 'touch'
      ? null
      : target
    paintCursor()
    if (isTap && target?.pot)
      handlers.onPot(target.pot)
    else if (isTap && target?.ingredient)
      handlers.onIngredient(target.ingredient)
  }
  const onPointerCancel = (event: PointerEvent) => {
    if (!drag || drag.id === event.pointerId)
      cancelDrag()
  }
  const onPointerLeave = () => {
    if (!drag) {
      mousePresent = false
      hoverTarget = null
      paintCursor()
    }
  }
  const onWindowBlur = () => {
    mousePresent = false
    cancelDrag()
  }
  const onVisibilityChange = () => {
    if (document.hidden)
      cancelDrag()
  }
  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key === 'Home') {
      event.preventDefault()
      resetLook()
    }
  }
  canvas.tabIndex = 0
  canvas.style.removeProperty('cursor')
  paintCursor()
  canvas.addEventListener('pointerdown', onPointerDown)
  canvas.addEventListener('pointermove', onPointerMove)
  canvas.addEventListener('pointerup', onPointerUp)
  canvas.addEventListener('pointercancel', onPointerCancel)
  canvas.addEventListener('pointerleave', onPointerLeave)
  canvas.addEventListener('lostpointercapture', onPointerCancel)
  canvas.addEventListener('keydown', onKeyDown)
  window.addEventListener('blur', onWindowBlur)
  document.addEventListener('visibilitychange', onVisibilityChange)

  return {
    resetLook,
    update(view, selected, held, dt) {
      if (disposed)
        return
      dt = Math.min(Math.max(dt, 0), 0.08)
      if (dt === 0 && !needsRender && selected === lastSelected && held === lastHeld)
        return
      if (drag && !canvas.hasPointerCapture(drag.id))
        cancelDrag()
      elapsed += dt
      updateCandles?.(elapsed)
      if (dt > 0 && elapsed > 4) {
        if (dt > 0.028) {
          slowSeconds += dt
          fastSeconds = 0
        }
        else {
          slowSeconds = Math.max(0, slowSeconds - dt * 1.5)
          fastSeconds += dt
        }
        if (slowSeconds > 1.5 && renderQuality > 0.5) {
          renderQuality = Math.max(0.5, renderQuality * 0.85)
          slowSeconds = 0
          refreshPixelRatio()
        }
        else if (fastSeconds > 12 && renderQuality < 1) {
          renderQuality = Math.min(1, renderQuality + 0.08)
          fastSeconds = 0
          refreshPixelRatio()
        }
      }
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
        const liquid = pot.broth.mesh
        const key = JSON.stringify(state.contents)
        if (key !== pot.contentKey) {
          pot.contentKey = key
          rebuildFood(pot, state.contents, marketSources)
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
          signatureInPot.root.position.y = STIR_FRY_DISH_Y + (pot.stirring > 0
            ? Math.abs(Math.sin(elapsed * 13)) * 0.018
            : 0)
          signatureInPot.root.rotation.y = pot.stirAngle
          setDishScorch(signatureInPot, state.scorch)
        }
        liquid.visible = water > 0.02 || oil > 0
        const shape = COOKWARE[id]
        const oilY = shape.inner[0][1] + 0.009
        const brothY = shape.liquidY + Math.min(water, 3) * 0.008
        liquid.position.y = THREE.MathUtils.lerp(oilY, brothY, THREE.MathUtils.smoothstep(water, 0.02, 0.42))
        const liquidRadius = potInteriorRadius(id, liquid.position.y) - 0.002
        liquid.scale.set(liquidRadius, liquidRadius, 1)
        pot.food.position.y = id === 'stockpot' && water > 0.08
          ? liquid.position.y - 0.003
          : pot.foodHeight
        if (id === 'stockpot' && soupInPot) {
          soupInPot.root.visible = soupVisible
          soupInPot.root.position.y = liquid.position.y - 0.017 + Math.sin(elapsed * 2.1) * 0.002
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
        if (pot.paddle.visible) {
          const surfaceY = liquid.visible
            ? liquid.position.y
            : pot.foodHeight + 0.035
          updateCookingToolPose(pot.paddle, id, STIR_DURATION - pot.stirring, surfaceY)
        }
        if (liquid.visible)
          pot.broth.update(state, elapsed, dt, liquidRadius, pot.paddle.visible ? pot.paddle.position : undefined)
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
        pot.fire.update(state.heat, elapsed, dt)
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
        const bubbles = state.boiling
          ? 12
          : Math.floor(5 * THREE.MathUtils.smoothstep(state.temperature, 82, 100))
        pot.bubbles.forEach((bubble, index) => {
          const pace = state.boiling
            ? 1.26
            : 0.63
          const phase = (elapsed * (pace + (index % 3) * 0.07) + index * 0.618) % 1
          bubble.visible = index < bubbles && water > 0.08 && phase < 0.72
          if (!bubble.visible)
            return
          const life = Math.sin(phase / 0.72 * Math.PI)
          const angle = index * 2.399 + Math.floor(elapsed * pace + index * 0.618) * 0.47
          const radius = liquidRadius * (0.2 + (index % 4) * 0.18)
          bubble.position.set(Math.cos(angle) * radius, liquid.position.y + life * 0.002, Math.sin(angle) * radius)
          bubble.scale.setScalar((0.18 + life * 0.72) * (0.8 + 0.12 * (index % 3)))
          bubble.scale.y *= 0.43
        })
      }
      hearthBounce.set(pots.wok.fire.reflectedLight, pots.stockpot.fire.reflectedLight)
      for (let i = falling.length - 1; i >= 0; i--) {
        const item = falling[i]
        item.age += dt
        item.object.visible = item.age >= 0
        if (item.age < 0)
          continue
        const t = Math.min(item.age / item.duration, 1)
        const entry = THREE.MathUtils.smoothstep(t, 0, 0.64)
        const drop = THREE.MathUtils.smoothstep(t, 0.64, 1)
        const entryY = Math.max(item.start.y + 0.065, pots[item.pot].position.y + COOKWARE[item.pot].rim[1] + 0.09)
        item.object.position.lerpVectors(item.start, item.end, entry)
        item.object.position.y = THREE.MathUtils.lerp(THREE.MathUtils.lerp(item.start.y, entryY, entry), item.end.y, drop)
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
      if (mousePresent && !drag && (Math.abs(yaw - targetYaw) + Math.abs(pitchOffset - targetPitch) > 0.001)) {
        camera.updateMatrixWorld()
        hoverTarget = hitTarget(mousePosition.x, mousePosition.y)
      }
      paintCursor(held)
      canvas.dataset.lookYaw = THREE.MathUtils.radToDeg(yaw).toFixed(2)
      canvas.dataset.lookPitch = THREE.MathUtils.radToDeg(pitchOffset).toFixed(2)
      canvas.dataset.lookHorizontalFov = THREE.MathUtils.radToDeg(2 * Math.atan(Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)) * camera.aspect)).toFixed(2)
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
        const style = potatoCutStyle(potId, pot.ingredients)
        const object = createFood(id, i, marketSources, style)
        const start = pourStart.clone().add(new THREE.Vector3((random() - 0.5) * 0.08, 0.06 + random() * 0.04, (random() - 0.5) * 0.06))
        const liquid = pot.broth.mesh
        const landingY = liquid.visible ? liquid.position.y : pot.foodHeight
        const end = pot.position.clone().add(new THREE.Vector3((random() - 0.5) * pot.radius, landingY + 0.02, (random() - 0.5) * pot.radius))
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
      pots[potId].stirring = STIR_DURATION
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
        const style = potatoCutStyle(potId, pot.ingredients)
        const item = createFood(ids[i % ids.length] ?? 'egg', i, marketSources, style)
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
      targetPitch = THREE.MathUtils.clamp(Math.atan2(dishDirection.y, Math.hypot(dishDirection.x, dishDirection.z)) - basePitch - 0.04, -LOOK_LIMITS.down, LOOK_LIMITS.up)
      servingLook = 3.6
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
      if (isMarketFood(id)) {
        const previous = marketSources.get(id)
        if (previous)
          retiredMarketSources.push(previous)
        marketSources.set(id, gltf.scene)
        const holder = anchor.getObjectByName(`food_${id}`)!
        holder.children.forEach(releaseObject)
        holder.clear()
        holder.add(createMarketWhole(id, gltf.scene))
        ingredientAnchors.set(id, new THREE.Box3().setFromObject(holder).getCenter(new THREE.Vector3()))
        for (const pot of Object.values(pots))
          pot.contentKey = ''
        if (shownIngredient === id)
          prepareHolding(id)
        needsRender = true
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
    async useInteriorModel(url) {
      const gltf = await new GLTFLoader().loadAsync(url)
      if (disposed) {
        releaseObject(gltf.scene)
        return
      }
      gltf.scene.name = '房间补充模型'
      filterRoomTextures(gltf.scene, surfaceSamples)
      enableShadows(gltf.scene)
      addBasinWater(gltf.scene)
      if (interiorRoot) {
        interiorRoot.removeFromParent()
        releaseObject(interiorRoot)
      }
      interiorRoot = gltf.scene
      scene.add(gltf.scene)
      updateCandles = lightWallCandles(gltf.scene)
      const range = gltf.scene.getObjectByName('range_masonry')
      const replacesRange = Boolean(range)
      if (range)
        receiveHearthBounce(range, hearthBounce)
      for (const id of POT_IDS)
        pots[id].fire.align(kitchen, replacesRange)
      for (const part of kitchen.getObjectByName('stove_hearth')?.children ?? []) {
        if (part instanceof THREE.Mesh && /风化砂岩|炉膛受烟熏的石块|烧旧红砖|深色石缝/.test(part.name))
          part.visible = !replacesRange
      }
      surround.visible = false
      needsRender = true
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
      signatureInPot = createDishGraphics(signatureSource, 0.42, 0.14, '#ffd18a')
      signatureInPot.root.position.y = STIR_FRY_DISH_Y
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
      canvas.removeEventListener('pointerleave', onPointerLeave)
      canvas.removeEventListener('lostpointercapture', onPointerCancel)
      canvas.removeEventListener('keydown', onKeyDown)
      window.removeEventListener('blur', onWindowBlur)
      document.removeEventListener('visibilitychange', onVisibilityChange)
      releaseObject(scene)
      toolModels.forEach(releaseObject)
      marketSources.forEach(releaseObject)
      retiredMarketSources.forEach(releaseObject)
      if (signatureSource)
        releaseObject(signatureSource)
      if (soupSource)
        releaseObject(soupSource)
      steamTexture.dispose()
      releaseLights()
      renderer.dispose()
    },
  }
}
