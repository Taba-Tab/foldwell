import { readdirSync, readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { brotliCompressSync, gzipSync } from 'node:zlib'
import react from '@vitejs/plugin-react'
import type { Plugin } from 'vite'
import { defineConfig } from 'vitest/config'

import { inputs } from './vite.inputs.ts'

const here = (path: string) => fileURLToPath(new URL(path, import.meta.url))

/** Compresses all text files once, so the server does not have to do it for every visitor. */
const compress: Plugin = {
  name: 'compress',
  apply: 'build',
  enforce: 'post',
  closeBundle() {
    const dist = here('./dist')
    for (const file of readdirSync(dist, { recursive: true, encoding: 'utf8' })) {
      if (!/\.(js|css|svg|webmanifest|json)$/.test(file)) continue
      const text = readFileSync(join(dist, file))
      writeFileSync(join(dist, `${file}.br`), brotliCompressSync(text))
      writeFileSync(join(dist, `${file}.gz`), gzipSync(text, { level: 9 }))
    }
  },
}

export default defineConfig({
  plugins: [react(), compress],
  resolve: { alias: { '@': here('./src') } },
  build: { manifest: true, target: 'es2022', assetsInlineLimit: 0, rolldownOptions: { input: inputs.map((file) => here(`./${file}`)) } },
  server: { host: '127.0.0.1', port: 5195, strictPort: true, cors: true, origin: 'http://127.0.0.1:5195' },
  test: { environment: 'jsdom', include: ['src/**/*.test.{ts,tsx}'] },
})
