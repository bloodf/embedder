import { defineConfig } from 'vite';
import vue from '@vitejs/plugin-vue';
import tailwindcss from '@tailwindcss/vite';
import { viteSingleFile } from 'vite-plugin-singlefile';

// One self-contained page (no CDN, no remote font, no eval). The plugin serves it for the Embedder tab.
export default defineConfig({
  // tailwindcss() compiles the foundation's base.css; it goes before vue().
  plugins: [tailwindcss(), vue(), viteSingleFile({ removeViteModuleLoader: true })],
  define: { __VUE_OPTIONS_API__: false, __VUE_PROD_DEVTOOLS__: false, __VUE_PROD_HYDRATION_MISMATCH_DETAILS__: false },
  // The shared components are imported through their index, which also names the ones this page never uses: their styles are
  // side effects, so without this every shared component's CSS would ship. Unused ones (and unused primitives) are dropped.
  // cssTarget is Tailwind CSS 4's floor: with safari14 for CSS, logical properties would be rewritten into :lang() pairs.
  build: { target: 'safari14', cssTarget: ['chrome111', 'safari16.4'], outDir: 'dist', emptyOutDir: true, reportCompressedSize: false, rollupOptions: { treeshake: { moduleSideEffects: (id) => !/\/ui-foundation\/src\/(?:components|ui)\/[^/?]+\.vue$/.test(id) } } },
});
