import { readFileSync } from 'node:fs'
import { defineConfig } from 'vite'

export default defineConfig({
  base: './',
  esbuild: { jsx: 'automatic' },
  plugins: [{
    name: 'inter-license',
    generateBundle() {
      const license = new URL('./node_modules/@fontsource-variable/inter/LICENSE', import.meta.url)
      this.emitFile({ type: 'asset', fileName: 'Inter-LICENSE.txt', source: readFileSync(license) })
    },
  }],
  build: {
    outDir: '../tunesync/ui/web',
    assetsDir: '',
    emptyOutDir: true,
    modulePreload: false,
  },
})
