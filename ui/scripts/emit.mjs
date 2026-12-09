// Copy the single-file build to the plugin's asset path and record its hash, so tests can tell the committed
// page from a stale or hand-edited one. Usage: node scripts/emit.mjs (after vite build).
import { createHash } from 'node:crypto';
import { readFile, writeFile } from 'node:fs/promises';
import { gzipSync } from 'node:zlib';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const built = await readFile(new URL('../dist/index.html', import.meta.url), 'utf8');
if (built.split('__BOOT__').length !== 2) throw new Error('built page must contain __BOOT__ exactly once');
// "@import" alone also matches PrimeVue 5's CSS sanitizer regex; only a real @import url(...)/"..." counts.
if (/<script[^>]+src=|<link[^>]+href="http|@import\s*(?:url\(|['"])|url\(http/i.test(built)) throw new Error('built page references an external resource');
if (/\bnew Function\b|\beval\(/.test(built)) throw new Error('built page uses eval / new Function');
// The page as served: its script packed to fit WebView2 (scripts/pack_page.py).
const html = execFileSync(process.env.PYTHON || (process.platform === 'win32' ? 'python' : 'python3'), [fileURLToPath(new URL('../../scripts/pack_page.py', import.meta.url))], { input: built, encoding: 'utf8', maxBuffer: 64 << 20 });
const out = new URL('../../src/embedder/ui/app.html', import.meta.url);
await writeFile(out, html);
const sha256 = createHash('sha256').update(html).digest('hex');
const info = { file: 'src/embedder/ui/app.html', sha256, bytes: Buffer.byteLength(html), gzip: gzipSync(html, { level: 9 }).length };
await writeFile(new URL('../build.json', import.meta.url), JSON.stringify(info, null, 2) + '\n');
console.log(JSON.stringify(info));
