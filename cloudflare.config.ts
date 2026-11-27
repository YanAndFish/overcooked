import { defineConfig } from 'cf/config'

export default defineConfig({
  worker: {
    name: 'window-wok',
    compatibilityDate: '2026-11-27',
    domains: ['cook.yafh.dev'],
  },
})
