import type { DishResult, Heat, IngredientId, KitchenView, MarketFoodId, PotId, PotView, Recipe } from '../shared'
import { marketFoodIds } from '../shared'

/** 需要记录受热时间的食材。 */
type FoodId = 'tomato' | 'egg' | 'greens' | 'mushroom' | 'tofu' | 'garlic' | MarketFoodId

/** 单次投料的受热记录，用来区分先放和后放的食材。 */
interface Portion {
  /** 本次加入的食材。 */
  id: FoodId
  /** 折算到合适火候下的受热秒数。 */
  cooked: number
  /** 投料时水温是否足以形成蛋花。 */
  addedToHotWater: boolean
}

/** 一口锅的完整状态，包含画面状态和烹饪记录。 */
export interface CookingPot extends PotView {
  /** 从本次清锅开始经过的模拟秒数。 */
  elapsed: number
  /** 每次食材投料各自的受热记录。 */
  portions: Portion[]
  /** 最近一次搅动发生的模拟秒数。 */
  lastStirredAt: number
  /** 本次烹饪中搅动的次数。 */
  stirCount: number
  /** 第一份食材下锅前是否已经加油。 */
  oilBeforeFood: boolean
  /** 本次烹饪是否曾加入足以煮汤的水。 */
  hadWater: boolean
  /** 汤水是否曾经被煮干。 */
  boiledDry: boolean
  /** 累计沸腾的模拟秒数。 */
  boilingSeconds: number
}

/** 两口锅独立记录状态，可直接交给厨房画面绘制。 */
export type KitchenState = KitchenView & Record<PotId, CookingPot>

const foods: FoodId[] = [
  'tomato',
  'egg',
  'greens',
  'mushroom',
  'tofu',
  'garlic',
  ...marketFoodIds,
]
const mainFoods: FoodId[] = foods.filter(id => id !== 'garlic')
const potIds: PotId[] = ['wok', 'stockpot']
const roomTemperature = 22
const readyThreshold = 0.82

const cookSeconds: Record<PotId, Record<FoodId, number>> = {
  wok: {
    'tomato': 7,
    'egg': 6,
    'greens': 6,
    'mushroom': 11,
    'tofu': 14,
    'garlic': 3,
    'potato': 18,
    'carrot': 14,
    'bell-pepper': 6,
    'eggplant': 18,
    'lotus-root': 14,
    'corn': 14,
  },
  stockpot: {
    'tomato': 8,
    'egg': 5,
    'greens': 6,
    'mushroom': 11,
    'tofu': 11,
    'garlic': 4,
    'potato': 20,
    'carrot': 21,
    'bell-pepper': 8,
    'eggplant': 16,
    'lotus-root': 25,
    'corn': 22,
  },
}

/** 十四道菜使用游戏中的份数和烹饪秒数，食材均按步骤备好。 */
export const recipes: Recipe[] = [
  {
    id: 'tomato-eggs',
    name: '番茄炒蛋',
    pot: 'wok',
    ingredients: ['oil', 'egg', 'tomato', 'salt'],
    steps: ['炒锅开中火，加一份油，温锅约 4 秒。', '下一份鸡蛋，轻轻翻动。约 3 秒后加一份番茄。', '加一份盐，再炒约 12 秒。看到“食材熟透了”就盛盘。'],
  },
  {
    id: 'garlic-greens',
    name: '蒜蓉青菜',
    pot: 'wok',
    ingredients: ['oil', 'garlic', 'greens', 'salt'],
    steps: ['炒锅开中火，加一份油，温锅约 4 秒。', '先下一份蒜，再加一份青菜和一份盐。', '翻动几次，炒约 14 秒。看到“食材熟透了”就盛盘。'],
  },
  {
    id: 'pan-tofu',
    name: '香煎豆腐',
    pot: 'wok',
    ingredients: ['oil', 'tofu', 'soy'],
    steps: ['炒锅开中火，加一份油，温锅约 4 秒。', '放入一份豆腐，先煎约 9 秒再翻面。', '淋一份生抽，再煎约 10 秒。看到“食材熟透了”就盛盘。'],
  },
  {
    id: 'tomato-egg-soup',
    name: '番茄蛋花汤',
    pot: 'stockpot',
    ingredients: ['water', 'tomato', 'egg', 'salt'],
    steps: ['汤锅加入一份水和一份番茄，开中火。', '约 12 秒后汤水煮开，下一份鸡蛋，轻轻搅开。', '加一份盐，再煮约 7 秒。看到“食材熟透了”就盛出。'],
  },
  {
    id: 'mushroom-tofu-soup',
    name: '香菇豆腐汤',
    pot: 'stockpot',
    ingredients: [
      'water',
      'mushroom',
      'tofu',
      'salt',
      'pepper',
    ],
    steps: ['汤锅加入一份水，开中火。', '加入一份香菇和一份豆腐，煮约 25 秒。', '轻轻搅动，加一份盐和一份白胡椒。看到“食材熟透了”就盛出。'],
  },
  {
    id: 'greens-tofu-soup',
    name: '青菜豆腐汤',
    pot: 'stockpot',
    ingredients: ['water', 'tofu', 'greens', 'salt'],
    steps: ['汤锅加入一份水和一份豆腐，开中火。', '约 12 秒后汤水煮开，下一份青菜。', '加一份盐，轻轻搅动，再煮约 12 秒。看到“食材熟透了”就盛出。'],
  },
  {
    id: 'pepper-potatoes',
    name: '青椒土豆丝',
    pot: 'wok',
    ingredients: [
      'oil',
      'garlic',
      'potato',
      'bell-pepper',
      'salt',
    ],
    steps: [
      '备一份土豆丝和一份青椒丝。土豆丝泡洗后沥干，油、蒜和盐各一份。',
      '炒锅开中火，加油温锅约 4 秒。下蒜和土豆丝，翻炒约 10 秒。',
      '加入青椒丝和盐，再炒约 10 秒，每隔几秒翻动一次。',
      '土豆丝断生、青椒熟而有脆感，看到“食材熟透了”就盛盘。',
    ],
  },
  {
    id: 'three-delights',
    name: '地三鲜',
    pot: 'wok',
    ingredients: [
      'oil',
      'potato',
      'eggplant',
      'garlic',
      'bell-pepper',
      'soy',
    ],
    steps: [
      '备土豆块、茄子块、青椒块各一份。油两份，蒜和生抽各一份。',
      '炒锅开中火，加两份油温锅约 4 秒。先下土豆，翻面煎约 6 秒。',
      '加入茄子和蒜，翻炒约 10 秒。再下青椒和生抽，翻炒约 8 秒。',
      '土豆没有硬心，茄子软透，青椒断生。看到“食材熟透了”就盛盘。',
    ],
  },
  {
    id: 'garlic-eggplant',
    name: '蒜香茄子',
    pot: 'wok',
    ingredients: ['oil', 'garlic', 'eggplant', 'soy'],
    steps: [
      '备一份茄子条，油、蒜和生抽各一份。',
      '炒锅开中火，加油温锅约 4 秒。下蒜和茄子，翻炒约 12 秒。',
      '淋入生抽，再炒约 8 秒。每隔几秒翻动，让茄子各面受热。',
      '茄子由紧实变软，茄肉熟透。看到“食材熟透了”就盛盘。',
    ],
  },
  {
    id: 'pepper-eggs',
    name: '青椒炒蛋',
    pot: 'wok',
    ingredients: ['oil', 'egg', 'bell-pepper', 'salt'],
    steps: [
      '备一份蛋液和一份青椒块，油和盐各一份。',
      '炒锅开中火，加油温锅约 4 秒。下蛋液，轻轻翻动约 3 秒。',
      '加入青椒和盐，再翻炒约 10 秒。',
      '蛋液凝固，青椒断生且保留清香。看到“食材熟透了”就盛盘。',
    ],
  },
  {
    id: 'lotus-stir-fry',
    name: '清炒藕片',
    pot: 'wok',
    ingredients: ['oil', 'garlic', 'lotus-root', 'salt'],
    steps: [
      '备一份薄藕片，冲洗后沥干。油、蒜和盐各一份。',
      '炒锅开中火，加油温锅约 4 秒。下蒜和藕片，翻炒约 10 秒。',
      '加盐，再炒约 8 秒，每隔几秒翻动一次。',
      '藕片断生，边缘稍透亮，口感清脆。看到“食材熟透了”就盛盘。',
    ],
  },
  {
    id: 'corn-lotus-soup',
    name: '玉米莲藕汤',
    pot: 'stockpot',
    ingredients: ['water', 'corn', 'lotus-root', 'salt'],
    steps: [
      '备一份玉米段、一份莲藕块和一份盐，清水两份。',
      '汤锅加入两份水、玉米和莲藕，开中火，约 14 秒后汤水煮开。',
      '再煮约 22 秒，中途轻轻搅动。出锅前加盐。',
      '莲藕煮软，玉米熟透，汤里有自然的清甜。看到“食材熟透了”就盛出。',
    ],
  },
  {
    id: 'tomato-potato-soup',
    name: '番茄土豆汤',
    pot: 'stockpot',
    ingredients: ['water', 'potato', 'tomato', 'salt'],
    steps: [
      '备土豆小块和番茄块各一份，清水和盐各一份。',
      '汤锅加入一份水和土豆，开中火，煮约 12 秒。',
      '汤水煮开后加入番茄和盐，再煮约 20 秒，中途轻轻搅动。',
      '土豆熟透、没有硬心，番茄煮出酸甜汤汁。看到“食材熟透了”就盛出。',
    ],
  },
  {
    id: 'carrot-corn-soup',
    name: '胡萝卜玉米汤',
    pot: 'stockpot',
    ingredients: ['water', 'carrot', 'corn', 'salt'],
    steps: [
      '备胡萝卜小块和玉米段各一份，盐一份，清水两份。',
      '汤锅加入两份水、胡萝卜和玉米，开中火，约 14 秒后汤水煮开。',
      '再煮约 18 秒，中途轻轻搅动，出锅前加盐。',
      '胡萝卜软甜，玉米熟透，汤色带淡淡金黄。看到“食材熟透了”就盛出。',
    ],
  },
]

/** 创建一口空锅，可以保留清锅时的火力和锅温。 */
function createPot(id: PotId, heat: Heat = 0, temperature = roomTemperature): CookingPot {
  return {
    id,
    heat,
    temperature,
    water: 0,
    contents: {},
    progress: 0,
    scorch: 0,
    boiling: false,
    cue: '锅里还空着，挑些食材开始吧。',
    elapsed: 0,
    portions: [],
    lastStirredAt: 0,
    stirCount: 0,
    oilBeforeFood: false,
    hadWater: false,
    boiledDry: false,
    boilingSeconds: 0,
  }
}

/** 创建两口空锅，所有可变记录都由各自的锅保存。 */
export function createKitchen(): KitchenState {
  return {
    wok: createPot('wok'),
    stockpot: createPot('stockpot'),
  }
}

/** 备好一锅番茄炒蛋和一锅香菇豆腐汤。玩家接手时两道菜都用小火保温。 */
export function createHearthKitchen(): KitchenState {
  const kitchen = createKitchen()
  addIngredient(kitchen, 'stockpot', 'water')
  addIngredient(kitchen, 'stockpot', 'mushroom')
  addIngredient(kitchen, 'stockpot', 'tofu')
  setHeat(kitchen, 'stockpot', 2)
  advance(kitchen, 8)

  setHeat(kitchen, 'wok', 2)
  addIngredient(kitchen, 'wok', 'oil')
  advance(kitchen, 4)
  addIngredient(kitchen, 'wok', 'egg')
  stir(kitchen, 'wok')
  advance(kitchen, 3)
  addIngredient(kitchen, 'wok', 'tomato')
  addIngredient(kitchen, 'wok', 'salt')
  addIngredient(kitchen, 'stockpot', 'salt')
  addIngredient(kitchen, 'stockpot', 'pepper')
  stir(kitchen, 'stockpot')
  advance(kitchen, 12)
  setHeat(kitchen, 'wok', 1)
  setHeat(kitchen, 'stockpot', 1)
  return kitchen
}

/** 判断食材是否需要记录受热时间。 */
function isFood(id: IngredientId): id is FoodId {
  return foods.includes(id as FoodId)
}

/** 返回主料的投放总份数，蒜和调味料不算主料。 */
function mainFoodCount(pot: CookingPot): number {
  return mainFoods.reduce((total, id) => total + (pot.contents[id] ?? 0), 0)
}

/** 加入一份食材或调味料，并给出刚下锅时的变化。 */
export function addIngredient(kitchen: KitchenState, potId: PotId, id: IngredientId): void {
  const pot = kitchen[potId]
  pot.contents[id] = (pot.contents[id] ?? 0) + 1

  if (id === 'water') {
    const previousWater = pot.water
    pot.water += 1
    pot.hadWater = true
    // 冷水会降低锅温，补水后需要再等汤水升温。
    pot.temperature = (pot.temperature * (previousWater + 0.4) + roomTemperature) / (previousWater + 1.4)
    pot.boiling = false
    pot.cue = '清水入锅了，等水面慢慢冒泡。'
  }
  else if (isFood(id)) {
    if (pot.portions.length === 0)
      pot.oilBeforeFood = (pot.contents.oil ?? 0) > 0

    pot.portions.push({ id, cooked: 0, addedToHotWater: pot.water > 0.15 && pot.temperature >= 92 })
    pot.temperature = Math.max(roomTemperature, pot.temperature - (pot.water > 0.08
      ? 1.5
      : 5))
    pot.cue = id === 'egg' && pot.water > 0.15
      ? pot.temperature >= 90
        ? '鸡蛋遇热凝成细细的蛋花，轻轻搅开就好。'
        : '蛋液散进汤里了，等水煮开后会慢慢凝固。'
      : pot.temperature >= 95
        ? '食材发出轻轻的滋啦声，留意翻动和火候。'
        : '食材已下锅，等锅温升起来。'
  }
  else if (id === 'oil') {
    pot.cue = pot.temperature >= 100
      ? '油在锅底铺开了，可以下食材。'
      : '油在锅底铺开了，温锅后再下食材更香。'
  }
  else {
    pot.cue = '调味料已加入，轻轻搅匀，让味道散开。'
  }

  updateProgress(pot)
}

/** 调整一口锅的火力。锅温随时间变化。 */
export function setHeat(kitchen: KitchenState, potId: PotId, heat: Heat): void {
  const pot = kitchen[potId]
  pot.heat = heat
  pot.cue = heat === 0
    ? '火关好了，热锅还会让食材受热一会儿。'
    : ['小火慢慢加热，适合温柔地煮。', '中火均匀加热，留意食材的变化。', '大火升温很快，记得翻动和留意水量。'][heat - 1]
}

/** 翻动或搅动当前食材，使受热更均匀。 */
export function stir(kitchen: KitchenState, potId: PotId): void {
  const pot = kitchen[potId]
  pot.lastStirredAt = pot.elapsed
  pot.stirCount += 1
  pot.cue = pot.portions.length === 0
    ? '锅里还没有食材，先挑些喜欢的菜吧。'
    : pot.water > 0.15
      ? '轻轻搅开，汤里的食材均匀受热。'
      : '翻个面，食材换一面贴着锅底。'
}

/** 用最晚熟的主料更新进度，后放的食材也需要等熟。 */
function updateProgress(pot: CookingPot): void {
  const mainPortions = pot.portions.filter(portion => portion.id !== 'garlic')
  pot.progress = mainPortions.length === 0
    ? 0
    : Math.min(1, ...mainPortions.map(portion => portion.cooked / cookSeconds[pot.id][portion.id]))
}

/** 根据锅温、熟度和水量描述玩家此刻能看到的变化。 */
function updateCue(pot: CookingPot): void {
  if (pot.boiledDry) {
    pot.cue = '汤水烧干了，锅底开始发出干响。'
  }
  else if (pot.scorch >= 0.8) {
    pot.cue = '闻到明显的焦味了，这锅已经烧焦。'
  }
  else if (pot.scorch >= 0.3) {
    pot.cue = '锅底颜色变深了，快翻动一下、调小火。'
  }
  else if (pot.portions.length === 0) {
    pot.cue = pot.temperature >= 100
      ? '锅已经热了，可以下食材。'
      : '锅里还空着，挑些食材开始吧。'
  }
  else if (pot.id === 'stockpot' && pot.water < 0.2) {
    pot.cue = '汤锅里的水太少，添一份清水再煮吧。'
  }
  else if (pot.progress >= 1) {
    pot.cue = pot.water > 0.15
      ? '食材熟透了，汤香正好，可以盛出了。'
      : '食材熟透了，香气正好，可以盛盘了。'
  }
  else if (pot.water > 0.08) {
    pot.cue = pot.boiling
      ? '汤水咕嘟咕嘟，食材在慢慢煮熟。'
      : pot.temperature >= 70
        ? '水面冒出小泡，汤快煮开了。'
        : '汤在慢慢升温，先等一会儿。'
  }
  else if (pot.temperature >= 190 && pot.elapsed - pot.lastStirredAt > 10) {
    pot.cue = '锅温很高，翻动一下或调到中火会更从容。'
  }
  else {
    pot.cue = pot.temperature >= 95
      ? '食材轻轻滋啦作响，颜色在慢慢变化。'
      : '锅在慢慢升温，食材还需要一点时间。'
  }
}

/** 推进一步受热和蒸发，单步最长 0.1 秒以减少帧率造成的差异。 */
function advancePot(pot: CookingPot, seconds: number): void {
  pot.elapsed += seconds
  const wet = pot.water > 0.02
  const target = pot.heat === 0
    ? roomTemperature
    : wet
      ? [22, 95, 101, 106][pot.heat]
      : [22, 135, 178, 225][pot.heat]
  const rate = pot.heat === 0
    ? 0.045
    : (0.19 + pot.heat * 0.02) / (1 + Math.max(0, pot.water - 1) * 0.12)
  pot.temperature += (target - pot.temperature) * (1 - Math.exp(-rate * seconds))
  if (wet)
    pot.temperature = Math.min(100, pot.temperature)

  pot.boiling = wet && pot.temperature >= 96 && pot.heat > 0
  if (pot.boiling) {
    pot.boilingSeconds += seconds
    pot.water = Math.max(0, pot.water - [0, 0.004, 0.008, 0.014][pot.heat] * seconds)
  }
  if (pot.water <= 0.02) {
    pot.water = 0
    pot.boiling = false
    if (pot.hadWater && pot.boilingSeconds > 1 && pot.portions.length > 0)
      pot.boiledDry = true
  }

  const cookingRate = wet
    ? Math.max(0, Math.min(1, (pot.temperature - 60) / 36))
    : Math.max(0, Math.min(1.65, (pot.temperature - 55) / 95))
  const evenHeating = pot.elapsed - pot.lastStirredAt < 7
    ? 1.08
    : 1
  for (const portion of pot.portions)
    portion.cooked += cookingRate * evenHeating * seconds

  if (!wet && pot.portions.length > 0) {
    const idleSeconds = pot.elapsed - pot.lastStirredAt
    const burnRate = pot.temperature >= 190 && idleSeconds > 10
      ? 0.034
      : pot.temperature >= 155 && idleSeconds > 28
        ? 0.012
        : 0
    pot.scorch = Math.min(1, pot.scorch + burnRate * seconds)
  }
  updateProgress(pot)
}

/** 推进两口锅相同的现实秒数，负数和非有限数值会被忽略。 */
export function advance(kitchen: KitchenState, seconds: number): void {
  if (!Number.isFinite(seconds) || seconds <= 0)
    return

  let remaining = seconds
  while (remaining > 0.000001) {
    const step = Math.min(0.1, remaining)
    for (const potId of potIds)
      advancePot(kitchen[potId], step)
    remaining -= step
  }
  for (const potId of potIds)
    updateCue(kitchen[potId])
}

/** 比较主要食材的种类，份数和常用调味料可自由调整。 */
function sameMainFoods(pot: CookingPot, expected: FoodId[]): boolean {
  const present = mainFoods.filter(id => (pot.contents[id] ?? 0) > 0)
  return present.length === expected.length && expected.every(id => present.includes(id))
}

/** 找到与锅具和主料相符的食谱，多加一种主料会成为自由搭配。 */
function findRecipe(pot: CookingPot): Recipe | undefined {
  if (pot.id === 'wok'
    ? pot.water >= 0.35
    : pot.water < 0.2) {
    return undefined
  }

  return recipes.find((recipe) => {
    const expected = recipe.ingredients.filter((id): id is FoodId => isFood(id) && id !== 'garlic')
    const needsGarlic = recipe.id === 'garlic-greens' || recipe.id === 'garlic-eggplant'
    return recipe.pot === pot.id
      && sameMainFoods(pot, expected)
      && (!needsGarlic || (pot.contents.garlic ?? 0) > 0)
  })
}

/** 新菜按主料说明口感，额外调味由实际投料补充。 */
const recipeFlavors: Record<string, string> = {
  'pepper-potatoes': '土豆丝熟透而爽脆，青椒带来清香，吃得到蔬菜的清甜。',
  'three-delights': '土豆绵软、茄子软糯，青椒的清香衬出三样蔬菜不同的口感。',
  'garlic-eggplant': '茄肉软透，蒜香裹住了细嫩的茄子。',
  'pepper-eggs': '鸡蛋软嫩，青椒断生后有轻轻的脆感，蛋香里透着椒香。',
  'lotus-stir-fry': '薄藕片熟透而清脆，入口有莲藕自然的清甜。',
  'corn-lotus-soup': '玉米的清甜融进汤里，莲藕煮软，汤味温润。',
  'tomato-potato-soup': '番茄煮出酸甜，土豆软绵，汤汁带着淡淡的稠润。',
  'carrot-corn-soup': '胡萝卜软甜，玉米鲜甜，淡金色的汤汁清爽柔和。',
}

/** 描述具体做法带来的口感，顺序不同也能做出一道熟菜。 */
function cookingFeedback(pot: CookingPot, recipe?: Recipe): string {
  const notes: string[] = []
  if (recipe?.id === 'tomato-egg-soup') {
    notes.push(pot.portions.filter(portion => portion.id === 'egg').every(portion => portion.addedToHotWater)
      ? '热汤把蛋液凝成轻柔的蛋花。'
      : '鸡蛋下得早，汤里的蛋花比较细碎。等汤煮开再下蛋，蛋花会更舒展。')
  }
  else if (recipe?.id === 'tomato-eggs') {
    notes.push(pot.portions.find(portion => portion.id === 'egg' || portion.id === 'tomato')?.id === 'egg'
      ? '先下的鸡蛋裹住了番茄的酸甜。'
      : '番茄先煮出汁，鸡蛋吸满了酸甜滋味。')
  }
  else if (recipe?.id === 'garlic-greens') {
    notes.push(pot.portions[0]?.id === 'garlic'
      ? '蒜香先在油里散开，青菜清爽鲜甜。'
      : '青菜熟得清爽，蒜后下，香气更轻。')
  }
  else if (recipe?.id === 'pan-tofu') {
    notes.push(pot.stirCount <= 2
      ? '豆腐安静煎熟，外层带着淡淡的煎香。'
      : '豆腐翻得勤，口感更软嫩。')
  }
  else if (recipe && recipeFlavors[recipe.id]) {
    notes.push(recipeFlavors[recipe.id])
    if (recipe.id === 'garlic-eggplant') {
      notes.push(pot.portions[0]?.id === 'garlic'
        ? '蒜先下锅，香气先在油里散开。'
        : '蒜后下锅，蒜味更清鲜。')
    }
    if ((pot.contents.soy ?? 0) > 0)
      notes.push('生抽添了咸鲜和淡淡酱香。')
  }
  else {
    notes.push(pot.water > 0.15
      ? '食材慢慢煮熟，汤里有自然的鲜味。'
      : '食材熟得正好，是一盘随心搭配的家常味道。')
  }
  if (pot.id === 'wok' && !pot.oilBeforeFood)
    notes.push('先温油再下菜，煎炒的香气会更足。')
  if ((pot.contents.salt ?? 0) + (pot.contents.soy ?? 0) === 0)
    notes.push('调味清淡，吃得到食材本身的味道。')
  if (pot.scorch >= 0.2)
    notes.push('锅底有一点焦香，早点翻动会更柔和。')
  return notes.join('')
}

/** 清空指定的锅，火力和余温保留，锅对象可由画面持续引用。 */
export function emptyPot(kitchen: KitchenState, potId: PotId): void {
  const pot = kitchen[potId]
  Object.assign(pot, createPot(potId, pot.heat, pot.temperature))
}

/** 盛出当前一锅并返回菜品结果，空锅返回 null。 */
export function serve(kitchen: KitchenState, potId: PotId): DishResult | null {
  const pot = kitchen[potId]
  if (Object.keys(pot.contents).length === 0)
    return null

  let result: DishResult
  const seasoning = (pot.contents.salt ?? 0) + (pot.contents.soy ?? 0) * 0.65
  if (pot.boiledDry) {
    result = { kind: 'fail', name: '烧干的一锅', feedback: '汤水煮干了，锅底失去了汤汁。下次留意水量，及时补水或调小火。' }
  }
  else if (pot.scorch >= 0.8) {
    result = { kind: 'fail', name: '烧焦的家常菜', feedback: '锅底烧焦了。下次调到中火，隔一会儿翻动一次，熟透就盛出。' }
  }
  else if (mainFoodCount(pot) === 0) {
    result = {
      kind: 'fail',
      name: pot.water > 0
        ? '一锅清水'
        : '还没下菜的一锅',
      feedback: '锅里还缺主料。加些蔬菜、鸡蛋或豆腐，煮熟后再盛出。',
    }
  }
  else if (pot.id === 'stockpot' && pot.water < 0.2) {
    result = { kind: 'fail', name: '缺水的汤', feedback: '汤锅里的水太少，食材没有煮成汤。下次先加一份清水，再让食材慢慢煮熟。' }
  }
  else if (seasoning > Math.max(2.5, mainFoodCount(pot) * 0.6 + pot.water * 0.3)) {
    result = { kind: 'fail', name: '过咸的家常菜', feedback: '盐和生抽加得太多，味道过咸。一份盐或生抽通常就够了。' }
  }
  else if (pot.progress < readyThreshold) {
    result = { kind: 'fail', name: '还没熟的一锅', feedback: '后下锅的食材还没熟透。用中火再等一会儿，看到熟透提示后盛出。' }
  }
  else {
    const recipe = findRecipe(pot)
    result = recipe
      ? {
          kind: 'recipe',
          name: recipe.name,
          recipeId: recipe.id,
          feedback: cookingFeedback(pot, recipe),
        }
      : {
          kind: 'home',
          name: pot.water >= 0.35
            ? pot.id === 'stockpot'
              ? '随心家常汤'
              : '暖暖家常烩菜'
            : '随心家常小炒',
          feedback: cookingFeedback(pot),
        }
  }

  emptyPot(kitchen, potId)
  return result
}
