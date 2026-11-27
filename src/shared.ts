/** 两口锅各自使用独立的火力和食材。 */
export type PotId = 'wok' | 'stockpot'

/** 0 表示关火，1 到 3 分别表示小火、中火和大火。 */
export type Heat = 0 | 1 | 2 | 3

/** 菜市提供的六种蔬菜，顺序用于食材篮展示。 */
export const marketFoodIds = [
  'potato',
  'carrot',
  'bell-pepper',
  'eggplant',
  'lotus-root',
  'corn',
] as const

/** 菜市蔬菜的编号。 */
export type MarketFoodId = typeof marketFoodIds[number]

/** 料碟和调味瓶使用的食材编号。 */
export type IngredientId = 'tomato' | 'egg' | 'greens' | 'mushroom' | 'tofu' | 'garlic' | 'oil' | 'salt' | 'soy' | 'pepper' | 'water' | MarketFoodId

/** 灶台、食谱和出锅记录共用的中文名称。 */
export const ingredientNames: Record<IngredientId, string> = {
  'tomato': '番茄',
  'egg': '鸡蛋',
  'greens': '青菜',
  'mushroom': '香菇',
  'tofu': '豆腐',
  'garlic': '蒜',
  'oil': '食用油',
  'salt': '盐',
  'soy': '生抽',
  'pepper': '白胡椒',
  'water': '清水',
  'potato': '土豆',
  'carrot': '胡萝卜',
  'bell-pepper': '青椒',
  'eggplant': '茄子',
  'lotus-root': '莲藕',
  'corn': '玉米',
}

/** 一口锅在画面中呈现的烹饪状态。 */
export interface PotView {
  /** 这口锅的编号。 */
  id: PotId
  /** 当前火力。 */
  heat: Heat
  /** 锅内温度，单位为摄氏度。 */
  temperature: number
  /** 锅内剩余的水量，以一份投料为单位。 */
  water: number
  /** 实际投入的份数，缺少的键表示尚未加入。 */
  contents: Partial<Record<IngredientId, number>>
  /** 食材从生到熟的进度，取值为 0 到 1。 */
  progress: number
  /** 锅底从正常到焦黑的程度，取值为 0 到 1。 */
  scorch: number
  /** 汤水是否正在沸腾。 */
  boiling: boolean
  /** 玩家可观察到的火候或食材变化。 */
  cue: string
}

/** 同一灶台的两口锅。 */
export type KitchenView = Record<PotId, PotView>

/** 盛出一道菜后显示的结果。 */
export interface DishResult {
  /** 命中食谱、自由搭配和失败分别使用这三种结果。 */
  kind: 'recipe' | 'home' | 'fail'
  /** 盘中菜品的名称。 */
  name: string
  /** 本次做法带来的风味或者失败原因。 */
  feedback: string
  /** 命中的食谱编号，自由搭配或失败时省略。 */
  recipeId?: string
}

/** 一本食谱中的一道菜。 */
export interface Recipe {
  /** 记录到本机食谱的编号。 */
  id: string
  /** 菜品的中文名称。 */
  name: string
  /** 适合这道菜的锅。 */
  pot: PotId
  /** 需要备好的食材和调料。 */
  ingredients: IngredientId[]
  /** 在灶前可逐步查看的做法。 */
  steps: string[]
}
