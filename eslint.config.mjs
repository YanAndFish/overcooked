import antfu from '@antfu/eslint-config'

export default antfu({
  type: 'app',
  typescript: true,
  ignores: [
    'art/**',
    'public/**',
    'dist/**',
    'output/**',
  ],
})
