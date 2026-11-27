import antfu from '@antfu/eslint-config'

export default antfu({
  type: 'app',
  typescript: true,
  ignores: [
    '.vscode/**',
    'art/**',
    'public/**',
    'dist/**',
    'output/**',
  ],
})
