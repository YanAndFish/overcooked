import type { KitchenScene } from './scene'
import type { DishResult, Heat, IngredientId, MarketFoodId, PotId, Recipe } from './shared'
import { KitchenAudio } from './audio'
import { addIngredient, advance, createHearthKitchen, emptyPot, recipes, serve, setHeat, stir } from './game'
import { ingredientNames, marketFoodIds } from './shared'
import { fillIcons, showIcon } from './ui/icons'
import './style.css'

/** 获取页面中的必需控件，模板和入口不一致时指出缺少的控件。 */
function element<T extends HTMLElement = HTMLElement>(id: string): T {
  const node = document.getElementById(id)
  if (!node)
    throw new Error(`厨房页面缺少控件 ${id}`)
  return node as T
}

const shelves: Record<'food' | 'seasoning', IngredientId[]> = {
  food: [
    'tomato',
    'egg',
    'greens',
    'mushroom',
    'tofu',
    'garlic',
    ...marketFoodIds,
  ],
  seasoning: [
    'oil',
    'salt',
    'soy',
    'pepper',
    'water',
  ],
}
const potNames: Record<PotId, string> = { wok: '炒锅', stockpot: '汤锅' }
const saveKey = 'window-wok.cookbook.1'
const kitchen = createHearthKitchen()
const canvas = element<HTMLCanvasElement>('world')
const book = element<HTMLDialogElement>('book-dialog')
const pauseMenu = element<HTMLDialogElement>('pause-dialog')
const cue = element('pot-cue')
const cuePaper = cue.parentElement!
const cueHome = cuePaper.parentElement!
const tiles = element('tiles')
const primaryButton = element<HTMLButtonElement>('primary-action')
const stirButton = element<HTMLButtonElement>('stir')
const clearButton = element<HTMLButtonElement>('empty-pot')
const note = element('guide')
const resultCard = element('dish-result')
const resultDialog = element<HTMLDialogElement>('result-dialog')
const resultHome = resultCard.parentElement!
const pantry = element('pantry-panel')
const touchMedia = window.matchMedia('(pointer: coarse), (max-width: 1000px), (max-height: 560px)')
const ingredientJobs = new Map<MarketFoodId, Promise<void>>()
let touchLayout = touchMedia.matches
let pantryOpen = false
let recipeFilter: 'all' | PotId = 'all'
let selected: PotId = 'wok'
let held: IngredientId | null = null
let shelf: keyof typeof shelves = 'food'
let pinned = recipes[0]
let reading = pinned
let step = 0
let folded = true
let openingHearth = true
let sound = true
const mastered = new Set<string>()
let scene: KitchenScene | undefined
let timer: ReturnType<typeof setTimeout> | undefined
let lastTime = 0
let remainder = 0
let hudClock = 0

/** 恢复本机的食谱图章、灶边食谱和声音设置。 */
function loadNotebook(): void {
  try {
    const value: unknown = JSON.parse(localStorage.getItem(saveKey) ?? 'null')
    if (!value || typeof value !== 'object')
      return
    if ('dishes' in value && Array.isArray(value.dishes)) {
      for (const id of value.dishes) {
        if (typeof id === 'string' && recipes.some(r => r.id === id))
          mastered.add(id)
      }
    }
    if ('sound' in value && typeof value.sound === 'boolean')
      sound = value.sound
    if ('pinned' in value)
      pinned = recipes.find(r => r.id === value.pinned) ?? recipes[0]
  }
  catch {
    // 浏览器禁止本机存储时，食谱仅在这次游戏中保存。
  }
}

/** 保存已做出的菜，浏览器存储不可用时照常玩这一局。 */
function saveNotebook(): void {
  try {
    localStorage.setItem(saveKey, JSON.stringify({
      dishes: [...mastered],
      sound,
      pinned: pinned.id,
    }))
  }
  catch {}
}

loadNotebook()
const audio = new KitchenAudio(sound)
fillIcons()

/** 同步抽屉的可访问性，并跟随手机浏览器栏调整可见高度。 */
function renderLayout(): void {
  const height = window.visualViewport?.height ?? window.innerHeight
  touchLayout = touchMedia.matches
  element('kitchen').classList.toggle('touch-layout', touchLayout)
  element('kitchen').classList.toggle('pantry-open', touchLayout && pantryOpen)
  element('kitchen').classList.toggle('short-screen', height < 360 && window.innerWidth > height)
  document.documentElement.style.setProperty('--app-height', `${height}px`)
  pantry.inert = touchLayout && !pantryOpen
  pantry.setAttribute('aria-hidden', String(touchLayout && !pantryOpen))
  element('pantry-toggle').setAttribute('aria-expanded', String(pantryOpen))
  element('pantry-toggle-name').textContent = pantryOpen ? '收起' : '选料'
  const cueParent = touchLayout
    ? element('lower-controls')
    : cueHome
  if (cuePaper.parentElement !== cueParent)
    cueParent.append(cuePaper)
  renderPantryPages()
}

/** 选料时暂停火候，收起抽屉后从当前时刻恢复。 */
function setPantryOpen(open: boolean): void {
  pantryOpen = open
  renderLayout()
  resumeClock()
}

/** 按横向滚动位置更新桌面食材架的页码。 */
function renderPantryPages(): void {
  const width = tiles.clientWidth
  const pages = width > 0
    ? Math.max(1, Math.round(tiles.scrollWidth / width))
    : 1
  const current = width > 0
    ? Math.min(pages, Math.round(tiles.scrollLeft / width) + 1)
    : 1
  element('pantry-page').textContent = `${current}/${pages}`
  element<HTMLButtonElement>('prev-pantry').disabled = current <= 1
  element<HTMLButtonElement>('next-pantry').disabled = current >= pages
}

/** 放回手里的食材，锅内已经加入的份数不受影响。 */
function cancelHeld(): void {
  held = null
  renderControls()
}

/** 短暂显示操作结果，避免在厨房中长期遮挡视野。 */
function notify(message: string): void {
  const toast = element('feedback')
  toast.textContent = message
  toast.hidden = false
  clearTimeout(timer)
  timer = setTimeout(() => {
    toast.hidden = true
  }, 2300)
}

/** 只在内容变化时更新火候文字，避免每一帧重建文字节点。 */
function renderCue(): void {
  const fullMessage = kitchen[selected].cue
  const ready = fullMessage.includes('食材熟透')
  const message = openingHearth
    ? '小火慢炒，香气渐起。'
    : ready ? '食材熟透，可以盛出了。' : fullMessage
  if (cue.textContent !== message)
    cue.textContent = message
  cue.title = fullMessage
  cue.parentElement?.classList.toggle('ready', ready && !openingHearth)
}

/** 更新锅具、火力、份数和当前可执行的出锅操作。 */
function renderControls(): void {
  const pot = kitchen[selected]
  document.querySelectorAll<HTMLButtonElement>('[data-pot]').forEach((button) => {
    button.setAttribute('aria-pressed', String(button.dataset.pot === selected))
  })
  document.querySelectorAll<HTMLButtonElement>('[data-heat]').forEach((button) => {
    button.setAttribute('aria-pressed', String(Number(button.dataset.heat) === pot.heat))
  })
  const empty = Object.keys(pot.contents).length === 0
  stirButton.disabled = empty
  clearButton.disabled = empty
  clearButton.setAttribute('aria-label', `清空${potNames[selected]}`)
  clearButton.title = `清空${potNames[selected]}`
  primaryButton.disabled = !held && empty
  primaryButton.classList.toggle('carrying', Boolean(held))
  element('kitchen').classList.toggle('is-holding', Boolean(held))
  element('held-strip').hidden = !held
  if (held) {
    element<HTMLImageElement>('held-image').src = shelves.food.includes(held)
      ? `/ui/plated-${held}.webp`
      : `/pantry/${held}.webp`
    element('held-label').textContent = `已拿起${ingredientNames[held]} · 点锅下料`
  }
  element('primary-name').textContent = held
    ? `放入${potNames[selected]}`
    : '盛出'
  showIcon(element('primary-icon'), held ? 'deposit' : 'serve')
  element('stir-name').textContent = selected === 'wok'
    ? '翻炒'
    : '搅汤'
  tiles.querySelectorAll<HTMLButtonElement>('[data-item]').forEach((button) => {
    const id = button.dataset.item as IngredientId
    const count = pot.contents[id] ?? 0
    button.setAttribute('aria-pressed', String(id === held))
    const badge = button.querySelector<HTMLElement>('.tile-count')!
    badge.hidden = count === 0
    badge.textContent = `${count}份`
  })
  renderCue()
}

/** 重建当前货架上的料碟，选料后仍可点实体锅下锅。 */
function renderShelf(): void {
  document.querySelectorAll<HTMLButtonElement>('[data-shelf]').forEach((button) => {
    button.setAttribute('aria-pressed', String(button.dataset.shelf === shelf))
  })
  const buttons = shelves[shelf].map((id) => {
    const button = document.createElement('button')
    button.className = shelf === 'food'
      ? 'tile food-tile'
      : 'tile seasoning-tile'
    button.dataset.item = id
    button.setAttribute('aria-label', `拿取${ingredientNames[id]}`)
    button.title = `拿取一份${ingredientNames[id]}`
    const img = document.createElement('img')
    img.src = shelf === 'food'
      ? `/ui/plated-${id}.webp`
      : `/pantry/${id}.webp`
    img.alt = ''
    img.draggable = false
    const label = document.createElement('span')
    label.className = 'tile-label'
    label.textContent = ingredientNames[id]
    const count = document.createElement('small')
    count.className = 'tile-count'
    const caption = document.createElement('span')
    caption.className = 'tile-caption'
    caption.append(label, count)
    button.append(img, caption)
    button.addEventListener('click', () => chooseIngredient(id))
    return button
  })
  element('pantry-hint').textContent = `${buttons.length}种 · 上滑选料`
  tiles.replaceChildren(...buttons)
  tiles.scrollLeft = 0
  tiles.scrollTop = 0
  renderControls()
  requestAnimationFrame(renderPantryPages)
}

/** 拿起一份食材，再次选择同一份即可放回料篮。 */
function chooseIngredient(id: IngredientId): void {
  audio.unlock()
  held = held === id
    ? null
    : id
  if (marketFoodIds.includes(id as MarketFoodId))
    void ensureMarketModel(id as MarketFoodId)
  if (touchLayout)
    setPantryOpen(false)
  const targetShelf = shelves.food.includes(id)
    ? 'food'
    : 'seasoning'
  if (shelf !== targetShelf) {
    shelf = targetShelf
    renderShelf()
  }
  else {
    renderControls()
  }
  if (held) {
    clearTimeout(timer)
    element('feedback').hidden = true
  }
  else if (!touchLayout) {
    notify(`已放回${ingredientNames[id]}`)
  }
}

/** 选中灶台上的锅，手中拿有食材时同时完成投料。 */
function choosePot(id: PotId): void {
  selected = id
  if (held) {
    const food = held
    held = null
    addIngredient(kitchen, id, food)
    scene?.addIngredient(id, food)
    audio.play('add')
    notify(`${ingredientNames[food]}已放入${potNames[id]}`)
  }
  renderControls()
}

/** 显示当前食谱的单步做法。 */
function renderNote(): void {
  note.classList.toggle('folded', folded)
  note.dataset.longTitle = String(pinned.name.length > 4)
  const toggle = element<HTMLButtonElement>('fold-note')
  toggle.setAttribute('aria-expanded', String(!folded))
  toggle.setAttribute('aria-label', folded ? '展开做法' : '收起做法')
  toggle.title = folded ? '展开做法' : '收起做法'
  showIcon(toggle, folded ? 'down' : 'up')
  element('note-steps').hidden = folded
  element('note-title').textContent = pinned.name
  element('touch-recipe-name').textContent = pinned.name
  const illustration = element<HTMLImageElement>('note-dish')
  illustration.src = `/ui/dish-${pinned.id}.webp`
  illustration.alt = `${pinned.name}成菜`
  element('step-text').textContent = pinned.steps[step]
  element('step-counter').textContent = `${String(step + 1)}/${pinned.steps.length}`
  element('step-dots').replaceChildren(...pinned.steps.map((_, index) => {
    const dot = document.createElement('i')
    if (step === index)
      dot.className = 'current'
    return dot
  }))
  element<HTMLButtonElement>('prev-step').disabled = step === 0
  element<HTMLButtonElement>('next-step').disabled = step === pinned.steps.length - 1
}

/** 重建符合锅具筛选的菜谱列表，读一道菜时保留列表滚动位置。 */
function renderRecipeList(): void {
  document.querySelectorAll<HTMLButtonElement>('[data-recipe-filter]').forEach((button) => {
    button.setAttribute('aria-pressed', String(button.dataset.recipeFilter === recipeFilter))
  })
  const visible = recipes.filter(recipe => recipeFilter === 'all' || recipe.pot === recipeFilter)
  element('recipe-list').replaceChildren(...visible.map((dish) => {
    const button = document.createElement('button')
    button.dataset.recipe = dish.id
    button.setAttribute('aria-pressed', String(dish === reading))
    const image = document.createElement('img')
    image.src = `/ui/dish-${dish.id}.webp`
    image.alt = ''
    image.loading = 'lazy'
    const name = document.createElement('span')
    name.textContent = dish.name
    button.append(image, name)
    if (mastered.has(dish.id)) {
      const check = document.createElement('small')
      check.textContent = '已做'
      button.append(check)
    }
    button.addEventListener('click', () => readRecipe(dish))
    return button
  }))
}

/** 显示选中菜品的做法，竖屏时进入独立的阅读页。 */
function readRecipe(recipe: Recipe, reveal = true): void {
  reading = recipe
  if (reveal)
    book.dataset.view = 'detail'
  element('recipe-list').querySelectorAll<HTMLButtonElement>('[data-recipe]').forEach((button) => {
    button.setAttribute('aria-pressed', String(button.dataset.recipe === recipe.id))
  })
  element('recipe-pot').textContent = potNames[recipe.pot]
  element('recipe-name').textContent = recipe.name
  const illustration = element<HTMLImageElement>('recipe-illustration')
  illustration.src = `/ui/dish-${recipe.id}.webp`
  illustration.alt = `${recipe.name}成菜`
  element('recipe-groceries').replaceChildren(...recipe.ingredients.map((id) => {
    const tag = document.createElement('span')
    tag.textContent = ingredientNames[id]
    return tag
  }))
  element('recipe-directions').replaceChildren(...recipe.steps.map((direction) => {
    const item = document.createElement('li')
    item.textContent = direction
    return item
  }))
  document.querySelector('.recipe-content')?.scrollTo(0, 0)
}

/** 将菜品点评放在灶边，空出灶台让玩家看清装好的菜。 */
function displayDish(result: DishResult): void {
  if (result.recipeId)
    mastered.add(result.recipeId)
  saveNotebook()
  element('book-count').textContent = `${mastered.size}/${recipes.length}`
  element('result-kind').textContent = result.kind === 'recipe'
    ? '食谱 · 已做成'
    : result.kind === 'home'
      ? '家常发挥'
      : '这锅没做好'
  element('result-name').textContent = result.name
  element('result-text').textContent = result.feedback
  resultCard.hidden = false
  note.hidden = true
  if (touchLayout) {
    element('result-mount').append(resultCard)
    resultDialog.showModal()
    resumeClock()
  }
}

/** 收起点评，让触屏玩家回到完整的灶台。 */
function closeResult(): void {
  resultCard.hidden = true
  note.hidden = false
  if (resultDialog.open)
    resultDialog.close()
}

/** 收起弹窗后从当前时刻恢复，忽略读食谱时经过的时间。 */
function resumeClock(): void {
  lastTime = performance.now()
  remainder = 0
  audio.update(kitchen, document.hidden || book.open || pauseMenu.open || resultDialog.open || (touchLayout && pantryOpen))
}

/** 更新声音开关的图标和读屏文字。 */
function renderSound(): void {
  const button = element<HTMLButtonElement>('sound')
  showIcon(button, sound ? 'sound' : 'silent')
  button.title = sound ? '关闭声音' : '开启声音'
  button.setAttribute('aria-label', button.title)
}

/** 打开灶边的食谱，同时暂停两口锅的计时。 */
function openBook(detail = false): void {
  setPantryOpen(false)
  recipeFilter = 'all'
  reading = pinned
  renderRecipeList()
  readRecipe(pinned, false)
  book.dataset.view = detail ? 'detail' : 'list'
  book.showModal()
  resumeClock()
}

element('book-button').addEventListener('click', () => openBook())
element('note-title').addEventListener('click', () => openBook(true))
element('touch-recipe').addEventListener('click', () => openBook(true))
element('back-recipes').addEventListener('click', () => {
  book.dataset.view = 'list'
})
document.querySelectorAll<HTMLButtonElement>('[data-recipe-filter]').forEach((button) => {
  button.addEventListener('click', () => {
    recipeFilter = button.dataset.recipeFilter as 'all' | PotId
    renderRecipeList()
    const first = recipes.find(recipe => recipeFilter === 'all' || recipe.pot === recipeFilter)
    if (first && recipeFilter !== 'all' && reading.pot !== recipeFilter)
      readRecipe(first, false)
  })
})
element('close-book').addEventListener('click', () => book.close())
element('pin-recipe').addEventListener('click', () => {
  pinned = reading
  selected = pinned.pot
  step = 0
  folded = touchLayout
  note.hidden = false
  resultCard.hidden = true
  book.close()
  renderNote()
  renderControls()
  saveNotebook()
  if (touchLayout)
    notify(`灶边食谱：${pinned.name}`)
})
element('close-result').addEventListener('click', closeResult)
element('result-resume').addEventListener('click', closeResult)
resultDialog.addEventListener('close', () => {
  resultCard.hidden = true
  note.hidden = false
  resultHome.insertBefore(resultCard, element('load-message'))
})
element('fold-note').addEventListener('click', () => {
  folded = !folded
  renderNote()
})
element('prev-step').addEventListener('click', () => {
  step = Math.max(0, step - 1)
  renderNote()
})
element('next-step').addEventListener('click', () => {
  step = Math.min(pinned.steps.length - 1, step + 1)
  renderNote()
})
element('pause').addEventListener('click', () => {
  pauseMenu.showModal()
  resumeClock()
})
element('resume').addEventListener('click', () => pauseMenu.close())
for (const dialog of [book, pauseMenu, resultDialog]) {
  dialog.addEventListener('close', resumeClock)
  dialog.addEventListener('click', (event) => {
    if (event.target !== dialog)
      return
    const rect = dialog.getBoundingClientRect()
    if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom)
      dialog.close()
  })
}
element('sound').addEventListener('click', () => {
  sound = !sound
  audio.setEnabled(sound)
  renderSound()
  saveNotebook()
})
document.addEventListener('pointerdown', () => audio.unlock(), { once: true })
// 第一次操作后显示实时熟度，开场先提示小火保温。
document.addEventListener('click', () => {
  openingHearth = false
  renderCue()
}, { once: true })
document.addEventListener('visibilitychange', resumeClock)
window.addEventListener('resize', renderLayout)
window.visualViewport?.addEventListener('resize', renderLayout)
touchMedia.addEventListener('change', renderLayout)
element('pantry-toggle').addEventListener('click', () => setPantryOpen(!pantryOpen))
element('close-pantry').addEventListener('click', () => setPantryOpen(false))
element('cancel-held').addEventListener('click', cancelHeld)
element('prev-pantry').addEventListener('click', () => tiles.scrollBy({ left: -tiles.clientWidth, behavior: 'auto' }))
element('next-pantry').addEventListener('click', () => tiles.scrollBy({ left: tiles.clientWidth, behavior: 'auto' }))
tiles.addEventListener('scroll', renderPantryPages, { passive: true })
element('reset-look').addEventListener('click', () => {
  setPantryOpen(false)
  scene?.resetLook()
  element('look-hint').hidden = true
  notify('镜头已回到灶前')
})
let pointerStart: PointerEvent | undefined
canvas.addEventListener('pointerdown', (event) => {
  pointerStart = event
  if (pantryOpen)
    setPantryOpen(false)
})
canvas.addEventListener('pointermove', (event) => {
  if (pointerStart && Math.hypot(event.clientX - pointerStart.clientX, event.clientY - pointerStart.clientY) > 10)
    element('look-hint').hidden = true
})
canvas.addEventListener('pointerup', () => {
  pointerStart = undefined
})
window.setTimeout(() => {
  element('look-hint').hidden = true
}, 8000)
document.querySelectorAll<HTMLButtonElement>('[data-pot]').forEach((button) => {
  button.addEventListener('click', () => choosePot(button.dataset.pot as PotId))
})
document.querySelectorAll<HTMLButtonElement>('[data-heat]').forEach((button) => {
  button.addEventListener('click', () => {
    setHeat(kitchen, selected, Number(button.dataset.heat) as Heat)
    renderControls()
  })
})
document.querySelectorAll<HTMLButtonElement>('[data-shelf]').forEach((button) => {
  button.addEventListener('click', () => {
    shelf = button.dataset.shelf as keyof typeof shelves
    renderShelf()
  })
})
stirButton.addEventListener('click', () => {
  stir(kitchen, selected)
  scene?.stir(selected)
  audio.play('stir')
  renderControls()
})
clearButton.addEventListener('click', () => {
  emptyPot(kitchen, selected)
  held = null
  renderControls()
  notify(`${potNames[selected]}已清空`)
})
primaryButton.addEventListener('click', () => {
  if (held) {
    choosePot(selected)
    return
  }
  setPantryOpen(false)
  // 装盘前让三维场景读到最后的配料，快速连续操作也能摆出正确的成菜。
  scene?.update(kitchen, selected, held, 0)
  const result = serve(kitchen, selected)
  if (result) {
    scene?.plate(selected, result)
    audio.play('serve')
    displayDish(result)
  }
  renderControls()
})
window.addEventListener('keydown', (event) => {
  if (event.key === 'Escape' && !book.open && !pauseMenu.open && !resultDialog.open) {
    setPantryOpen(false)
    cancelHeld()
  }
})

/** 以十分之一秒为单位加热食材，画面按浏览器刷新率绘制。 */
function frame(now: number): void {
  const dt = Math.max(0, (now - (lastTime || now)) / 1000)
  lastTime = now
  const paused = book.open || pauseMenu.open || resultDialog.open || (touchLayout && pantryOpen) || document.hidden || !scene
  if (!paused) {
    remainder += Math.min(dt, 0.5)
    const ticks = Math.floor((remainder + 1e-9) * 10)
    if (ticks > 0) {
      advance(kitchen, ticks / 10)
      remainder -= ticks / 10
    }
  }
  if (scene && !document.hidden) {
    scene.update(kitchen, selected, held, paused
      ? 0
      : Math.min(dt, 0.1))
  }
  hudClock += dt
  if (hudClock >= 0.2) {
    hudClock = 0
    renderCue()
    audio.update(kitchen, paused)
  }
  requestAnimationFrame(frame)
}

renderShelf()
renderLayout()
renderNote()
renderSound()
element('book-count').textContent = `${mastered.size}/${recipes.length}`
requestAnimationFrame(frame)

/** 菜市模型按编号只加载一次，玩家拿取时可优先开始这一件。 */
function ensureMarketModel(id: MarketFoodId): Promise<void> {
  const existing = ingredientJobs.get(id)
  if (existing)
    return existing
  if (!scene)
    return Promise.resolve()
  const job = scene.useIngredientModel(id, `/models/market-${id}.glb`).catch(() => {
    // 下次拿取时可重新加载，基础食材可立即下锅。
    ingredientJobs.delete(id)
  })
  ingredientJobs.set(id, job)
  return job
}

/** 基础厨房就绪后依次预载菜市模型，避免启动时同时下载全部食材。 */
async function loadMarketModels(): Promise<void> {
  for (const id of marketFoodIds)
    await ensureMarketModel(id)
}

/** 先打开柴火厨房，再分别加载铁器、陶器和菜品，各自就绪后即可显示。 */
async function start(): Promise<void> {
  const loading = element('load-message')
  try {
    const { createKitchenScene } = await import('./scene')
    const kitchenScene = await createKitchenScene(canvas, { onIngredient: chooseIngredient, onPot: choosePot })
    try {
      await kitchenScene.useInteriorModel('/models/hearth-interior.glb')
    }
    catch {
      // 补充房间未载入时先使用基础房间，稍后只重试一次。
      window.setTimeout(() => {
        void kitchenScene.useInteriorModel('/models/hearth-interior.glb').catch(() => {})
      }, 5000)
    }
    scene = kitchenScene
    loading.hidden = true
    resumeClock()
    const results = await Promise.allSettled([
      kitchenScene.useToolModel('wok', '/models/wok-spatula.glb'),
      kitchenScene.useToolModel('stockpot', '/models/soup-ladle.glb'),
      kitchenScene.useDishModel('tomato-eggs', '/models/tomato-eggs.glb'),
      kitchenScene.useDishModel('mushroom-tofu-soup', '/models/mushroom-tofu.glb'),
      kitchenScene.useIngredientModel('salt', '/models/salt-crock.glb'),
      kitchenScene.useIngredientModel('water', '/models/water-jug.glb'),
      ...(['tomato', 'mushroom', 'greens'] as const).map(id => kitchenScene.useIngredientModel(id, `/models/${id}.glb`)),
    ])
    if (results.some(result => result.status === 'rejected'))
      notify('个别精细模型未载入，灶台可照常使用。')
    void loadMarketModels()
  }
  catch {
    loading.hidden = false
    loading.textContent = '未能打开三维厨房，请在支持 WebGL 2 的浏览器中重试。'
  }
}

void start()
