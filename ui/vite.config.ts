import { defineConfig } from 'vite';
import vue from '@vitejs/plugin-vue';
import { viteSingleFile } from 'vite-plugin-singlefile';
import { deflateRawSync } from 'node:zlib';
import { es } from './src/core/messages-es.ts';
import { de } from './src/core/messages-de.ts';
import { zhCN } from './src/core/messages-zh.ts';
import { pl } from './src/core/messages-pl.ts';
import { ru } from './src/core/messages-ru.ts';

// The page must stay under WebView2's size limit (scripts/build.py), and the message tables of the languages beyond
// English and Brazilian Portuguese are a large part of it. The build ships each as raw-deflated, base64 JSON that
// src/core/packed.ts unpacks at start; the .ts sources, the type checks and the unit tests keep the plain tables.
const PACKED: Record<string, [string, unknown]> = {
  'messages-es.ts': ['es', es], 'messages-de.ts': ['de', de], 'messages-zh.ts': ['zhCN', zhCN],
  'messages-pl.ts': ['pl', pl], 'messages-ru.ts': ['ru', ru],
};
const packLocales = {
  name: 'pack-locales',
  enforce: 'pre' as const,
  load(id: string) {
    const entry = /\/src\/core\/(messages-[a-z]+\.ts)$/.exec(id.split('?')[0]);
    if (!entry) return null;
    const packed = PACKED[entry[1]];
    if (!packed) throw new Error(`${entry[1]} is not in PACKED (vite.config.ts): add it so the page stays small`);
    const data = deflateRawSync(JSON.stringify(packed[1]), { level: 9 }).toString('base64');
    return `import { unpack } from './packed';\nexport const ${packed[0]} = unpack(${JSON.stringify(data)});\n`;
  },
};

// One self-contained page (no CDN, no remote font, no eval). The plugin serves it for the Embedder tab.
export default defineConfig({
  plugins: [packLocales, vue(), viteSingleFile({ removeViteModuleLoader: true })],
  // PrimeVue components use Vue's Options API, even when application SFCs use <script setup>.
  define: { __VUE_OPTIONS_API__: true, __VUE_PROD_DEVTOOLS__: false, __VUE_PROD_HYDRATION_MISMATCH_DETAILS__: false },
  // The shared components are imported through their index, which also names the ones this page never uses: their styles are
  // side effects, so without this every shared component's CSS would ship. Unused ones are dropped.
  build: { target: 'safari14', outDir: 'dist', emptyOutDir: true, reportCompressedSize: false, rollupOptions: { treeshake: { moduleSideEffects: (id) => !/\/ui-foundation\/src\/components\/[^/?]+\.vue$/.test(id) } } },
});
