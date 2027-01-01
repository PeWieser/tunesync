import { defineConfig } from 'vite'

export default defineConfig({
  base: './',
  esbuild: { jsx: 'automatic' },
  build: {
    outDir: '../tunesync/ui/web',
    assetsDir: '',
    emptyOutDir: true,
    modulePreload: false,
  },
})
