import type { KitchenView } from './shared'

/** 在底噪里放入疏密不同的短脉冲，模拟柴薪间歇爆开的噼啪声。 */
function makeEmbers(ctx: AudioContext): AudioBuffer {
  const buffer = ctx.createBuffer(1, ctx.sampleRate * 7, ctx.sampleRate)
  const samples = buffer.getChannelData(0)
  const decay = Math.exp(-145 / ctx.sampleRate)
  let low = 0
  let pop = 0
  for (let i = 0; i < samples.length; i++) {
    const noise = Math.random() * 2 - 1
    low = (low + noise * 0.018) / 1.018
    if (Math.random() < 3 / ctx.sampleRate)
      pop = 0.3 + Math.random() * 0.6
    pop *= decay
    samples[i] = low * 0.85 + noise * pop
  }
  return buffer
}

/** 根据锅温和沸腾状态合成灶台声音。首次操作后才创建音频设备。 */
export class KitchenAudio {
  /** 首次手势后创建的浏览器音频环境。 */
  private context?: AudioContext
  /** 控制所有声音淡入和淡出的音量节点。 */
  private master?: GainNode
  /** 热油煎响的音量。 */
  private sizzle?: GainNode
  /** 汤水沸腾的音量。 */
  private water?: GainNode
  /** 两口柴炉共有的木柴声。 */
  private embers?: GainNode
  /** 投料和刮锅使用的短噪声取自这一段连续采样。 */
  private contact?: AudioBuffer
  /** 玩家是否开启声音。 */
  private enabled: boolean

  /** 读取玩家上次选择的声音开关。 */
  constructor(enabled: boolean) {
    this.enabled = enabled
  }

  /** 在玩家点击页面时开启音频，满足移动浏览器的播放条件。 */
  unlock(): void {
    if (!this.enabled || typeof AudioContext === 'undefined')
      return
    if (this.context) {
      if (this.context.state === 'suspended')
        void this.context.resume().catch(() => {})
      return
    }
    try {
      this.context = new AudioContext()
      const ctx = this.context
      this.master = ctx.createGain()
      this.master.gain.value = 0.42
      this.master.connect(ctx.destination)
      const noise = ctx.createBuffer(1, ctx.sampleRate * 2, ctx.sampleRate)
      this.contact = noise
      const samples = noise.getChannelData(0)
      for (let i = 0; i < samples.length; i++)
        samples[i] = Math.random() * 2 - 1
      const source = ctx.createBufferSource()
      source.buffer = noise
      source.loop = true
      const crisp = ctx.createBiquadFilter()
      crisp.type = 'bandpass'
      crisp.frequency.value = 3400
      crisp.Q.value = 0.55
      const simmer = ctx.createBiquadFilter()
      simmer.type = 'lowpass'
      simmer.frequency.value = 480
      this.sizzle = ctx.createGain()
      this.water = ctx.createGain()
      this.sizzle.gain.value = 0
      this.water.gain.value = 0
      source.connect(crisp).connect(this.sizzle).connect(this.master)
      source.connect(simmer).connect(this.water).connect(this.master)
      source.start()
      const fire = ctx.createBufferSource()
      fire.buffer = makeEmbers(ctx)
      fire.loop = true
      this.embers = ctx.createGain()
      this.embers.gain.value = 0
      fire.connect(this.embers).connect(this.master)
      fire.start()
      if (ctx.state === 'suspended')
        void ctx.resume().catch(() => {})
    }
    catch {
      this.context = undefined
    }
  }

  /** 切换玩家的声音偏好，并在关闭时淡出所有声音。 */
  setEnabled(value: boolean): void {
    this.enabled = value
    if (value)
      this.unlock()
    if (this.context && this.master)
      this.master.gain.setTargetAtTime(value ? 0.42 : 0, this.context.currentTime, 0.03)
  }

  /** 根据火力、锅温和汤面状态调整柴薪、热油和沸水的声音。 */
  update(kitchen: KitchenView, paused: boolean): void {
    if (!this.context || !this.sizzle || !this.water)
      return
    const hot = kitchen.wok.heat > 0 && Object.keys(kitchen.wok.contents).length > 0
    const volume = hot
      ? Math.max(0, Math.min(0.17, (kitchen.wok.temperature - 66) / 650))
      : 0
    this.sizzle.gain.setTargetAtTime(paused ? 0 : volume, this.context.currentTime, 0.12)
    this.water.gain.setTargetAtTime(!paused && kitchen.stockpot.boiling
      ? 0.18
      : 0, this.context.currentTime, 0.14)
    const fire = (kitchen.wok.heat + kitchen.stockpot.heat) * 0.07
    this.embers?.gain.setTargetAtTime(paused ? 0 : fire, this.context.currentTime, 0.18)
  }

  /** 投料和铁铲刮锅使用摩擦声，盛盘时敲出短促的陶器共鸣。 */
  play(action: 'add' | 'stir' | 'serve'): void {
    if (!this.enabled || !this.context || !this.master || !this.contact)
      return
    const ctx = this.context
    const now = ctx.currentTime
    const duration = action === 'stir'
      ? 0.32
      : 0.13
    const source = ctx.createBufferSource()
    source.buffer = this.contact
    const surface = ctx.createBiquadFilter()
    surface.type = 'bandpass'
    surface.Q.value = action === 'stir'
      ? 1.8
      : 0.85
    surface.frequency.setValueAtTime(action === 'stir'
      ? 1900
      : 720, now)
    surface.frequency.exponentialRampToValueAtTime(action === 'stir'
      ? 780
      : 260, now + duration)
    const gain = ctx.createGain()
    gain.gain.setValueAtTime(0.0001, now)
    gain.gain.exponentialRampToValueAtTime(action === 'serve'
      ? 0.06
      : 0.34, now + 0.012)
    gain.gain.exponentialRampToValueAtTime(0.0001, now + duration)
    source.connect(surface).connect(gain).connect(this.master)
    source.start(now, Math.random() * 0.9, duration)
    source.onended = () => {
      source.disconnect()
      surface.disconnect()
      gain.disconnect()
    }
    if (action === 'serve') {
      for (const hz of [735, 1738]) {
        const ring = ctx.createOscillator()
        ring.frequency.value = hz
        const tail = ctx.createGain()
        tail.gain.setValueAtTime(hz < 1000
          ? 0.09
          : 0.03, now)
        tail.gain.exponentialRampToValueAtTime(0.0001, now + 0.22)
        ring.connect(tail).connect(this.master)
        ring.start(now)
        ring.stop(now + 0.23)
        ring.onended = () => {
          ring.disconnect()
          tail.disconnect()
        }
      }
    }
  }
}
