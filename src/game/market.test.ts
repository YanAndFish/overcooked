import type { IngredientId, PotId } from '../shared'
import { describe, expect, it } from 'vitest'
import { ingredientNames, marketFoodIds } from '../shared'
import { addIngredient, advance, createKitchen, recipes, serve, setHeat, stir } from './index'

/** 一批投料和随后的受热时间。 */
interface CookingStage {
  /** 这一步按顺序加入的食材，重复编号表示多份。 */
  ingredients: IngredientId[]
  /** 加料后按中火烹饪的秒数。 */
  seconds: number
}

/** 按食谱文字实际操作的一道新菜。 */
interface RecipeCase {
  /** 固定的食谱编号。 */
  id: string
  /** 盛出时显示的中文名称。 */
  name: string
  /** 食谱使用的锅。 */
  pot: PotId
  /** 按份数和先后顺序安排的投料。 */
  stages: CookingStage[]
  /** 这道菜区别于其他菜的风味描述。 */
  flavor: string
}

const newRecipes: RecipeCase[] = [
  {
    id: 'pepper-potatoes',
    name: '青椒土豆丝',
    pot: 'wok',
    flavor: '土豆丝熟透而爽脆',
    stages: [
      {
        ingredients: ['oil'],
        seconds: 4,
      },
      {
        ingredients: ['garlic', 'potato'],
        seconds: 10,
      },
      {
        ingredients: ['bell-pepper', 'salt'],
        seconds: 10,
      },
    ],
  },
  {
    id: 'three-delights',
    name: '地三鲜',
    pot: 'wok',
    flavor: '土豆绵软、茄子软糯',
    stages: [
      {
        ingredients: ['oil', 'oil'],
        seconds: 4,
      },
      {
        ingredients: ['potato'],
        seconds: 6,
      },
      {
        ingredients: ['eggplant', 'garlic'],
        seconds: 10,
      },
      {
        ingredients: ['bell-pepper', 'soy'],
        seconds: 8,
      },
    ],
  },
  {
    id: 'garlic-eggplant',
    name: '蒜香茄子',
    pot: 'wok',
    flavor: '蒜香裹住了细嫩的茄子',
    stages: [
      {
        ingredients: ['oil'],
        seconds: 4,
      },
      {
        ingredients: ['garlic', 'eggplant'],
        seconds: 12,
      },
      {
        ingredients: ['soy'],
        seconds: 8,
      },
    ],
  },
  {
    id: 'pepper-eggs',
    name: '青椒炒蛋',
    pot: 'wok',
    flavor: '鸡蛋软嫩',
    stages: [
      {
        ingredients: ['oil'],
        seconds: 4,
      },
      {
        ingredients: ['egg'],
        seconds: 3,
      },
      {
        ingredients: ['bell-pepper', 'salt'],
        seconds: 10,
      },
    ],
  },
  {
    id: 'lotus-stir-fry',
    name: '清炒藕片',
    pot: 'wok',
    flavor: '薄藕片熟透而清脆',
    stages: [
      {
        ingredients: ['oil'],
        seconds: 4,
      },
      {
        ingredients: ['garlic', 'lotus-root'],
        seconds: 10,
      },
      {
        ingredients: ['salt'],
        seconds: 8,
      },
    ],
  },
  {
    id: 'corn-lotus-soup',
    name: '玉米莲藕汤',
    pot: 'stockpot',
    flavor: '玉米的清甜融进汤里',
    stages: [
      {
        ingredients: ['water', 'water', 'corn', 'lotus-root'],
        seconds: 14,
      },
      { ingredients: [], seconds: 22 },
      {
        ingredients: ['salt'],
        seconds: 0,
      },
    ],
  },
  {
    id: 'tomato-potato-soup',
    name: '番茄土豆汤',
    pot: 'stockpot',
    flavor: '番茄煮出酸甜',
    stages: [
      {
        ingredients: ['water', 'potato'],
        seconds: 12,
      },
      {
        ingredients: ['tomato', 'salt'],
        seconds: 20,
      },
    ],
  },
  {
    id: 'carrot-corn-soup',
    name: '胡萝卜玉米汤',
    pot: 'stockpot',
    flavor: '胡萝卜软甜',
    stages: [
      {
        ingredients: ['water', 'water', 'carrot', 'corn'],
        seconds: 14,
      },
      { ingredients: [], seconds: 18 },
      {
        ingredients: ['salt'],
        seconds: 0,
      },
    ],
  },
]

/** 在指定锅中逐份投料。 */
function add(kitchen: ReturnType<typeof createKitchen>, pot: PotId, ingredients: IngredientId[]): void {
  for (const ingredient of ingredients)
    addIngredient(kitchen, pot, ingredient)
}

/** 推进实际烹饪，每五秒翻动一次已有食材。 */
function cook(kitchen: ReturnType<typeof createKitchen>, pot: PotId, seconds: number): void {
  let remaining = seconds
  while (remaining > 0) {
    const step = Math.min(5, remaining)
    advance(kitchen, step)
    if (kitchen[pot].portions.length > 0)
      stir(kitchen, pot)
    remaining -= step
  }
}

/** 用指定锅和食材完整煮熟一锅，供配料和锅具的反例检查。 */
function cookIngredients(pot: PotId, ingredients: IngredientId[]): ReturnType<typeof createKitchen> {
  const kitchen = createKitchen()
  add(kitchen, pot, ingredients)
  setHeat(kitchen, pot, 2)
  cook(kitchen, pot, 40)
  expect(kitchen[pot].progress).toBe(1)
  return kitchen
}

describe('菜市食材与食谱编号', () => {
  it('六种菜市食材按固定顺序提供中文名', () => {
    expect(marketFoodIds).toEqual([
      'potato',
      'carrot',
      'bell-pepper',
      'eggplant',
      'lotus-root',
      'corn',
    ])
    expect(marketFoodIds.map(id => ingredientNames[id])).toEqual(['土豆', '胡萝卜', '青椒', '茄子', '莲藕', '玉米'])
  })

  it('旧六道菜保留原编号，八道新菜使用指定编号', () => {
    expect(recipes.slice(0, 6).map(recipe => recipe.id)).toEqual([
      'tomato-eggs',
      'garlic-greens',
      'pan-tofu',
      'tomato-egg-soup',
      'mushroom-tofu-soup',
      'greens-tofu-soup',
    ])
    expect(recipes.slice(6).map(recipe => recipe.id)).toEqual(newRecipes.map(recipe => recipe.id))
  })
})

describe('按份数和步骤实际做八道新菜', () => {
  it.each(newRecipes)('$name 按文字步骤能熟透并命中食谱', ({ id, name, pot, stages, flavor }) => {
    const kitchen = createKitchen()
    setHeat(kitchen, pot, 2)
    for (const stage of stages) {
      add(kitchen, pot, stage.ingredients)
      cook(kitchen, pot, stage.seconds)
    }
    expect(kitchen[pot].progress).toBe(1)
    expect(serve(kitchen, pot)).toMatchObject({
      kind: 'recipe',
      recipeId: id,
      name,
      feedback: expect.stringContaining(flavor),
    })
  })
})

describe('每道新菜的配料与锅具反例', () => {
  it.each(newRecipes)('$name 多加一份香菇时成为自由搭配', ({ id, pot }) => {
    const recipe = recipes.find(recipe => recipe.id === id)!
    const kitchen = cookIngredients(pot, [...recipe.ingredients, 'mushroom'])
    expect(serve(kitchen, pot)).toMatchObject({ kind: 'home' })
  })

  it.each(newRecipes)('$name 少一种主料时不能命中食谱', ({ id, pot }) => {
    const recipe = recipes.find(recipe => recipe.id === id)!
    const omitted = recipe.ingredients.find(ingredient => (marketFoodIds as readonly IngredientId[]).includes(ingredient))!
    const ingredients = recipe.ingredients.filter(ingredient => ingredient !== omitted)
    const kitchen = createKitchen()
    add(kitchen, pot, ingredients)
    setHeat(kitchen, pot, 2)
    cook(kitchen, pot, 40)
    expect(serve(kitchen, pot)).toMatchObject({
      kind: ['garlic-eggplant', 'lotus-stir-fry'].includes(id)
        ? 'fail'
        : 'home',
    })
  })

  it.each(newRecipes)('$name 换一口锅做熟时成为自由搭配', ({ id, pot }) => {
    const otherPot: PotId = pot === 'wok'
      ? 'stockpot'
      : 'wok'
    const recipe = recipes.find(recipe => recipe.id === id)!
    const ingredients: IngredientId[] = recipe.ingredients.filter(ingredient => ingredient !== 'water')
    if (otherPot === 'stockpot')
      ingredients.push('water')
    const kitchen = cookIngredients(otherPot, ingredients)
    expect(serve(kitchen, otherPot)).toMatchObject({ kind: 'home' })
  })

  it.each(marketFoodIds)('最后才加 %s 时需要重新等熟', (ingredient) => {
    const kitchen = cookIngredients('wok', ['oil', 'tomato'])
    addIngredient(kitchen, 'wok', ingredient)
    expect(kitchen.wok.progress).toBe(0)
    expect(serve(kitchen, 'wok')).toMatchObject({ kind: 'fail', name: '还没熟的一锅' })
  })

  it.each(['garlic-greens', 'garlic-eggplant'])('%s 没有蒜时成为自由搭配', (id) => {
    const recipe = recipes.find(recipe => recipe.id === id)!
    const kitchen = cookIngredients('wok', recipe.ingredients.filter(ingredient => ingredient !== 'garlic'))
    expect(serve(kitchen, 'wok')).toMatchObject({ kind: 'home' })
  })
})

describe('新食材沿用自由搭配和失败规则', () => {
  it('多放土豆和调整蒜的顺序仍能做出青椒土豆丝', () => {
    const kitchen = cookIngredients('wok', [
      'oil',
      'potato',
      'potato',
      'bell-pepper',
      'garlic',
      'salt',
    ])
    expect(serve(kitchen, 'wok')).toMatchObject({ kind: 'recipe', recipeId: 'pepper-potatoes' })
  })

  it('只用土豆和青椒也能做清淡的青椒土豆丝', () => {
    const kitchen = cookIngredients('wok', ['potato', 'bell-pepper'])
    const result = serve(kitchen, 'wok')
    expect(result).toMatchObject({ kind: 'recipe', recipeId: 'pepper-potatoes' })
    expect(result?.feedback).toContain('先温油')
    expect(result?.feedback).toContain('调味清淡')
  })

  it('土豆胡萝卜玉米一起炒熟会成为家常小炒', () => {
    const kitchen = cookIngredients('wok', [
      'oil',
      'potato',
      'carrot',
      'corn',
      'salt',
    ])
    expect(serve(kitchen, 'wok')).toMatchObject({ kind: 'home', name: '随心家常小炒' })
  })

  it('青椒土豆丝加一份水会成为家常烩菜', () => {
    const kitchen = cookIngredients('wok', [
      'water',
      'potato',
      'bell-pepper',
      'salt',
    ])
    expect(serve(kitchen, 'wok')).toMatchObject({ kind: 'home', name: '暖暖家常烩菜' })
  })

  it('青椒土豆丝放四份盐会过咸', () => {
    const kitchen = cookIngredients('wok', [
      'oil',
      'potato',
      'bell-pepper',
      'salt',
      'salt',
      'salt',
      'salt',
    ])
    expect(serve(kitchen, 'wok')).toMatchObject({ kind: 'fail', name: '过咸的家常菜' })
  })

  it('玉米莲藕汤不加水时会说明缺水', () => {
    const kitchen = cookIngredients('stockpot', ['corn', 'lotus-root', 'salt'])
    expect(serve(kitchen, 'stockpot')).toMatchObject({ kind: 'fail', name: '缺水的汤' })
  })

  it('玉米莲藕汤长时间大火煮沸会烧干', () => {
    const kitchen = createKitchen()
    add(kitchen, 'stockpot', ['water', 'corn', 'lotus-root'])
    setHeat(kitchen, 'stockpot', 3)
    advance(kitchen, 100)
    expect(serve(kitchen, 'stockpot')).toMatchObject({ kind: 'fail', name: '烧干的一锅' })
  })

  it('茄子大火久放且不翻动会烧焦', () => {
    const kitchen = createKitchen()
    add(kitchen, 'wok', ['oil', 'garlic', 'eggplant', 'soy'])
    setHeat(kitchen, 'wok', 3)
    advance(kitchen, 55)
    expect(serve(kitchen, 'wok')).toMatchObject({ kind: 'fail', name: '烧焦的家常菜' })
  })
})
