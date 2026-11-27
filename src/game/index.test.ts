import type { IngredientId, PotId } from '../shared'
import { describe, expect, it } from 'vitest'
import { addIngredient, advance, createHearthKitchen, createKitchen, emptyPot, recipes, serve, setHeat, stir } from './index'

/** 按顺序加入食材，方便测试真实的灶前操作。 */
function add(kitchen: ReturnType<typeof createKitchen>, pot: PotId, ingredients: IngredientId[]): void {
  for (const ingredient of ingredients)
    addIngredient(kitchen, pot, ingredient)
}

describe('进入柴火厨房', () => {
  it('接手双灶时可以分别盛出番茄炒蛋和香菇豆腐汤', () => {
    const kitchen = createHearthKitchen()
    expect(serve(kitchen, 'wok')?.recipeId).toBe('tomato-eggs')
    expect(serve(kitchen, 'stockpot')?.recipeId).toBe('mushroom-tofu-soup')
  })

  it('两道开场菜用小火保温十分钟后仍能盛出', () => {
    const kitchen = createHearthKitchen()
    advance(kitchen, 600)
    expect(serve(kitchen, 'wok')?.kind).toBe('recipe')
    expect(serve(kitchen, 'stockpot')?.kind).toBe('recipe')
  })
})

describe('六道家常菜', () => {
  it('先炒鸡蛋再加番茄，十九秒可以盛出番茄炒蛋', () => {
    const kitchen = createKitchen()
    setHeat(kitchen, 'wok', 2)
    add(kitchen, 'wok', ['oil'])
    advance(kitchen, 4)
    add(kitchen, 'wok', ['egg'])
    advance(kitchen, 3)
    add(kitchen, 'wok', ['tomato', 'salt'])
    stir(kitchen, 'wok')
    advance(kitchen, 12)

    expect(serve(kitchen, 'wok')).toMatchObject({ kind: 'recipe', name: '番茄炒蛋', recipeId: 'tomato-eggs' })
  })

  it('先下蒜再下青菜，十八秒可以盛出蒜蓉青菜', () => {
    const kitchen = createKitchen()
    setHeat(kitchen, 'wok', 2)
    add(kitchen, 'wok', ['oil'])
    advance(kitchen, 4)
    add(kitchen, 'wok', ['garlic', 'greens', 'salt'])
    stir(kitchen, 'wok')
    advance(kitchen, 14)

    expect(serve(kitchen, 'wok')).toMatchObject({ kind: 'recipe', name: '蒜蓉青菜', recipeId: 'garlic-greens' })
  })

  it('豆腐中途翻面，二十三秒可以盛出香煎豆腐', () => {
    const kitchen = createKitchen()
    setHeat(kitchen, 'wok', 2)
    add(kitchen, 'wok', ['oil'])
    advance(kitchen, 4)
    add(kitchen, 'wok', ['tofu'])
    advance(kitchen, 9)
    stir(kitchen, 'wok')
    add(kitchen, 'wok', ['soy'])
    advance(kitchen, 10)

    expect(serve(kitchen, 'wok')).toMatchObject({ kind: 'recipe', name: '香煎豆腐', recipeId: 'pan-tofu' })
  })

  it('汤热后加入鸡蛋，十九秒可以盛出番茄蛋花汤', () => {
    const kitchen = createKitchen()
    add(kitchen, 'stockpot', ['water', 'tomato'])
    setHeat(kitchen, 'stockpot', 2)
    advance(kitchen, 12)
    add(kitchen, 'stockpot', ['egg', 'salt'])
    stir(kitchen, 'stockpot')
    advance(kitchen, 7)

    expect(serve(kitchen, 'stockpot')).toMatchObject({
      kind: 'recipe',
      name: '番茄蛋花汤',
      recipeId: 'tomato-egg-soup',
      feedback: expect.stringContaining('轻柔的蛋花'),
    })
  })

  it('香菇和豆腐一起煮，二十五秒可以盛出香菇豆腐汤', () => {
    const kitchen = createKitchen()
    add(kitchen, 'stockpot', ['water', 'mushroom', 'tofu'])
    setHeat(kitchen, 'stockpot', 2)
    advance(kitchen, 25)
    add(kitchen, 'stockpot', ['salt', 'pepper'])
    stir(kitchen, 'stockpot')

    expect(serve(kitchen, 'stockpot')).toMatchObject({ kind: 'recipe', name: '香菇豆腐汤', recipeId: 'mushroom-tofu-soup' })
  })

  it('青菜后下锅，二十四秒可以盛出青菜豆腐汤', () => {
    const kitchen = createKitchen()
    add(kitchen, 'stockpot', ['water', 'tofu'])
    setHeat(kitchen, 'stockpot', 2)
    advance(kitchen, 12)
    add(kitchen, 'stockpot', ['greens', 'salt'])
    stir(kitchen, 'stockpot')
    advance(kitchen, 12)

    expect(serve(kitchen, 'stockpot')).toMatchObject({ kind: 'recipe', name: '青菜豆腐汤', recipeId: 'greens-tofu-soup' })
  })

  it('十四道食谱分别提供所用锅具和中文做法', () => {
    expect(recipes).toHaveLength(14)
    expect(new Set(recipes.map(recipe => recipe.id)).size).toBe(14)
    expect(recipes.filter(recipe => recipe.pot === 'wok')).toHaveLength(8)
    expect(recipes.every(recipe => recipe.steps.length >= 3)).toBe(true)
  })
})

describe('自由搭配和投料反馈', () => {
  it('番茄鸡蛋分别放进两种锅，会得到炒菜和汤', () => {
    const kitchen = createKitchen()
    add(kitchen, 'wok', ['oil', 'tomato', 'egg', 'salt'])
    add(kitchen, 'stockpot', ['water', 'tomato', 'egg', 'salt'])
    setHeat(kitchen, 'wok', 2)
    setHeat(kitchen, 'stockpot', 2)
    advance(kitchen, 24)

    expect(serve(kitchen, 'wok')?.name).toBe('番茄炒蛋')
    expect(serve(kitchen, 'stockpot')?.name).toBe('番茄蛋花汤')
  })

  it('熟透的香菇青菜组合会成为家常小炒', () => {
    const kitchen = createKitchen()
    add(kitchen, 'wok', ['oil', 'mushroom', 'greens'])
    setHeat(kitchen, 'wok', 2)
    advance(kitchen, 25)

    expect(serve(kitchen, 'wok')).toMatchObject({ kind: 'home', name: '随心家常小炒' })
  })

  it('冷水下蛋也能煮熟，并说明蛋花细碎的原因', () => {
    const kitchen = createKitchen()
    add(kitchen, 'stockpot', ['water', 'tomato', 'egg'])
    setHeat(kitchen, 'stockpot', 2)
    advance(kitchen, 25)

    expect(serve(kitchen, 'stockpot')).toMatchObject({
      kind: 'recipe',
      feedback: expect.stringContaining('鸡蛋下得早'),
    })
  })

  it('最后才加入的食材需要自己的受热时间', () => {
    const kitchen = createKitchen()
    add(kitchen, 'wok', ['oil', 'tomato'])
    setHeat(kitchen, 'wok', 2)
    advance(kitchen, 25)
    addIngredient(kitchen, 'wok', 'egg')

    expect(kitchen.wok.progress).toBe(0)
    expect(serve(kitchen, 'wok')).toMatchObject({
      kind: 'fail',
      feedback: expect.stringContaining('后下锅'),
    })
  })

  it('搅动会更新锅内的可见提示', () => {
    const kitchen = createKitchen()
    add(kitchen, 'stockpot', ['water', 'tofu'])
    stir(kitchen, 'stockpot')

    expect(kitchen.stockpot.cue).toContain('轻轻搅开')
    expect(kitchen.stockpot.stirCount).toBe(1)
  })

  it('加清水会降低热锅温度并增加当前水量', () => {
    const kitchen = createKitchen()
    setHeat(kitchen, 'stockpot', 3)
    advance(kitchen, 10)
    const hotTemperature = kitchen.stockpot.temperature
    addIngredient(kitchen, 'stockpot', 'water')

    expect(kitchen.stockpot.temperature).toBeLessThan(hotTemperature)
    expect(kitchen.stockpot.water).toBe(1)
    expect(kitchen.stockpot.boiling).toBe(false)
  })
})

describe('具体失败原因', () => {
  it('食材没有受热时盛出会说明还没熟', () => {
    const kitchen = createKitchen()
    add(kitchen, 'wok', ['egg', 'tomato'])

    expect(serve(kitchen, 'wok')).toMatchObject({
      kind: 'fail',
      name: '还没熟的一锅',
      feedback: expect.stringContaining('还没熟透'),
    })
  })

  it('大火久放且没有翻动会烧焦', () => {
    const kitchen = createKitchen()
    add(kitchen, 'wok', ['oil', 'tofu'])
    setHeat(kitchen, 'wok', 3)
    advance(kitchen, 55)

    expect(kitchen.wok.scorch).toBeGreaterThanOrEqual(0.8)
    expect(serve(kitchen, 'wok')).toMatchObject({
      kind: 'fail',
      feedback: expect.stringContaining('锅底烧焦'),
    })
  })

  it('三份盐会让一锅普通分量的菜过咸', () => {
    const kitchen = createKitchen()
    add(kitchen, 'wok', [
      'oil',
      'tomato',
      'egg',
      'salt',
      'salt',
      'salt',
    ])
    setHeat(kitchen, 'wok', 2)
    advance(kitchen, 23)

    expect(serve(kitchen, 'wok')).toMatchObject({ kind: 'fail', name: '过咸的家常菜' })
  })

  it('汤水长时间沸腾后会烧干', () => {
    const kitchen = createKitchen()
    add(kitchen, 'stockpot', ['water', 'tofu', 'greens'])
    setHeat(kitchen, 'stockpot', 3)
    advance(kitchen, 100)

    expect(kitchen.stockpot.water).toBe(0)
    expect(serve(kitchen, 'stockpot')).toMatchObject({
      kind: 'fail',
      feedback: expect.stringContaining('汤水煮干'),
    })
  })

  it('汤锅没加水会说明缺水', () => {
    const kitchen = createKitchen()
    add(kitchen, 'stockpot', ['mushroom', 'tofu'])
    setHeat(kitchen, 'stockpot', 2)
    advance(kitchen, 25)

    expect(serve(kitchen, 'stockpot')).toMatchObject({ kind: 'fail', name: '缺水的汤' })
  })
})

describe('状态隔离和时间推进', () => {
  it('每次创建的厨房和两口锅拥有各自的投料记录', () => {
    const first = createKitchen()
    const second = createKitchen()
    addIngredient(first, 'wok', 'tofu')
    setHeat(first, 'wok', 3)

    expect(first.stockpot.contents).toEqual({})
    expect(second.wok.contents).toEqual({})
    expect(second.wok.heat).toBe(0)
  })

  it('盛出一口锅会清空它，另一口锅保持当前状态', () => {
    const kitchen = createKitchen()
    add(kitchen, 'wok', ['oil', 'tofu'])
    add(kitchen, 'stockpot', ['water', 'mushroom'])
    setHeat(kitchen, 'wok', 2)
    setHeat(kitchen, 'stockpot', 1)
    advance(kitchen, 25)
    const stockpotBefore = structuredClone(kitchen.stockpot)
    const originalWok = kitchen.wok
    const temperatureBefore = kitchen.wok.temperature
    serve(kitchen, 'wok')

    expect(kitchen.wok).toBe(originalWok)
    expect(kitchen.wok.contents).toEqual({})
    expect(kitchen.wok.heat).toBe(2)
    expect(kitchen.wok.temperature).toBe(temperatureBefore)
    expect(kitchen.stockpot).toEqual(stockpotBefore)
    expect(serve(kitchen, 'wok')).toBeNull()
  })

  it('清锅会清除熟度和失败记录', () => {
    const kitchen = createKitchen()
    add(kitchen, 'wok', ['egg'])
    setHeat(kitchen, 'wok', 3)
    advance(kitchen, 55)
    emptyPot(kitchen, 'wok')

    expect(kitchen.wok.progress).toBe(0)
    expect(kitchen.wok.scorch).toBe(0)
    expect(kitchen.wok.portions).toEqual([])
    expect(kitchen.wok.boiledDry).toBe(false)
  })

  it('盛盘后能用同一口热锅做下一份菜', () => {
    const kitchen = createKitchen()
    add(kitchen, 'wok', ['oil', 'tomato', 'egg'])
    setHeat(kitchen, 'wok', 2)
    advance(kitchen, 25)
    expect(serve(kitchen, 'wok')?.name).toBe('番茄炒蛋')

    add(kitchen, 'wok', ['oil', 'tofu', 'soy'])
    stir(kitchen, 'wok')
    advance(kitchen, 16)

    expect(serve(kitchen, 'wok')).toMatchObject({ kind: 'recipe', name: '香煎豆腐' })
  })

  it('一次推进和逐帧推进得到接近的受热结果', () => {
    const once = createKitchen()
    const frames = createKitchen()
    for (const kitchen of [once, frames]) {
      add(kitchen, 'stockpot', ['water', 'tofu', 'mushroom'])
      setHeat(kitchen, 'stockpot', 2)
    }
    advance(once, 24)
    for (let frame = 0; frame < 1440; frame++)
      advance(frames, 1 / 60)

    expect(once.stockpot.temperature).toBeCloseTo(frames.stockpot.temperature, 6)
    expect(once.stockpot.water).toBeCloseTo(frames.stockpot.water, 2)
    expect(once.stockpot.progress).toBeCloseTo(frames.stockpot.progress, 2)
    expect(serve(once, 'stockpot')?.kind).toBe(serve(frames, 'stockpot')?.kind)
  })

  it('无效的推进秒数不会改变厨房状态', () => {
    const kitchen = createKitchen()
    addIngredient(kitchen, 'wok', 'tofu')
    setHeat(kitchen, 'wok', 2)
    const before = structuredClone(kitchen)
    for (const seconds of [
      0,
      -1,
      Number.NaN,
      Number.POSITIVE_INFINITY,
    ])
      advance(kitchen, seconds)

    expect(kitchen).toEqual(before)
  })

  it('关火后锅温逐渐降低', () => {
    const kitchen = createKitchen()
    setHeat(kitchen, 'wok', 3)
    advance(kitchen, 10)
    setHeat(kitchen, 'wok', 0)
    const before = kitchen.wok.temperature
    advance(kitchen, 10)

    expect(kitchen.wok.temperature).toBeLessThan(before)
    expect(kitchen.wok.temperature).toBeGreaterThan(22)
  })
})
