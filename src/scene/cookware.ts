import type { PotId } from '../shared'
import cookwareLayout from './cookware-layout.json'

/** 两口锅的中心坐标和相对于锅中心的剖面，供 Blender 和游戏共用。 */
export const COOKWARE = cookwareLayout

/** 返回锅内指定高度的半径。液面贴着内壁，炒锅水位升高时液面会变宽。 */
export function potInteriorRadius(id: PotId, height: number): number {
  const profile = COOKWARE[id].inner
  if (height < profile[0][1])
    return 0
  for (let i = 1; i < profile.length; i++) {
    const [radius, y] = profile[i]
    if (height < y) {
      const [previousRadius, previousY] = profile[i - 1]
      const t = (height - previousY) / (y - previousY)
      return previousRadius + (radius - previousRadius) * t
    }
  }
  return profile[profile.length - 1][0]
}
