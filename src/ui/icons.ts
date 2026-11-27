import type { IconNode } from 'lucide'
import {
  ArrowDownToLine,
  Bookmark,
  BookOpen,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ChevronUp,
  ConciergeBell,
  CookingPot,
  createElement,
  Flame,
  LocateFixed,
  Pause,
  Play,
  RotateCcw,
  ShoppingBasket,
  Smartphone,
  Trash2,
  Volume2,
  VolumeX,
  X,
} from 'lucide'

/** 厨师帽与两侧的小麦枝，共用线条粗细以便缩放。 */
const chefEmblem: IconNode = [
  [
    'path',
    { d: 'M8 14V9a3 3 0 0 1 .5-5.9 4 4 0 0 1 7 0A3 3 0 0 1 16 9v5ZM8 11h8' },
  ],
  [
    'path',
    { d: 'M5 19C2 16 1 11 2 7m1 4L1 9m3 5-3-2m4 5-3-2m17 4c3-3 4-8 3-12m-1 4 2-2m-3 5 3-2m-4 5 3-2M9 18h6' },
  ],
]

/** 斜握的有孔锅铲。 */
const spatula: IconNode = [
  [
    'rect',
    {
      x: '11',
      y: '1',
      width: '10',
      height: '12',
      rx: '2',
      transform: 'rotate(40 16 7)',
    },
  ],
  [
    'path',
    { d: 'M14 4v5M17 4v5', transform: 'rotate(40 16 7)' },
  ],
  [
    'path',
    { d: 'm12 12-9 10M10 14l2 2' },
  ],
]

/** 宽口炒锅和三缕热气。 */
const wok: IconNode = [
  [
    'path',
    { d: 'M4 13h16c-1 4-3 6-8 6s-7-2-8-6ZM4 14H1m19 0h3M8 9C6 7 10 6 8 4m4 5c-2-2 2-3 0-5m4 5c-2-2 2-3 0-5' },
  ],
]

const icons = {
  'chef': chefEmblem,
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
  'wok': wok,
  'pot': CookingPot,
  'flame': Flame,
  'stir': spatula,
  'serve': ConciergeBell,
  'deposit': ArrowDownToLine,
  'empty': Trash2,
  'basket': ShoppingBasket,
  'reload': RotateCcw,
  'look-reset': LocateFixed,
  'rotate-device': Smartphone,
}

export type IconName = keyof typeof icons

/** 将图标画进按钮，名称和操作提示由按钮本身提供。 */
export function showIcon(holder: HTMLElement, name: IconName): void {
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
