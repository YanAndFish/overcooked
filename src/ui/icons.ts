import {
  ArrowDownToLine,
  Bookmark,
  BookOpen,
  ChefHat,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ChevronUp,
  ConciergeBell,
  CookingPot,
  createElement,
  Flame,
  Pause,
  Play,
  RotateCcw,
  ShoppingBasket,
  Smartphone,
  Soup,
  Trash2,
  Volume2,
  VolumeX,
  X,
} from 'lucide'

const icons = {
  'chef': ChefHat,
  'book': BookOpen,
  'bookmark': Bookmark,
  'up': ChevronUp,
  'down': ChevronDown,
  'left': ChevronLeft,
  'right': ChevronRight,
  'close': X,
  'sound': Volume2,
  'silent': VolumeX,
  'pause': Pause,
  'play': Play,
  'wok': Soup,
  'pot': CookingPot,
  'flame': Flame,
  'stir': CookingPot,
  'serve': ConciergeBell,
  'deposit': ArrowDownToLine,
  'empty': Trash2,
  'basket': ShoppingBasket,
  'reload': RotateCcw,
  'rotate-device': Smartphone,
}

export type IconName = keyof typeof icons

const rasterIcons: Partial<Record<IconName, string>> = {
  chef: '/ui/chef-laurel.webp',
  wok: '/ui/wok-emblem.webp',
  stir: '/ui/spatula.webp',
}

/** 将图标画进按钮，名称和操作提示由按钮本身提供。 */
export function showIcon(holder: HTMLElement, name: IconName): void {
  const source = rasterIcons[name]
  if (source) {
    const image = document.createElement('img')
    image.src = source
    image.alt = ''
    image.className = 'ui-icon'
    image.setAttribute('aria-hidden', 'true')
    holder.replaceChildren(image)
    return
  }
  holder.replaceChildren(createElement(icons[name], { 'aria-hidden': 'true', 'focusable': 'false', 'stroke-width': 1.8 }))
}

/** 填入页面上预留的操作图标。 */
export function fillIcons(): void {
  document.querySelectorAll<HTMLElement>('[data-icon]').forEach((el) => {
    const name = el.dataset.icon as IconName
    if (name in icons)
      showIcon(el, name)
  })
}
