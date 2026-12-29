// Behaviour tests of the built Embedder page (src/embedder/ui/app.html), in owned headless Chrome under a
// host-like CSP, with a scripted OrcaSlicer bridge. Each scenario gets a fresh page.
//   node tests/page/run.mjs [name-filter]          PAGE=<the page as the wheel carries it> is set by tests/test_ui_page.py
import { readFile } from 'node:fs/promises';
import { execFileSync } from 'node:child_process';
import { pathToFileURL } from 'node:url';
import { writeFile, mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join, resolve, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { launch, workers as workerCount, MOCK_HOST, HELPERS, preparePage } from './cdp.mjs';
import { en } from '../../src/core/messages.ts';

const here = dirname(fileURLToPath(import.meta.url));
const repo = resolve(here, '../../..');

async function builtPage() {
  if (process.env.PAGE) return readFile(process.env.PAGE, 'utf8');
  const args = ['-c', 'import sys; sys.path.insert(0, "scripts"); import build; sys.stdout.write(build.page_html("app.html"))'];
  const opts = { cwd: repo, encoding: 'utf8', maxBuffer: 64 << 20 };
  try {
    return execFileSync('python3', args, opts);
  } catch {
    return execFileSync('python', args, opts);
  }
}

// English sentences of the page (the words before a placeholder, long enough to be a phrase) that must not show
// in another language.
const ENGLISH = Object.entries(en).filter(([k]) => !k.startsWith('lang.')).map(([, v]) => v.split('{')[0].trim())
  .filter(v => v.length >= 8 && v.includes(' '));

const PRELUDE = `
const ENGLISH = ${JSON.stringify(ENGLISH)};
const SETTINGS = {ui_language: 'auto', xy_clearance: 0.2, z_clearance: 0.2, cover_magnet: 1, cover_nfc: 0.6, user_presets: []};
const PRESETS = {builtin: [
  {id: 'magnet-disc-6x3', name: '6x3 magnet', kind: 'magnet', shape: 'disc', d: 6, t: 3, builtin: true},
  {id: 'nfc-sticker-25', name: '25 mm NFC sticker', kind: 'nfc', shape: 'disc', d: 25, t: 0.4, builtin: true}], user: []};
// a 20 mm cube at x, y 90..110 (the same fixture as tests/unit/cube.ts), served in 48-byte chunks
const POS = new Float32Array([90,90,0, 110,90,0, 110,110,0, 90,110,0, 90,90,20, 110,90,20, 110,110,20, 90,110,20]);
const IDX = new Uint32Array([0,2,1, 0,3,2, 4,5,6, 4,6,7, 0,1,5, 0,5,4, 1,2,6, 1,6,5, 2,3,7, 2,7,6, 3,0,4, 3,4,7]);
const CHUNK = 48;
const part = (n) => ({part: n, id: String(n + 1), name: 'Cube', subtype: 'normal_part', embedder: false, vertices: 8, triangles: 12,
  pos_bytes: 96, idx_bytes: 144, pos_chunks: 2, idx_chunks: 3});
const object = (n, extra) => ({object: n, id: String(n + 1), name: n ? 'Lid' : 'Cube', item: n + 1, instance: 0, cut: false, embedded_block: null, parts: [part(0)], ...(extra || {})});
const PROJECT = {job: 'j1', name: 'cube', plate: 1, plates: 2, config_source: 'project', chunk_bytes: CHUNK,
  settings: {layer_height: 0.2, first_layer_height: 0.2, pause_gcode: true, print_sequence: 'by layer', raft_layers: 0},
  blocks: [], objects: [object(0), object(1)],
  existing: [{id: '9', object_id: '1', name: 'Embedder 6x3 magnet (embedded)', label: '6x3 magnet', mode: 'embedded', block: null}], pauses: []};
const PLAN = {mode: 'embedded', face: 'top', shape: 'hexagon', size: [6.4, 6.4, 3.2], outer: [7.390083, 6.4], transform: [1,0,0,100, 0,1,0,100, 0,0,1,15.6, 0,0,0,1],
  floor: 15.6, top: 18.8, pause_z: 19, cover: 1.2, label: '6x3 magnet', kind: 'magnet',
  preview: {positions: [100,100,15.6, 103,100,15.6, 100,103,18.8], indices: [0, 1, 2]}, warnings: [], blocked: null};
async function ready() {
  await until(() => last('cmd', 'hello'), 'hello sent');
  await reply(last('cmd', 'hello'), {version: '0.1.0', settings: SETTINGS});
  await until(() => last('cmd', 'presets.list'), 'presets asked');
  await reply(last('cmd', 'presets.list'), PRESETS);
}
async function tab(name) { await click(q('[data-tab="' + name + '"]')); }
/** The rows of a list as [name, second line] pairs. */
const rows = name => qa('[data-test=' + name + '] li').map(li => qa('.em-row-id > *', li).map(text));
const notes = () => text(byTest('plan-note'));
/** Pick an option of a list by its words. */
async function choose(select, label) {
  await click(select);
  await until(() => qa('[role=option]').some(o => text(o) === label), 'option ' + label);
  await click(qa('[role=option]').find(o => text(o) === label));
}
/** A size of one's own: the last choice of the insert list. */
async function custom() {
  await click(byTest('preset'));
  await until(() => byTest('custom'), 'the last choice of the list');
  await click(byTest('custom').closest('[role=option]'));
}
/** The toasts as one line each (title, then the rest), and what the alert banners say. */
const toastText = el => [q('.oui-toast-text > strong', el), q('.oui-toast-body', el)].map(text).filter(Boolean).join(' ');
const toasts = () => qa('.oui-toasts .oui-toast');
const alerts = () => [...qa('.oui-toast[role=alert]').map(toastText), ...qa('[role=alert] .oui-banner').map(text)].join(' | ');
const answered = new Set();
const open = name => cmds(name).filter(m => !answered.has(m.id));
// Trigger the next matching deadline without delaying the rest of the page or its animation frames.
const deadline = ms => {
  const real = window.setTimeout;
  let due;
  window.setTimeout = (fn, wait, ...a) => {
    if (wait === ms) {
      window.setTimeout = real;
      due = () => fn(...a);
      return -1;
    }
    return real(fn, wait, ...a);
  };
  return async () => { assert(due, 'deadline installed for ' + ms); due(); await settle(); };
};
const SAVED = {path: '/storage/saved.3mf', name: 'saved.3mf', pockets: 1, removed: 0, pauses: [], warnings: [], pruned: 0};
const b64 = u => btoa(String.fromCharCode(...u));
/** Say yes to Load project again's question (asked when pockets are not applied yet). */
async function confirmReload() {
  await until(() => qa('button').some(b => text(b) === 'Load project again' && b.closest('.oui-dialog')), 'Load project again asks');
  await click(qa('button').find(b => text(b) === 'Load project again' && b.closest('.oui-dialog')));
}
/** Answer n mesh.chunk requests, checking that the page never has more than one in flight. */
async function serveChunks(n) {
  for (let k = 0; k < n; k++) {
    await until(() => open('mesh.chunk').length, 'chunk request ' + k);
    eq(open('mesh.chunk').length, 1, 'one chunk request at a time');
    const m = open('mesh.chunk')[0];
    answered.add(m.id);
    const src = new Uint8Array((m.args.kind === 'pos' ? POS : IDX).buffer);
    await reply(m, {i: m.args.i, chunks: Math.ceil(src.length / CHUNK), bytes: src.length, data: b64(src.subarray(m.args.i * CHUNK, (m.args.i + 1) * CHUNK))});
  }
}
async function loaded(project) {
  await ready();
  await click(byTest('load'));
  await until(() => last('cmd', 'project.load'), 'load sent');
  await reply(last('cmd', 'project.load'), project || PROJECT);
  await serveChunks(5);
  await until(() => !byTest('fallback-place').disabled, 'meshes ready');
}
async function place(plan, button = 'fallback-place') {
  const before = cmds('pocket.plan').length;
  await click(byTest(button));
  await until(() => cmds('pocket.plan').length > before, 'plan sent');
  if (plan) await reply(last('cmd', 'pocket.plan'), plan);
  return last('cmd', 'pocket.plan');
}

// ---- the 3D view (scenarios with { gl: true }): real mouse events on the canvas, software WebGL
const canvas = () => q('[data-test=viewer] canvas');
const stage = () => byTest('stage');
async function loaded3d(project) {
  await ready();
  await click(byTest('load'));
  await until(() => last('cmd', 'project.load'), 'load sent');
  await reply(last('cmd', 'project.load'), project || PROJECT);
  await serveChunks(5);
  await until(() => canvas() && text(q('[data-test=viewer] .oui-panel-meta')).includes('mm'), 'the cube is in the 3D view');
  canvas().scrollIntoView({ block: 'center' });   // real mouse events only reach what is in the window
  await settle();
}
// Spots of the view as fractions of its shorter side from its centre (the camera is fitted to the shorter side): two on
// the cube's top face, one on its front wall, one beside it.
const TOP_A = [0, -0.195], TOP_B = [0.08, -0.195], FRONT = [0, 0], NOTHING = [0, -0.47];
function spot(s) {
  const r = canvas().getBoundingClientRect(), u = Math.min(r.width, r.height);
  return { x: r.left + r.width / 2 + s[0] * u, y: r.top + r.height / 2 + s[1] * u };
}
const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
/** A plan as the plugin would answer these arguments: a 5 mm box sunk 2 mm under the point, on the face of its triangle. */
function planAt(args, extra) {
  const n = [[0, 0, -1], [0, 0, 1], [0, -1, 0], [1, 0, 0], [0, 1, 0], [-1, 0, 0]][args.tri >> 1];
  const c = args.point.map((v, i) => v - 2 * n[i]), positions = [];
  for (const z of [-2.5, 2.5]) for (const y of [-2.5, 2.5]) for (const x of [-2.5, 2.5]) positions.push(c[0] + x, c[1] + y, c[2] + z);
  return {...PLAN, mode: args.mode, face: n[2] > 0 ? 'top' : n[2] < 0 ? 'bottom' : 'side',
    preview: {positions, indices: [0,1,3, 0,3,2, 4,7,5, 4,6,7, 0,5,1, 0,4,5, 2,3,7, 2,7,6, 0,2,6, 0,6,4, 1,5,7, 1,7,3]}, ...(extra || {})};
}
const TILTED = {blocked: {code: 'tilted_face', detail: 'tilted'}, preview: null, mode: 'embedded'};
/** Answer every plan request still open, and the ones those answers set off, with make(args). Returns the last one answered. */
async function answerPlans(make) {
  let m, done = null;
  while ((m = open('pocket.plan')[0])) { answered.add(m.id); await reply(m, make(m.args)); done = m; }
  return done;
}
/** A real click on the 3D view; the plan request it sent (still open), or null when it planned nothing. */
async function clickAt(s) {
  const n = cmds('pocket.plan').length, p = spot(s);
  await pointer('mouseMoved', p.x, p.y);
  await pointer('mousePressed', p.x, p.y);
  await pointer('mouseReleased', p.x, p.y);
  return cmds('pocket.plan').length > n ? last('cmd', 'pocket.plan') : null;
}
/** Click a face and answer its plan. */
async function place3d(s, extra) {
  const m = await clickAt(s);
  assert(m, 'a click on a face plans a pocket');
  await answerPlans(args => planAt(args, extra));
  return m;
}
/** Press on one spot and move to another in a few steps, the button still down. The steps follow each other like a
 *  hand's, without waiting for frames between them: under load, frames slow down and a drag that took longer than the
 *  page's PLAN_WAIT_MS would rightly send a second plan. */
async function dragTo(from, to) {
  const a = spot(from), b = spot(to);
  await pointer('mousePressed', a.x, a.y);
  for (let k = 1; k <= 4; k++) await pointer('mouseMoved', a.x + ((b.x - a.x) * k) / 4, a.y + ((b.y - a.y) * k) / 4, true, k < 4);
}
const drop = s => pointer('mouseReleased', spot(s).x, spot(s).y);
`;

// Most page tests do not rely on WebGL: they run as in a WebView without it (the numeric fallback). The scenarios of the
// 3D view itself ({ gl: true }) get a second Chrome with software WebGL.
const NO_WEBGL = `
const __getContext = HTMLCanvasElement.prototype.getContext;
HTMLCanvasElement.prototype.getContext = function (type, ...rest) { return /webgl/i.test(type) ? null : __getContext.call(this, type, ...rest); };
`;
const scenarios = [];
const test = (name, body, opts = {}) => scenarios.push({ name, body, ...opts });

test('hello is the first command; the version shows once it answers', `
  await until(() => last('cmd', 'hello'), 'hello sent');
  eq(sent()[0].cmd, 'hello', 'first message');
  eq(last('cmd', 'hello').args, {}, 'hello has no arguments');
  await ready();
  assert(!byTest('state'), 'no chip in the bar while nothing is out of the ordinary');
  await tab('settings');
  eq(text(byTest('version')), '0.1.0', 'version shown under Settings, General');
  assert(byTest('version').getClientRects().length, 'version visible');
`);

test('the Embed tab starts with the empty state', `
  await ready();
  assert(byTest('embed-empty'), 'empty state');
  assert(text(byTest('embed-empty')).includes('No project loaded'), 'empty title: ' + text(byTest('embed-empty')));
`);

test('the tabs switch panels', `
  await ready();
  const shown = name => byTest(name).getClientRects().length > 0;
  assert(shown('embed-empty') && !shown('settings-form'), 'Embed first');
  await tab('settings'); assert(shown('settings-form') && !shown('embed-empty'), 'settings panel');
  eq(q('[data-tab=settings]').getAttribute('aria-selected'), 'true', 'tab selected');
  eq(q('#em-view-settings').getAttribute('aria-labelledby'), q('[data-tab=settings]').id, 'the panel is named by its tab');
  await tab('embed'); assert(shown('embed-empty') && !shown('settings-form'), 'embed panel');
  q('[data-tab=embed]').focus();
  await press('ArrowRight');
  assert(shown('settings-form') && document.activeElement === q('[data-tab=settings]'), 'arrow keys move between the tabs');
`);

test('an error reply with a code does not break the page', `
  await until(() => last('cmd', 'hello'), 'hello sent');
  await fail(last('cmd', 'hello'), {code: 'internal', detail: 'boom'});
  assert(byTest('embed-empty'), 'page still usable');
  eq(text(byTest('state')), 'Not ready', 'the bar says so');
  assert(alerts().includes('Embedder could not start. Restart OrcaSlicer.'), 'and what to do: ' + alerts());
  assert(!document.body.innerText.includes('boom'), 'what Python said is not in sight');
  assert(byTest('load').disabled && byTest('load').getAttribute('aria-describedby') === 'em-hello-error', 'Load project is off and points at the reason');
  const details = q('[data-test=hello-error] details');
  assert(!details.open && text(q('summary', details)) === 'Technical details', 'the technical details are closed');
  eq(q('.oui-details-text', details).textContent.trim(), 'internal: boom', 'and hold what Python said, for whoever asks');
  assert(btn('Copy details', details), 'with a way to copy them into a report');
  await click(byTest('hello-retry'));
  await until(() => cmds('hello').length === 2, 'asks again');
  await reply(last('cmd', 'hello'), {version: '0.1.0', settings: SETTINGS});
  assert(!byTest('hello-error'), 'the error goes once the plugin answers');
  assert(!byTest('state') && !byTest('load').disabled, 'the chip goes too, and Load project is on again');
`);

test('Portuguese from the host language', `
  await ready();
  assert(text(byTest('embed-empty')).includes('Nenhum projeto carregado'), 'pt-BR title: ' + text(byTest('embed-empty')));
  eq(document.documentElement.lang, 'pt-BR', 'document language');
`, { lang: 'pt_BR' });

for (const [lang, host, title] of [['es', 'es', 'Ningún proyecto cargado'], ['de', 'de', 'Kein Projekt geladen'], ['zh-CN', 'zh_CN', '未加载项目'], ['pl', 'pl_PL', 'Nie wczytano projektu'], ['ru', 'ru_RU', 'Проект не загружен']]) {
  test(`${lang} from the host language, with no English left on the main screens`, `
  const english = () => ENGLISH.filter(s => document.body.innerText.includes(s));
  await ready();
  assert(text(byTest('embed-empty')).includes(${JSON.stringify(title)}), 'title: ' + text(byTest('embed-empty')));
  eq(document.documentElement.lang, '${lang}', 'document language');
  eq(english(), [], 'empty state');
  await loaded();
  await place(PLAN);
  await click(byTest('add'));
  await settle();
  eq(english(), [], 'a pocket placed and staged');
  assert(!document.body.innerText.includes('6x3 magnet'), 'the insert label is translated');
  await tab('settings');
  await settle();
  eq(english(), [], 'settings');
`, { lang: host });
}

test('Russian, the longest labels, fits a narrow window: every button holds its label, nothing overflows', `
  const fits = where => {
    for (const b of qa('button').filter(b => b.getClientRects().length && text(b))) assert(b.scrollWidth <= b.clientWidth + 1, where + ': label fits its button: ' + text(b));
    assert(document.documentElement.scrollWidth <= document.documentElement.clientWidth, where + ': nothing wider than the window');
  };
  await loaded();
  await place(PLAN);
  await click(byTest('add'));
  await settle();
  fits('embed');
  await tab('settings');
  await settle();
  fits('settings');
`, { width: 480, lang: 'ru_RU' });

test('German decimals: "1.5" typed or pasted into a millimetre field is one and a half, not 15', `
  await ready();
  await tab('settings');
  const field = q('#set-cover_magnet');
  await type(field, '1.5'); field.blur(); await settle();
  eq(field.value, '1,5 mm', 'typed with a point');
  await type(field, '2,5'); field.blur(); await settle();
  eq(field.value, '2,5 mm', 'typed with a comma');
  field.focus(); field.select();
  const data = new DataTransfer(); data.setData('text/plain', '0.8');
  field.dispatchEvent(new ClipboardEvent('paste', { clipboardData: data, bubbles: true, cancelable: true }));
  field.blur(); await settle();
  eq(field.value, '0,8 mm', 'pasted with a point');
  // saved as it changes: answer each save as the plugin would, until the pasted value is the one sent
  const seen = new Set();
  for (;;) {
    await until(() => cmds('settings.save').some(m => !seen.has(m.id)), 'a save');
    const m = cmds('settings.save').find(x => !seen.has(x.id));
    seen.add(m.id);
    if (m.args.settings.cover_magnet === 0.8) break;
    await reply(m, {...SETTINGS, ...m.args.settings});
  }
`, { lang: 'de', intl: 'de-DE' });

test('Chinese input: a full-width 。 or ． typed into a millimetre field is the decimal point', `
  await ready();
  await tab('settings');
  const field = q('#set-cover_magnet');
  await type(field, '1。5'); field.blur(); await settle();
  eq(field.value, '1.5 mm', 'typed 。');
  await type(field, '2．5'); field.blur(); await settle();
  eq(field.value, '2.5 mm', 'typed ．');
`, { lang: 'zh_CN', intl: 'zh-CN' });

test('where a WebView cannot build a paste event, the field keeps its own paste', `
  await ready();
  await tab('settings');
  const field = q('#set-cover_magnet');
  window.DataTransfer = function () { throw new TypeError('Illegal constructor'); };
  field.focus(); field.select();
  const paste = new Event('paste', { bubbles: true, cancelable: true });
  paste.clipboardData = { getData: () => '0.8' };   // needs rewriting for de, so the directive tries to build its event
  field.dispatchEvent(paste);   // an exception in a listener would show in the page probe (window error)
  assert(paste.defaultPrevented, 'InputNumber took the paste, nothing was swallowed');
  field.blur(); await settle();
  eq(field.value, '8,0 mm', 'InputNumber read it as it always did (the point is a group sign in German)');
`, { lang: 'de', intl: 'de-DE' });

test('Spanish decimals in a custom size: "2.5" typed is two and a half', `
  await loaded();
  await custom();
  await type(q('#f-d'), '2.5'); q('#f-d').blur(); await settle();
  eq(q('#f-d').value, '2,5 mm', 'shown with a comma');
  await place(null);
  eq(last('cmd', 'pocket.plan').args.custom.d, 2.5, 'sent as two and a half');
`, { lang: 'es', intl: 'es-ES' });

test('icons come from the shared set; the bar carries the brand mark', `
  await ready();
  eq(qa('.oui-appbar [role=tab] svg.oui-icon').length, 2, 'tab icons drawn');
  const mark = q('.oui-appbar-mark img');
  await mark.decode();
  eq([mark.naturalWidth, mark.naturalHeight], [40, 40], 'the embedded tab icon');
  eq([mark.width, mark.height], [26, 26], 'the mark fills the app bar tile');
  assert(mark.title.includes('0.1.0'), 'the mark shows the plugin version on hover');
  assert(q('[data-test=load] svg.oui-icon'), 'the primary action carries its icon');
  eq(q('[data-test=embed-empty] img').naturalWidth > 0, true, 'the illustration is in the page');
  assert(!q('#embedder-icons') && !document.documentElement.innerHTML.includes('__ICONS__'), 'no icon map is injected any more');
`);

test('the embedded typeface loads under the page policy', `
  await ready();
  await document.fonts.ready;
  assert(document.fonts.check('13px Manrope'), 'Manrope is available');
  assert(getComputedStyle(document.body).fontFamily.startsWith('Manrope'), 'and is the page font: ' + getComputedStyle(document.body).fontFamily);
  eq(getComputedStyle(document.body).fontSize, '13px', 'body size');
`);

test('theme follows the host colour while the page runs', `
  const root = document.documentElement;
  root.style.setProperty('--orca-bg', '#f4f4f4');
  await until(() => !root.classList.contains('orca-dark'), 'light', 15000);
  root.style.setProperty('--orca-bg', '#151515');
  await until(() => root.classList.contains('orca-dark'), 'dark after the host changed', 15000);
  eq(getComputedStyle(document.body).backgroundColor, 'rgb(36, 36, 40)', "dark palette background: OrcaSlicer's grey, not tinted");
  eq(document.documentElement.dataset.orcaUiAccent, 'teal', 'Embedder accent');
  eq(getComputedStyle(q('.oui-appbar')).backgroundColor, 'rgb(45, 45, 49)', 'the bar is neutral');
  eq(getComputedStyle(q('.oui-appbar-mark')).backgroundColor, 'rgba(0, 0, 0, 0)', 'no second tile behind the mark');
  root.style.setProperty('--orca-bg', '#f4f4f4');
  await until(() => !root.classList.contains('orca-dark'), 'light again', 15000);
  eq(getComputedStyle(document.body).backgroundColor, 'rgb(240, 240, 240)', 'light palette background');
  eq(getComputedStyle(q('.oui-appbar')).backgroundColor, 'rgb(255, 255, 255)', 'neutral bar');
  eq(getComputedStyle(q('.oui-appbar-mark')).backgroundColor, 'rgba(0, 0, 0, 0)', 'transparent surround in both themes');
`);

test('load shows the progress of reading the project', `
  await ready();
  await click(byTest('load'));
  await until(() => last('cmd', 'project.load'), 'load sent');
  eq(last('cmd', 'project.load').args, {}, 'load has no arguments');
  assert(text(byTest('loading')).includes('Exporting'), 'exporting first: ' + text(byTest('loading')));
  await post({type: 'progress', job: 'j1', stage: 'meshes', done: 1, total: 3});
  assert(text(byTest('loading')).includes('1 of 3'), 'progress text: ' + text(byTest('loading')));
  eq(q('[data-test=loading] [role=progressbar]').getAttribute('aria-valuenow'), '33', 'progress bar');
  await reply(last('cmd', 'project.load'), PROJECT);
  assert(!byTest('loading'), 'progress gone');
  eq(text(byTest('project-name')), 'cube', 'project name');
  eq(text(byTest('project')), 'cube · plate 1 of 2 · 2 objects', 'project line in the bar');
  assert(!byTest('state'), 'a loaded project has no state chip: the project line says it');
`);

test('meshes are pulled one chunk at a time, for the selected object only', `
  await loaded();
  const asked = cmds('mesh.chunk').map(m => m.args);
  eq(asked.map(a => a.kind + a.i), ['pos0', 'pos1', 'idx0', 'idx1', 'idx2'], 'chunk order');
  eq(asked[0], {job: 'j1', object: 0, part: 0, kind: 'pos', i: 0}, 'chunk request shape');
  assert(asked.every(a => a.object === 0), 'only the selected object');
`);

test('placing sends a plan request; the preview is listed and staged with its pause', `
  await loaded();
  const m = await place(PLAN);
  const a = m.args;
  eq([a.job, a.object, a.part, a.mode, a.preset], ['j1', 0, 0, 'embedded', 'magnet-disc-6x3'], 'plan arguments');
  assert(a.tri === 2 || a.tri === 3, 'top triangle: ' + a.tri);
  assert(Math.abs(a.point[0] - 100) < 1e-3 && Math.abs(a.point[1] - 100) < 1e-3 && Math.abs(a.point[2] - 20) < 1e-3, 'point at the top centre: ' + a.point);
  eq(Object.keys(a).sort(), ['job', 'mode', 'object', 'part', 'point', 'preset', 'tri'], 'no unset options sent');
  assert(text(byTest('plan-pause')).includes('19'), 'pause shown: ' + text(byTest('plan')));
  assert(!q('#em-plan-state').classList.contains('oui-on-band') && !q('#em-plan-state').dataset.tone, 'a planned pocket is a neutral block (ui-foundation 5: no accent fill)');
  assert(byTest('staged-empty') && byTest('apply').disabled && !byTest('summary'), 'nothing staged yet, and no "0 pockets" line');
  await click(byTest('add'));
  eq(rows('staged'), [['Ø6 × 3 mm disc', 'Cube · top · embedded · pause at Z 19.00 mm']], 'one row: the name, then where and how on its second line');
  eq(qa('[data-test=row-n]').map(text), ['1'], 'numbered, so two pockets alike can be told apart');
  eq(text(byTest('staged-count')), '1', 'count in the panel header');
  eq(text(q('#em-pauses-l')), 'The print will pause', 'pause heading');
  eq(qa('[data-test=pauses] li').map(text), ['Z 19.00 mm: insert 1 pc Ø6 × 3 mm disc'], 'pause summary');
  eq(text(byTest('summary')), '1 pocket to add. Apply writes a new copy.', 'what Apply will do; nothing about removals when there are none');
  assert(byTest('add').disabled && byTest('plan-empty'), 'Add waits for the next face');
  const again = await place(null);
  eq(again.args.others.length, 1, 'staged pockets go along for the proximity check');
`);

test('the plan names the pocket shape, its fit in the shape\'s own terms and how wide it is with its vents', `
  await loaded();
  await place(PLAN);
  const facts = () => Object.fromEntries(qa('[data-test=plan] dt').map(dt => [text(dt), text(dt.nextElementSibling)]));
  eq(facts()['Pocket size'], '6.40 mm across flats · 3.20 mm deep', 'a hexagon by its flats');
  eq(text(byTest('plan-shape')), 'Hexagon · corners vent air and glue', 'a disc sits in a hexagon');
  eq(facts()['With vents'], '7.39 × 6.40 mm', 'corner to corner, flat to flat');
  eq(text(byTest('plan-outer')), '7.39 × 6.40 mm', 'the same cell by its hook');
  await place({...PLAN, shape: 'rectangle', size: [10.4, 5.4, 2.2], outer: [11.4, 6.4], label: '10x5x2 magnet'});
  eq([text(byTest('plan-shape')), text(byTest('plan-size')), text(byTest('plan-outer'))],
    ['Rectangle · corner vents for air and glue', '10.40 × 5.40 mm · 2.20 mm deep', '11.40 × 6.40 mm'], 'a block gets corner vents');
  await place({...PLAN, shape: 'square', size: [6.4, 6.4, 3.2], outer: [7.4, 7.4]});
  eq([text(byTest('plan-shape')), text(byTest('plan-size'))], ['Square · corner vents for air and glue', '6.40 mm sides · 3.20 mm deep'], 'a square by its side');
  await place({...PLAN, shape: 'circle', size: [6.4, 6.4, 3.2], outer: [6.41, 6.41]});
  eq([text(byTest('plan-shape')), text(byTest('plan-size'))], ['Circle · no vents', 'Ø6.40 mm · 3.20 mm deep'], 'a circle by its diameter');
  await place({...PLAN, shape: 'circle', mode: 'open', size: [6.4, 6.4, 4.2], depth: 3.2});
  eq(text(byTest('plan-size')), 'Ø6.40 mm · 3.20 mm deep', 'the opening ends at the part surface');
  assert(!byTest('plan-outer'), 'a circle has no vents to add');
  await place({...PLAN, face: 'side', shape: 'slot', size: [6.4, 3.4, 6.2], outer: [7.4, 3.9]});
  eq([text(byTest('plan-shape')), text(byTest('plan-outer'))], ['Slot · corner vents for air and glue', '7.40 × 3.90 mm'], 'an insert on edge too');
  const {shape, outer, ...plain} = PLAN;
  await place(plain);
  assert(byTest('plan-pause') && !byTest('plan-shape') && !byTest('plan-outer'), 'a plan without them shows the rest');
`);

test('the pocket shape starts at the insert\'s own, a pick is planned and kept per preset', `
  const saved = {...SETTINGS, pocket_shapes: {'nfc-sticker-25': 'circle'}};
  await until(() => last('cmd', 'hello'), 'hello sent');
  await reply(last('cmd', 'hello'), {version: '0.1.0', settings: saved});
  await until(() => last('cmd', 'presets.list'), 'presets asked');
  await reply(last('cmd', 'presets.list'), PRESETS);
  await click(byTest('load'));
  await until(() => last('cmd', 'project.load'), 'load sent');
  await reply(last('cmd', 'project.load'), PROJECT);
  await serveChunks(5);
  const picked = () => qa('[data-test=pocket-shape] button').filter(b => b.getAttribute('aria-pressed') === 'true').map(text);
  eq(qa('[data-test=pocket-shape] button').map(text), ['Circle', 'Hexagon', 'Square', 'Rectangle'], 'four shapes, each named');
  eq(qa('[data-test=pocket-shape] button svg').length, 4, 'and each drawn');
  eq(picked(), ['Hexagon'], 'a disc starts in a hexagon');
  eq(text(q('#cut-help')), 'Hexagon for this insert unless you pick another. A pick is kept for its preset.', 'the default said');
  assert(q('#cut-help').closest('.oui-hint-bubble[role=tooltip]') && q('.em-form .oui-hint-btn[aria-label="Pocket shape"]'), 'what the picker does is behind its (i), not a line under it');
  eq(q('[data-test=pocket-shape]').getAttribute('aria-labelledby'), 'cut-l', 'labelled');
  const first = await place(PLAN);
  assert(!('pocket_shape' in first.args), 'the default is not sent');
  const before = cmds('pocket.plan').length;
  const square = qa('[data-test=pocket-shape] button').find(b => text(b) === 'Square');
  square.focus();
  assert(document.activeElement === square, 'a shape takes the keyboard focus');
  await click(square);
  await until(() => cmds('pocket.plan').length > before, 'the new shape is planned');
  eq(last('cmd', 'pocket.plan').args.pocket_shape, 'square', 'sent as pocket_shape');
  await reply(last('cmd', 'pocket.plan'), {...PLAN, shape: 'square'});
  await until(() => last('cmd', 'settings.save'), 'kept for the preset');
  eq(last('cmd', 'settings.save').args.settings.pocket_shapes, {'magnet-disc-6x3': 'square'}, 'only the pick: the plugin keeps the others, those of another window too');
  await reply(last('cmd', 'settings.save'), {...saved, pocket_shapes: {'nfc-sticker-25': 'circle', 'magnet-disc-6x3': 'square'}});
  eq(picked(), ['Square'], 'shown as picked');
  eq(toasts().length, 0, 'kept quietly');
  const n = cmds('settings.save').length;
  const button = name => qa('[data-test=pocket-shape] button').find(b => text(b) === name);
  await click(button('Circle'));
  await click(button('Rectangle'));
  await until(() => cmds('settings.save').length === n + 1, 'the first quick pick is saved');
  eq(last('cmd', 'settings.save').args.settings.pocket_shapes['magnet-disc-6x3'], 'circle', 'first the first');
  await reply(last('cmd', 'settings.save'), {...saved, pocket_shapes: {'nfc-sticker-25': 'circle', 'magnet-disc-6x3': 'circle'}});
  await until(() => cmds('settings.save').length === n + 2, 'the second quick pick is not lost');
  eq(last('cmd', 'settings.save').args.settings.pocket_shapes, {'magnet-disc-6x3': 'rectangle'}, 'then the newest');
  await reply(last('cmd', 'settings.save'), {...saved, pocket_shapes: {'nfc-sticker-25': 'circle', 'magnet-disc-6x3': 'rectangle'}});
  await sleep(100);
  eq(cmds('settings.save').length, n + 2, 'and nothing more');
  eq(picked(), ['Rectangle'], 'the newest shown');
`);

test('embedded on a side face the shape picker is off and says why; Open turns it back on', `
  await loaded();
  await place({...PLAN, face: 'side', shape: 'slot', size: [6.4, 3.4, 6.2], outer: [7.4, 3.9]});
  assert(qa('[data-test=pocket-shape] button').every(b => b.disabled), 'every shape off');
  eq(text(byTest('pocket-shape-slot')), 'The slot follows the wall. Shape and rotation apply to flat faces and open pockets.', 'why');
  assert(q('#f-spin').disabled, 'fixed slot orientation');
  assert(!byTest('pocket-shape-slot').closest('.oui-hint-bubble'), 'why the picker is off stays on screen');
  eq(q('[data-test=pocket-shape]').getAttribute('aria-describedby'), 'cut-help', 'the note describes the picker');
  const before = cmds('pocket.plan').length;
  await click(qa('[data-test=mode] button').find(b => text(b) === 'Open'));
  await until(() => cmds('pocket.plan').length > before, 'Open is planned');
  await reply(last('cmd', 'pocket.plan'), {...PLAN, mode: 'open', face: 'side'});
  assert(qa('[data-test=pocket-shape] button').every(b => !b.disabled) && !byTest('pocket-shape-slot'), 'an open pocket takes any shape');
  assert(!q('#f-spin').disabled, 'open rotation is back');
  eq(cmds('settings.save').length, 0, 'nothing stored');
`);

test('a preset chosen before the settings came takes its kept shape once hello answers', `
  await until(() => last('cmd', 'hello'), 'hello sent');
  await fail(last('cmd', 'hello'), {code: 'internal', detail: 'boom'});
  await until(() => last('cmd', 'presets.list'), 'presets asked');
  await reply(last('cmd', 'presets.list'), PRESETS);
  await until(() => byTest('hello-retry'), 'a way to try again');
  const n = cmds('hello').length;
  await click(byTest('hello-retry'));
  await until(() => cmds('hello').length > n, 'hello again');
  await reply(last('cmd', 'hello'), {version: '0.1.0', settings: {...SETTINGS, pocket_shapes: {'magnet-disc-6x3': 'circle'}}});
  await click(byTest('load'));
  await until(() => last('cmd', 'project.load'), 'load sent');
  await reply(last('cmd', 'project.load'), PROJECT);
  await serveChunks(5);
  eq(qa('[data-test=pocket-shape] button').filter(b => b.getAttribute('aria-pressed') === 'true').map(text), ['Circle'], 'the kept shape');
`);

// The object index selects a build item. Its model id is the identity shared by copies.
const lids = `
  const lid = (i, id, extra) => object(i, {name: 'Tampa', id, ...extra});
  const pair = [lid(0, '3'), lid(1, '3', {instance: 1})];
  const modes = () => qa('[data-test=mode] button');
  const openProject = async project => {
    await ready(); await click(byTest('load'));
    await reply(last('cmd', 'project.load'), {...PROJECT, existing: [], ...project});
    await serveChunks(5);
  };
`;

test('object targets: incompatible copies block both modes before a pick, even with a plate block', lids + `
  // Same orientation but scales 1 and 1.5: only the host knows why the transforms are incompatible.
  await openProject({blocks: ['raft'], objects: pair.map(o => ({...o, embedded_block: 'raft', blocked_for_both: 'instances_differ'}))});
  const note = text(byTest('embedded-block'));
  assert(note.includes('scale') && !/tilt|Use Open/.test(note), 'transform reason, no invented tilt: ' + note);
  assert(modes().length === 2 && modes().every(b => b.disabled), 'neither mode works');
  assert(!text(byTest('blocks')).includes('Open pockets still work'), 'plate banner does not contradict the object');
  assert(byTest('add').disabled && byTest('fallback-place').disabled && byTest('auto-fridge-auto').disabled, 'no placement on this object');
  eq(cmds('pocket.plan').length, 0, 'no pick needed');
`);

test('object targets: an invalid transform does not hide a viable Open on another plate', lids + `
  await openProject({objects: [lid(0, '3', {blocked_for_both: 'invalid_transform'}),
    lid(1, '4', {blocked_for_both: null, embedded_block: 'instances_other_plate'})]});
  assert(text(byTest('embedded-block')).includes('invalid') && modes().every(b => b.disabled), 'invalid transform explained');
  await choose(byTest('object'), 'Tampa #4');
  await serveChunks(5);
  eq(modes().map(b => b.disabled), [true, false], 'only Embedded disabled');
  assert(text(byTest('embedded-block')).includes('another plate') && text(byTest('embedded-block')).includes('Use Open'), 'offer Open');
  const m = await place({...PLAN, mode: 'open', pause_z: null});
  eq([m.args.object, m.args.mode], [1, 'open'], 'the chosen second object in Open');
  assert(!byTest('add').disabled, 'can add it');
`);

for (const mode of ['embedded', 'open']) test('object targets: older host reports the block in the ' + mode + ' plan', lids + `
  await loaded({...PROJECT, objects: pair});
  if ('${mode}' === 'open') await click(modes()[1]);
  await place({mode: '${mode}', blocked: {code: 'instances_differ', detail: 'host text'}, preview: null});
  const note = text(byTest('embedded-block'));
  assert(modes().every(b => b.disabled) && note.includes('scale') && !/tilt|Use Open|host text/.test(note), note);
  assert(text(byTest('plan-blocked')).includes('scale') && byTest('add').disabled, 'explained by the plan too');
`);

test('object targets: equal names have stable ids in selection, review, hold advice and omissions', lids + `
  await loaded({...PROJECT, objects: [lid(0, '3'), lid(1, '4'), object(2, {name: 'Base', id: '5'})], existing: []});
  await click(byTest('object'));
  eq(qa('[role=option]').map(text), ['Tampa #3', 'Tampa #4', 'Base'], 'only ambiguous names get ids');
  await click(qa('[role=option]')[0]);
  await click(q('#f-fridge-all')); await click(byTest('auto-fridge-1'));
  const args = {object: 0, part: 0, tri: 0, point: [110,110,0], mode: 'embedded', preset: 'magnet-disc-6x3', fridge: true};
  await reply(last('cmd','pocket.auto_fridge'), {count: 1, short: true, items: [{args, plan: {...PLAN, warnings: ['hold_uncertain']}}],
    skipped: [{object: 1, name: 'Tampa', code: 'cut_object'}]});
  await until(() => toasts().length, 'skipped object');
  assert(toasts().some(t => toastText(t).includes('Tampa #4') && toastText(t).includes('connector')), 'the omitted object and why');
  assert(text(byTest('hold-warnings')).includes('Tampa #3'), 'hold advice for the placed object');
  assert(rows('staged')[0][1].startsWith('Tampa #3 ·') && !text(byTest('staged')).includes('shared'), 'different objects');
`);

test('object targets: shared pocket names the source and scope before addition, removal and undo', lids + `
  const old = {...PROJECT.existing[0], id: '3:9', kind: 'magnet', object: 0, object_name: 'Tampa', object_id: '3', instance: 0, copies: 2, point: [100,110,17]};
  await loaded({...PROJECT, objects: pair, existing: [old]});
  eq(text(byTest('project')), 'cube · plate 1 of 2 · 1 object', 'two instances of one object');
  assert(!byTest('auto-fridge-all'), 'one object, even for automatic placement');
  const bin = () => document.getElementById('rm-3:9');
  const shared = (s, copy) => s.includes('Tampa (copy ' + copy + ')') && /shared/i.test(s) && s.includes('2 copies on this plate');
  assert(shared(text(byTest('existing')), 1) && shared(bin().getAttribute('aria-label'), 1), 'visible and accessible before removal');
  await choose(byTest('object'), 'Tampa (copy 2)'); await serveChunks(5);
  const m = await place({...PLAN, copies: 2});
  assert(shared(text(byTest('object').closest('.oui-field')), 2), 'shared target before Add');
  await click(byTest('add')); await click(bin());
  assert(shared(text(byTest('staged')), 2) && shared(text(byTest('existing')), 1), 'both sources survive review');
  assert(shared(bin().getAttribute('aria-label'), 1) && text(byTest('summary')).includes('1 pocket to add and 1 pocket to remove'), 'undo and pocket counts');
  eq(qa('[data-test=inserts] li').map(text), ['2 Ø6 × 3 mm disc'], 'two physical inserts after removal');
  await click(bin()); eq(qa('[data-test=inserts] li').map(text), ['4 Ø6 × 3 mm disc'], 'undo restores both inserts');
  await click(bin()); await click(byTest('apply'));
  const applied = last('cmd','project.apply').args;
  eq([applied.pockets.map(x => x.object), applied.remove, m.args.object], [[1], ['3:9'], 1], 'one change each, original index and id');
`);

test('object targets: same name and copies together, without assuming that every copy prints', lids + `
  await loaded({...PROJECT, objects: [...pair, lid(2, '4')], existing: []});
  await click(byTest('object'));
  eq(qa('[role=option]').map(text), ['Tampa #3 (copy 1)', 'Tampa #3 (copy 2)', 'Tampa #4'], 'names and copies are independent');
  await click(qa('[role=option]')[0]);
  await place({...PLAN, copies: 1}); await click(byTest('add'));
  assert(text(byTest('staged')).includes('2 copies on this plate'), 'shared geometry');
  eq(qa('[data-test=inserts] li').map(text), ['1 Ø6 × 3 mm disc'], 'host supplied one printable copy');
  await choose(byTest('object'), 'Tampa #4'); await serveChunks(5);
  assert(!/shared/i.test(text(byTest('object').closest('.oui-field'))), 'no spill to the namesake');
  assert(text(byTest('staged')).includes('Tampa #3 (copy 1)'), 'the row keeps its own source');
`);

test('object targets: retained model id without a source never invents a copy or a printable count', lids + `
  const old = {...PROJECT.existing[0], id: '3:9', object_name: 'Tampa', object_id: '3', copies: 0};
  await loaded({...PROJECT, objects: [...pair, lid(2, '4')], existing: [old]});
  const bin = document.getElementById('rm-3:9');
  for (const s of [text(byTest('existing')), bin.getAttribute('aria-label')]) {
    assert(s.includes('Tampa #3') && s.includes('2 copies on this plate') && !s.includes('(copy '), 'only known scope: ' + s);
  }
  assert(!byTest('inserts') && !byTest('pauses'), 'zero printable copies');
  await click(bin); await click(byTest('apply'));
  eq(last('cmd', 'project.apply').args.remove, ['3:9'], 'one removal, no extra prompt');
`);

test('object targets: a 3D pick on a blocked object cannot plan, another object still works', lids + `
  await loaded3d({...PROJECT, objects: [lid(0, '3', {blocked_for_both: 'invalid_transform'}), lid(1, '4')], existing: []});
  assert(text(byTest('viewer')).includes('Tampa #3') && !q('.em-hint'), 'the blocked view is named');
  eq(await clickAt(TOP_A), null, 'no plan on the blocked target');
  await choose(byTest('object'), 'Tampa #4'); await serveChunks(5);
  await until(() => text(q('[data-test=viewer] .oui-panel-meta')).includes('mm'), 'second view');
  assert(text(byTest('viewer')).includes('Tampa #4') && modes().every(b => !b.disabled), 'mode state follows the target');
  eq((await place3d(TOP_A)).args.object, 1, 'the second target can be planned');
`, {gl: true});

for (const [lang, scale, invalid, shared, both] of [
  ['en', 'scales', 'invalid', 'Shared pocket', 'Neither Embedded nor Open'],
  ['pt_BR', 'escalas', 'inválida', 'Bolso compartilhado', 'Embutido e Aberto estão indisponíveis'],
  ['es', 'escalas', 'no válida', 'Alojamiento compartido', 'Ni Incrustado ni Abierto'],
  ['de', 'Skalierung', 'ungültig', 'Gemeinsame Tasche', 'Eingebettet und Offen'],
  ['zh_CN', '缩放比例', '无效', '共用凹槽', '内嵌和外露均不可用'],
  ['pl_PL', 'skale', 'nieprawidłowe', 'Wspólna kieszeń', 'Oba tryby są niedostępne'],
  ['ru_RU', 'масштаб', 'недопустимое', 'Общий карман', 'Оба режима недоступны'],
]) test('object targets: copy scope and both transform reasons in ' + lang, lids + `
  const copies = pair.map(o => ({...o, blocked_for_both: 'instances_differ'}));
  await openProject({objects: [...copies, lid(2, '4', {blocked_for_both: 'invalid_transform'})]});
  const note = () => text(byTest('embedded-block'));
  assert(note().includes('${scale}') && note().includes('${both}'), 'scaling: ' + note());
  assert(modes().every(b => b.disabled && b.getAttribute('aria-pressed') !== 'true'), 'no selected alternative');
  const field = text(byTest('object').closest('.oui-field'));
  assert(field.includes('Tampa #3') && field.includes('${shared}') && field.includes('2'), field);
  await choose(byTest('object'), 'Tampa #4'); await serveChunks(5);
  assert(note().includes('${invalid}') && note().includes('${both}'), 'invalid transform: ' + note());
  assert(!document.body.innerText.includes('invalid_transform') && !document.body.innerText.includes('{reason}'), 'no raw key or placeholder');
  assert(document.documentElement.scrollWidth <= document.documentElement.clientWidth, 'no horizontal overflow');
`, {lang, width: 420});

test('a blocked embedded plan says why and offers Open', `
  await loaded();
  await place({blocked: {code: 'tilted_face', detail: 'tilted'}, preview: null, mode: 'embedded'});
  assert(text(byTest('plan-blocked')).includes('the face is tilted'), 'reason: ' + text(byTest('plan-blocked')));
  assert(text(byTest('embedded-block')).includes('Use Open'), 'mode hint: ' + text(byTest('embedded-block')));
  const embedded = qa('[data-test=mode] button').find(b => text(b) === 'Embedded');
  assert(embedded && embedded.disabled, 'Embedded disabled');
  assert(byTest('add').disabled, 'nothing to add');
  eq(byTest('add').getAttribute('aria-describedby'), 'em-plan-state', 'the disabled button points at the reason');
  assert(q('#em-plan-state').contains(byTest('plan-blocked')), 'which is the blocked plan');
`);

test('a project-level block shows the banner and starts in Open', `
  const blocked = {...PROJECT, blocks: ['by_object'], objects: [object(0, {embedded_block: 'by_object'})]};
  await loaded(blocked);
  assert(text(byTest('blocks')).includes('By object'), 'banner: ' + text(byTest('blocks')));
  assert(!byTest('embedded-block'), 'the reason is said once, in the banner');
  eq(byTest('mode').getAttribute('aria-describedby'), byTest('blocks').id, 'the disabled choice points at the banner');
  const m = await place(null);
  eq(m.args.mode, 'open', 'Open by default');
`);

test('a closed banner stays closed while its state holds and comes back when it changes', `
  const blocked = {...PROJECT, blocks: ['by_object'], objects: [object(0, {embedded_block: 'by_object'})]};
  await loaded(blocked);
  const close = q('[data-test=blocks] .oui-banner-close');
  eq(close.getAttribute('aria-label'), 'Close', 'the X is named');
  await click(close);
  assert(!byTest('blocks'), 'closed');
  await click(byTest('reload'));
  await until(() => cmds('project.load').length === 2, 'loads again');
  await reply(last('cmd', 'project.load'), blocked);
  await settle();
  assert(!byTest('blocks'), 'the same project with the same block: still closed');
  await click(byTest('reload'));
  await until(() => cmds('project.load').length === 3, 'loads a third time');
  await reply(last('cmd', 'project.load'), {...blocked, job: 'j2', blocks: ['by_object', 'raft']});
  await until(() => byTest('blocks'), 'another block: the banner is back');
`);

test('a closed banner shows again after its condition clears and returns (same key)', `
  const blocked = {...PROJECT, blocks: ['by_object'], objects: [object(0, {embedded_block: 'by_object'})]};
  await loaded(blocked);
  await click(q('[data-test=blocks] .oui-banner-close'));
  assert(!byTest('blocks'), 'closed');
  await click(byTest('reload'));
  await until(() => cmds('project.load').length === 2, 'loads again');
  await reply(last('cmd', 'project.load'), PROJECT);
  await until(() => !byTest('blocks') && byTest('mode'), 'the block is gone');
  await click(byTest('reload'));
  await until(() => cmds('project.load').length === 3, 'loads a third time');
  await reply(last('cmd', 'project.load'), blocked);
  await until(() => byTest('blocks'), 'the same block back: the banner shows again');
`);

test('the start error stays until the plugin answers: it cannot be closed while Load project is off', `
  await until(() => last('cmd', 'hello'), 'hello sent');
  await fail(last('cmd', 'hello'), {code: 'internal', detail: 'boom'});
  assert(byTest('hello-error') && !q('[data-test=hello-error] .oui-banner-close'), 'no close button');
  await click(byTest('hello-retry'));
  await until(() => cmds('hello').length === 2, 'asks again');
  await fail(last('cmd', 'hello'), {code: 'internal', detail: 'boom again'});
  assert(byTest('hello-error') && byTest('load').disabled, 'the same failure again: still said, Load still off');
  eq(q('[data-test=hello-error] .oui-details-text').textContent.trim(), 'internal: boom again', 'the details are those of the last failure');
`);

test('while Apply writes the copy the pockets cannot be changed: what was sent is what the copy holds', `
  await loaded();
  await place(PLAN);
  await click(byTest('add'));
  await click(byTest('apply'));
  await until(() => last('cmd', 'project.apply'), 'apply sent');
  // real mouse clicks: a hand reaches only what is not inert
  const hand = async el => { const r = el.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
    await pointer('mouseMoved', x, y); await pointer('mousePressed', x, y); await pointer('mouseReleased', x, y); await settle(); };
  await hand(btn('Remove 1 · Ø6 × 3 mm disc'));
  await hand(qa('.oui-listrow-pick')[0]);
  eq([text(byTest('staged-count')), qa('[data-test=staged] li').some(li => li.hasAttribute('data-selected'))], ['1', false], 'no change while the copy is written');
  assert(byTest('preset').closest('[inert]') && byTest('auto-fridge').closest('[inert]'), 'the form and the auto pockets wait too');
  await fail(last('cmd', 'project.apply'), {code: 'write_failed', detail: 'disk full'});
  assert(!byTest('staged').closest('[inert]') && !byTest('preset').closest('[inert]'), 'a failed Apply gives them back');
  await hand(btn('Remove 1 · Ø6 × 3 mm disc'));
  eq(text(byTest('staged-count')), '0', 'and they change again');
`);

test('Apply waits for auto pockets on their way, and a preset cannot be deleted while Apply writes', `
  await until(() => last('cmd', 'hello'), 'hello sent');
  await reply(last('cmd', 'hello'), {version: '0.1.0', settings: SETTINGS});
  await until(() => last('cmd', 'presets.list'), 'presets asked');
  await reply(last('cmd', 'presets.list'), {...PRESETS, user: [{id: 'user-1', name: 'Big', kind: 'magnet', shape: 'disc', d: 12, t: 3, builtin: false}]});
  await click(byTest('load'));
  await until(() => last('cmd', 'project.load'), 'load sent');
  await reply(last('cmd', 'project.load'), PROJECT);
  await serveChunks(5);
  await until(() => !byTest('fallback-place').disabled, 'meshes ready');
  await place(PLAN);
  await click(byTest('add'));
  await click(byTest('auto-fridge-2'));
  await until(() => last('cmd', 'pocket.auto_fridge'), 'auto_fridge sent');
  assert(byTest('apply').disabled, 'Apply waits for the auto pockets');
  const p1 = {object: 0, part: 0, tri: 0, point: [104, 110, 0], preset: 'magnet-disc-6x3', mode: 'embedded'};
  await reply(last('cmd', 'pocket.auto_fridge'), {count: 1, items: [{args: p1, plan: {...PLAN, face: 'bottom', pause_z: 3.8, point: [104, 110, 0]}}]});
  await until(() => !byTest('apply').disabled, 'their answer came: Apply is on');
  await click(byTest('apply'));
  await until(() => last('cmd', 'project.apply'), 'apply sent');
  eq(last('cmd', 'project.apply').args.pockets.length, 2, 'the auto pocket is written with the other');
  await tab('settings');
  assert(btn('Delete Big').disabled, 'no preset delete while Apply may still read it');
  await fail(last('cmd', 'project.apply'), {code: 'write_failed', detail: 'disk full'});
  await until(() => !btn('Delete Big').disabled, 'Apply answered: delete is back');
`);

test('Apply waits while a settings change plans the staged pockets again', `
  await loaded();
  await place(PLAN);
  await click(byTest('add'));
  await tab('settings');
  const field = q('#set-cover_magnet');
  await type(field, '1.5'); field.blur(); await settle();
  await until(() => last('cmd', 'settings.save'), 'saved');
  const before = cmds('pocket.plan').length;
  await reply(last('cmd', 'settings.save'), {...SETTINGS, ...last('cmd', 'settings.save').args.settings});
  await until(() => cmds('pocket.plan').length > before, 'the staged pocket is planned again');
  await tab('embed');
  assert(byTest('apply').disabled, 'Apply waits: the replan may drop the row');
  await reply(last('cmd', 'pocket.plan'), PLAN);
  await until(() => !byTest('apply').disabled, 'planned: Apply is on');
`);

test('Apply waits for a settings change from its first keystroke: the pause before saving, the save, the replan', `
  await loaded();
  await place(PLAN);
  await click(byTest('add'));
  assert(!byTest('apply').disabled, 'Apply is on before the change');
  await tab('settings');
  const saves = cmds('settings.save').length;
  const field = q('#set-cover_magnet');
  await type(field, '1.5'); field.blur();
  await tab('embed');
  assert(byTest('apply').disabled, 'Apply waits while the change is still to be saved');
  await until(() => cmds('settings.save').length > saves, 'saved after the pause');
  assert(byTest('apply').disabled, 'Apply waits while the save is out');
  const before = cmds('pocket.plan').length;
  await reply(last('cmd', 'settings.save'), {...SETTINGS, ...last('cmd', 'settings.save').args.settings});
  await until(() => cmds('pocket.plan').length > before, 'the staged pocket is planned again');
  assert(byTest('apply').disabled, 'Apply waits for the replan');
  await reply(last('cmd', 'pocket.plan'), PLAN);
  await until(() => !byTest('apply').disabled, 'planned: Apply is on');
`);

test('two settings changes planned again side by side: the rows take the newer settings', `
  await loaded();
  await place(PLAN);
  await click(byTest('add'));
  await tab('settings');
  const field = q('#set-cover_magnet');
  const change = async (v) => {
    const saves = cmds('settings.save').length, plans = cmds('pocket.plan').length;
    await type(field, v); field.blur();
    await until(() => cmds('settings.save').length > saves, 'saved ' + v);
    await reply(last('cmd', 'settings.save'), {...SETTINGS, ...last('cmd', 'settings.save').args.settings});
    await until(() => cmds('pocket.plan').length > plans, 'planned again for ' + v);
    return last('cmd', 'pocket.plan');
  };
  const older = await change('1.5');
  const newer = await change('2');
  await reply(older, {...PLAN, pause_z: 11.1});
  await reply(newer, {...PLAN, pause_z: 22.2});
  await settle();
  await tab('embed');
  const row = text(byTest('staged'));
  assert(row.includes('22.20') && !row.includes('11.10'), 'the newer replan stands: ' + row);
  await until(() => !byTest('apply').disabled, 'both rounds done: Apply is on');
`);

test('Apply waits while a preset delete is on its way, then while the staged pockets are planned again', `
  await until(() => last('cmd', 'hello'), 'hello sent');
  await reply(last('cmd', 'hello'), {version: '0.1.0', settings: SETTINGS});
  await until(() => last('cmd', 'presets.list'), 'presets asked');
  await reply(last('cmd', 'presets.list'), {...PRESETS, user: [{id: 'user-1', name: 'Big', kind: 'magnet', shape: 'disc', d: 12, t: 3, builtin: false}]});
  await click(byTest('load'));
  await until(() => last('cmd', 'project.load'), 'load sent');
  await reply(last('cmd', 'project.load'), PROJECT);
  await serveChunks(5);
  await until(() => !byTest('fallback-place').disabled, 'meshes ready');
  await place(PLAN);
  await click(byTest('add'));
  assert(!byTest('apply').disabled, 'Apply is on');
  await tab('settings');
  await click(btn('Delete Big'));
  await yes();
  await until(() => last('cmd', 'presets.delete'), 'delete sent');
  await tab('embed');
  assert(byTest('apply').disabled, 'Apply waits while the delete is out');
  const before = cmds('pocket.plan').length;
  await reply(last('cmd', 'presets.delete'), {user: []});
  await until(() => cmds('pocket.plan').length > before, 'the staged pocket is planned again');
  assert(byTest('apply').disabled, 'Apply waits for the replan');
  await reply(last('cmd', 'pocket.plan'), PLAN);
  await until(() => !byTest('apply').disabled, 'Apply is on again');
`);

test('a retried settings save keeps Apply waiting until it is saved and the staged pockets are planned again', `
  await loaded();
  await place(PLAN);
  await click(byTest('add'));
  await tab('settings');
  const field = q('#set-cover_magnet');
  await type(field, '1.5'); field.blur();
  await until(() => last('cmd', 'settings.save'), 'saved');
  await fail(last('cmd', 'settings.save'), {code: 'internal', detail: 'locked'});
  await until(() => byTest('settings-failed'), 'the failure is said');
  await tab('embed');
  assert(!byTest('apply').disabled, 'nothing on its way after the failure: Apply is on');
  await tab('settings');
  await click(byTest('settings-retry'));
  await until(() => cmds('settings.save').length === 2, 'sent again');
  await tab('embed');
  assert(byTest('apply').disabled, 'Apply waits while the retried save is out');
  const before = cmds('pocket.plan').length;
  await reply(last('cmd', 'settings.save'), {...SETTINGS, ...last('cmd', 'settings.save').args.settings});
  await until(() => cmds('pocket.plan').length > before, 'the staged pocket is planned again');
  assert(byTest('apply').disabled, 'Apply waits for the replan');
  await reply(last('cmd', 'pocket.plan'), PLAN);
  await until(() => !byTest('apply').disabled, 'planned: Apply is on');
`);

test('a row removed while a preset delete plans the list again: the pockets made with it still go', `
  await until(() => last('cmd', 'hello'), 'hello sent');
  await reply(last('cmd', 'hello'), {version: '0.1.0', settings: SETTINGS});
  await until(() => last('cmd', 'presets.list'), 'presets asked');
  await reply(last('cmd', 'presets.list'), {...PRESETS, user: [{id: 'user-1', name: 'Big', kind: 'magnet', shape: 'disc', d: 12, t: 3, builtin: false}]});
  await click(byTest('load'));
  await until(() => last('cmd', 'project.load'), 'load sent');
  await reply(last('cmd', 'project.load'), PROJECT);
  await serveChunks(5);
  await until(() => !byTest('fallback-place').disabled, 'meshes ready');
  await place(PLAN);
  await click(byTest('add'));
  await place(PLAN);
  await click(byTest('add'));
  await choose(byTest('preset'), 'Big');
  await place({...PLAN, label: 'Big'});
  await click(byTest('add'));
  eq(rows('staged').length, 3, 'two of the default insert, one of Big');
  await tab('settings');
  await click(btn('Delete Big'));
  await yes();
  await until(() => last('cmd', 'presets.delete'), 'delete sent');
  await reply(last('cmd', 'presets.delete'), {user: []});
  await until(() => open('pocket.plan').length, 'the staged pockets planned again');
  await tab('embed');
  await click(btn('Remove 1 · Ø6 × 3 mm disc'));   // an unrelated row goes meanwhile
  eq(rows('staged').length, 2, 'removed');
  for (let k = 0; k < 5; k++) {   // made with Big: refused; the others plan
    for (const m of open('pocket.plan')) {
      answered.add(m.id);
      if (m.args.preset === 'user-1') await fail(m, {code: 'unknown_preset', detail: 'user-1'}); else await reply(m, PLAN);
    }
    await sleep(300);
  }
  eq(rows('staged').length, 1, 'the Big pocket is dropped too, the other default one stays');
  await until(() => !byTest('apply').disabled, 'Apply is on once that pass is done');
`);

test('a preset delete planned over by a settings change: the form still leaves the deleted preset', `
  await until(() => last('cmd', 'hello'), 'hello sent');
  await reply(last('cmd', 'hello'), {version: '0.1.0', settings: SETTINGS});
  await until(() => last('cmd', 'presets.list'), 'presets asked');
  await reply(last('cmd', 'presets.list'), {...PRESETS, user: [{id: 'user-1', name: 'Big', kind: 'magnet', shape: 'disc', d: 12, t: 3, builtin: false}]});
  await click(byTest('load'));
  await until(() => last('cmd', 'project.load'), 'load sent');
  await reply(last('cmd', 'project.load'), PROJECT);
  await serveChunks(5);
  await until(() => !byTest('fallback-place').disabled, 'meshes ready');
  await choose(byTest('preset'), 'Big');
  await place({...PLAN, label: 'Big'});
  await click(byTest('add'));
  await click(qa('.oui-listrow-pick')[0]);   // the Big pocket in hand
  await tab('settings');
  await click(btn('Delete Big'));
  await yes();
  await until(() => last('cmd', 'presets.delete'), 'delete sent');
  await reply(last('cmd', 'presets.delete'), {user: []});
  await until(() => open('pocket.plan').length, 'the staged pocket planned again');
  const saves = cmds('settings.save').length, plans = cmds('pocket.plan').length;
  const field = q('#set-cover_magnet');
  await type(field, '1.5'); field.blur();
  await until(() => cmds('settings.save').length > saves, 'saved');
  await reply(last('cmd', 'settings.save'), {...SETTINGS, ...last('cmd', 'settings.save').args.settings});
  await until(() => cmds('pocket.plan').length > plans, 'a newer round plans the list');
  for (let k = 0; k < 5; k++) {   // made with Big: refused; the others plan
    for (const m of open('pocket.plan')) {
      answered.add(m.id);
      if (m.args.preset === 'user-1') await fail(m, {code: 'unknown_preset', detail: 'user-1'}); else await reply(m, PLAN);
    }
    await sleep(300);
  }
  await tab('embed');
  eq(rows('staged').length, 0, 'the Big pocket is dropped');
  eq(text(byTest('preset')), 'Ø6 × 3 mm disc', 'the form falls back to the default preset');
`);

test('a failed settings save keeps the edit when the settings come again, and Retry still sends it', `
  await until(() => last('cmd', 'hello'), 'hello sent');
  await reply(last('cmd', 'hello'), {version: '0.1.0', settings: SETTINGS});
  await until(() => last('cmd', 'presets.list'), 'presets asked');
  await reply(last('cmd', 'presets.list'), {...PRESETS, user: [{id: 'user-1', name: 'Big', kind: 'magnet', shape: 'disc', d: 12, t: 3, builtin: false}]});
  await tab('settings');
  const field = q('#set-cover_magnet');
  await type(field, '1.5'); field.blur();
  await until(() => last('cmd', 'settings.save'), 'saved');
  await fail(last('cmd', 'settings.save'), {code: 'internal', detail: 'locked'});
  await until(() => byTest('settings-failed'), 'the failure is said');
  await click(btn('Delete Big'));   // its answer comes with the settings again
  await yes();
  await until(() => last('cmd', 'presets.delete'), 'delete sent');
  await reply(last('cmd', 'presets.delete'), {user: []});
  await settle();
  eq(q('#set-cover_magnet').value, '1.5 mm', 'the edit that failed to save stays in the form');
  await click(byTest('settings-retry'));
  await until(() => cmds('settings.save').length === 2, 'Try again sends it');
  eq(last('cmd', 'settings.save').args.settings.cover_magnet, 1.5, 'the edit');
  await fail(last('cmd', 'settings.save'), {code: 'internal', detail: 'locked'});
  await until(() => byTest('settings-failed'), 'failed again');
  await type(q('#set-cover_magnet'), '1'); q('#set-cover_magnet').blur();   // back to the saved value: nothing to save
  await until(() => !byTest('settings-failed') && !byTest('settings-retry'), 'no failure left over a form that has nothing to save');
`);

test('auto fridge pockets made with a preset deleted while they were worked out are planned again and dropped', `
  await until(() => last('cmd', 'hello'), 'hello sent');
  await reply(last('cmd', 'hello'), {version: '0.1.0', settings: SETTINGS});
  await until(() => last('cmd', 'presets.list'), 'presets asked');
  await reply(last('cmd', 'presets.list'), {...PRESETS, user: [{id: 'user-1', name: 'Big', kind: 'magnet', shape: 'disc', d: 12, t: 3, builtin: false}]});
  await click(byTest('load'));
  await until(() => last('cmd', 'project.load'), 'load sent');
  await reply(last('cmd', 'project.load'), PROJECT);
  await serveChunks(5);
  await until(() => !byTest('fallback-place').disabled, 'meshes ready');
  await choose(byTest('preset'), 'Big');
  await click(byTest('auto-fridge-2'));
  await until(() => last('cmd', 'pocket.auto_fridge'), 'auto_fridge sent');
  const m = last('cmd', 'pocket.auto_fridge');
  eq(m.args.preset, 'user-1', 'made with Big');
  await tab('settings');
  await click(btn('Delete Big'));
  await yes();
  await until(() => last('cmd', 'presets.delete'), 'delete sent');
  await reply(last('cmd', 'presets.delete'), {user: []});
  await settle();
  await tab('embed');
  const big = (x) => ({args: {object: 0, part: 0, tri: 0, point: [x, 110, 0], preset: 'user-1', mode: 'embedded', fridge: true},
    plan: {...PLAN, face: 'bottom', label: 'Big', pause_z: 3.8}});
  await reply(m, {count: 2, items: [big(100), big(104)]});
  for (let k = 0; k < 5; k++) {
    for (const p of open('pocket.plan')) {
      answered.add(p.id);
      if (p.args.preset === 'user-1') await fail(p, {code: 'unknown_preset', detail: 'user-1'}); else await reply(p, PLAN);
    }
    await sleep(300);
  }
  eq(rows('staged').length, 0, 'the pockets made with the deleted preset never stay on the list');
`);

test('a click on a face while a preset delete plans the list: the new pocket is planned with the default insert', `
  await until(() => last('cmd', 'hello'), 'hello sent');
  await reply(last('cmd', 'hello'), {version: '0.1.0', settings: SETTINGS});
  await until(() => last('cmd', 'presets.list'), 'presets asked');
  await reply(last('cmd', 'presets.list'), {...PRESETS, user: [{id: 'user-1', name: 'Big', kind: 'magnet', shape: 'disc', d: 12, t: 3, builtin: false}]});
  await click(byTest('load'));
  await until(() => last('cmd', 'project.load'), 'load sent');
  await reply(last('cmd', 'project.load'), PROJECT);
  await serveChunks(5);
  await until(() => !byTest('fallback-place').disabled, 'meshes ready');
  await choose(byTest('preset'), 'Big');
  await place({...PLAN, label: 'Big'});
  await click(byTest('add'));
  await click(qa('.oui-listrow-pick')[0]);   // the Big pocket in hand
  await tab('settings');
  await click(btn('Delete Big'));
  await yes();
  await until(() => last('cmd', 'presets.delete'), 'delete sent');
  await reply(last('cmd', 'presets.delete'), {user: []});
  await until(() => open('pocket.plan').length, 'the staged pocket planned again');
  await tab('embed');
  const m = await place(null);   // lets go of the Big pocket while its replan is out
  eq(m.args.preset, 'magnet-disc-6x3', 'not the deleted preset');
`);

test('a reload that fails while the object meshes load picks the interrupted load up again', `
  await loaded();
  await click(byTest('object'));
  await until(() => qa('[role=option]').some(o => text(o).includes('Lid')), 'the Lid option');
  await click(qa('[role=option]').find(o => text(o).includes('Lid')));
  await until(() => open('mesh.chunk').length, 'the Lid meshes asked');
  const loads = cmds('project.load').length;
  await click(byTest('reload'));
  await until(() => cmds('project.load').length > loads, 'loads again');
  await fail(last('cmd', 'project.load'), {code: 'internal', detail: 'export failed'});
  for (let k = 0; k < 20 && byTest('fallback-place').disabled; k++) {
    for (const c of open('mesh.chunk')) {
      answered.add(c.id);
      const src = new Uint8Array((c.args.kind === 'pos' ? POS : IDX).buffer);
      await reply(c, {i: c.args.i, chunks: Math.ceil(src.length / CHUNK), bytes: src.length, data: b64(src.subarray(c.args.i * CHUNK, (c.args.i + 1) * CHUNK))});
    }
    await sleep(100);
  }
  assert(!byTest('fallback-place').disabled, 'the Lid meshes came: placing is on');
`);

test('a second apply to the same path shows its result; a closed waiting notice shows for the next send', `
  await loaded();
  const path = '/storage/cube-embedder-20261114-120000-j1.3mf';
  const res = {path, name: 'cube-embedder-20261114-120000-j1.3mf', pockets: 1, removed: 0, pauses: [], warnings: [], pruned: 0};
  await place(PLAN);
  await click(byTest('add'));
  await click(byTest('apply'));
  await until(() => last('cmd', 'project.apply'), 'apply sent');
  await reply(last('cmd', 'project.apply'), res);
  await until(() => byTest('result-banner'), 'result shown');
  await click(q('[data-test=result-banner] .oui-banner-close'));
  assert(!byTest('result-banner'), 'result closed');

  await click(byTest('saved-open'));
  await until(() => byTest('waiting'), 'waiting for OrcaSlicer');
  await click(q('[data-test=waiting] .oui-banner-close'));
  assert(!byTest('waiting'), 'waiting closed');
  await reply(last('cmd', 'project.open'), {open: 'asked'});
  await settle();
  assert(!byTest('waiting'), 'the answer came: no waiting notice');
  await click(byTest('saved-open'));
  await until(() => byTest('waiting'), 'sent again: the waiting notice is back');
  await reply(last('cmd', 'project.open'), {open: 'asked'});

  await click(byTest('reload'));
  await until(() => cmds('project.load').length === 2, 'loads again');
  await reply(last('cmd', 'project.load'), PROJECT);
  await serveChunks(5);
  await until(() => !byTest('fallback-place').disabled, 'meshes ready');
  await place(PLAN);
  await click(byTest('add'));
  await click(byTest('apply'));
  await until(() => cmds('project.apply').length === 2, 'applied again');
  await reply(last('cmd', 'project.apply'), res);
  await until(() => byTest('result-banner'), 'a second apply to the same path: its result shows');
`);

test('a toast sits bottom-right with a Close button, and goes when closed', `
  await ready();
  await tab('settings');
  await until(() => last('cmd', 'copies.status'), 'status asked');
  await reply(last('cmd', 'copies.status'), {count: 3, bytes: 3 * 1024 * 1024, kept: 2, confirmation: 'seen', review: ['old.3mf']});
  await click(byTest('copies-clear'));
  await yes();
  await until(() => last('cmd', 'copies.clear'), 'clear sent');
  await reply(last('cmd', 'copies.clear'), {removed: 3, freed: 3 * 1024 * 1024, failed: 0, count: 0, bytes: 0, kept: 2});
  await until(() => toasts().length === 1, 'one toast');
  const el = toasts()[0];
  eq(toastText(el), 'Deleted 3 old copies, 3.0 MB freed.', 'what it says');
  eq(el.getAttribute('role'), 'status', 'a success is polite');
  await until(() => !document.getAnimations().some(a => a.playState === 'running'), 'the toast is in');
  const r = el.getBoundingClientRect();
  assert(innerWidth - r.right <= 40 && r.left > innerWidth / 2 - 200, 'right: ' + JSON.stringify(r));
  const gap = () => q('.oui-settings-foot').getBoundingClientRect().top - el.getBoundingClientRect().bottom;
  await until(() => gap() >= 0 && gap() <= 24, 'at the bottom, just above the status line of Settings');
  const close = q('.oui-toast-close', el);
  eq(close.getAttribute('aria-label'), 'Close', 'the X is named');
  await click(close);
  await until(() => !toasts().length, 'closed');
`);

test('warnings are shown in words', `
  await loaded();
  await place({...PLAN, warnings: ['thin_cover', 'nfc_near_magnet']});
  const w = qa('[data-test=plan-warning]').map(text);
  eq(w.length, 2, 'two warnings');
  assert(w[0].includes('thinner than two layers') && w[1].includes('within 10 mm'), 'texts: ' + w);
`);

test('hold warnings are one short sentence each, and say to test the hold', `
  await loaded();
  await place({...PLAN, warnings: ['weak_magnet_hold', 'hold_uncertain']});
  const w = qa('[data-test=plan-warning]').map(text);
  eq(w.length, 2, 'two warnings');
  eq(w, ['These magnets may not hold this model. Use larger or stronger magnets, or more of them, and test the hold.',
    'Hold strength is a rough estimate for this model. Test it before you rely on it.'], 'texts');
`);

test('apply writes a copy with the staged and removed pockets; open asks OrcaSlicer', `
  await loaded();
  const m = await place(PLAN);
  await click(byTest('add'));
  await click(q('#rm-9'));
  await click(byTest('apply'));
  await until(() => last('cmd', 'project.apply'), 'apply sent');
  const { job, ...pocket } = m.args;
  eq(last('cmd', 'project.apply').args, {job: 'j1', pockets: [pocket], remove: ['9']}, 'apply arguments');
  const path = '/storage/cube-embedder-20261114-120000-j1.3mf';
  await reply(last('cmd', 'project.apply'), {path, name: 'cube-embedder-20261114-120000-j1.3mf', pockets: 1, removed: 1,
    pauses: [{top_z: 19, extra: 'Embedder: insert 1 x 6x3 magnet (N up)', items: [{label: '6x3 magnet', polarity: 'N', n: 1}]}], warnings: ['existing_gcode_at_layer'], pruned: 2});
  eq(text(byTest('result-pruned')), '2 older copies were deleted from the plugin folder.', 'pruned shown');
  eq(text(byTest('result-banner')), 'New copy written. 1 pocket added to a new copy of cube. 1 pocket removed.', 'what was done, by the project name');
  eq(text(q('[data-test=result] .oui-saved-title')), 'cube', 'the card is named after the project');
  assert(text(byTest('result-pauses')).includes('1 pc Ø6 × 3 mm disc (N up)') && !text(byTest('result')).includes('Embedder: insert'), 'the pause in the page words, not the G-code comment: ' + text(byTest('result-pauses')));
  assert(text(byTest('result')).includes('Save Project As'), 'save-as note');
  assert(text(byTest('result')).includes('Your own custom G-code'), 'apply warning');
  assert(!byTest('saved-path') && !text(byTest('result')).includes('cube-embedder') && !text(byTest('result')).includes('/storage'), 'no file name and no folder while all is well: ' + text(byTest('result')));
  assert(!byTest('apply') && !byTest('viewer') && !byTest('no3d') && !byTest('preset'), 'the job is over: no more staging on this copy');
  assert(text(byTest('result')).includes('Load project'), 'result asks for a new load: ' + text(byTest('result')));
  eq(cmds('project.open').length, 0, 'Apply only saves the file');
  await click(byTest('saved-open'));
  await until(() => last('cmd', 'project.open'), 'open sent');
  eq(last('cmd', 'project.open').args, {path}, 'open arguments');
  await reply(last('cmd', 'project.open'), {open: 'asked'});
  assert(text(q('.oui-saved-status')).includes('asked to open') && !byTest('saved-path'), 'opened: ' + text(q('.oui-saved-status')));
  eq(q('.oui-saved-status .oui-status').getAttribute('data-state'), 'pending', 'asked, not known to be open: the line is a state');
  assert(text(byTest('saved-open')) === 'Open again' && byTest('saved-open').classList.contains('oui-btn-secondary'), 'asked: Open is the second try, no longer the main action');
  eq([text(byTest('result-reload')), text(byTest('reload'))], ['Load project again', 'Load project again'], 'the way on is on the card, named as in the bar');
  await click(byTest('result-reload'));
  await until(() => cmds('project.load').length === 2, 'loads again');
`);

test('when OrcaSlicer cannot be asked to open the copy, the result says where the file is', `
  await loaded();
  eq(rows('existing'), [['Ø6 × 3 mm disc', 'Embedded']], 'a pocket the project already holds, as a row');
  eq(q('#rm-9').getAttribute('aria-label'), 'Remove Ø6 × 3 mm disc (Embedded)', 'its bin says what it removes');
  q('#rm-9').focus();
  await click(q('#rm-9'));
  eq(rows('existing'), [['Ø6 × 3 mm disc', 'Will be removed in the new copy']], 'marked: the row says what will happen');
  eq([text(q('#rm-9')), q('#rm-9').getAttribute('aria-label')], ['Undo', 'Keep Ø6 × 3 mm disc'], 'with the way back where the bin was');
  assert(document.activeElement === q('#rm-9'), 'and the focus still on it');
  await click(q('#rm-9'));
  assert(!byTest('summary') && byTest('apply').disabled, 'Undo takes the removal back');
  await click(q('#rm-9'));
  eq(text(byTest('summary')), '1 pocket to remove. Apply writes a new copy.', 'a removal alone');
  await click(byTest('apply'));
  await until(() => last('cmd', 'project.apply'), 'apply sent');
  const path = '/storage/cube-embedder-20261114-120000-j1.3mf';
  await reply(last('cmd', 'project.apply'), {path, name: 'cube-embedder-20261114-120000-j1.3mf', pockets: 0, removed: 1, pauses: [], warnings: [], pruned: 0});
  eq(text(byTest('result-banner')), 'New copy written. 1 pocket removed in a new copy of cube.', 'a removal alone is said as one');
  await click(byTest('saved-open'));
  await until(() => last('cmd', 'project.open'), 'open sent');
  await reply(last('cmd', 'project.open'), {open: 'none'});
  assert(text(q('.oui-saved-status')).includes('could not be started'), 'said: ' + text(q('.oui-saved-status')));
  eq(q('.oui-saved-status .oui-status').getAttribute('data-state'), 'warn', 'said as a warning');
  assert(text(byTest('saved-open')) === 'Open in OrcaSlicer' && !byTest('saved-open').classList.contains('oui-btn-secondary'), 'not opened: Open is still the step to do');
  eq(text(byTest('saved-path')), path, 'now the path is shown');
  eq(text(byTest('saved-copy')), 'Copy path', 'with a button to copy it');
`);

test('fridge magnets wait, saying why, while the form holds a nut; a custom nut is sized across flats (EMB-008, EMB-014)', `
  await loaded();
  assert(!byTest('auto-fridge-2').disabled && !byTest('auto-fridge-not-magnet'), 'a magnet: the buttons work');
  await custom();
  await choose(q('[aria-labelledby=k-l]'), 'Nut');
  assert(byTest('auto-fridge-2').disabled && byTest('auto-fridge-auto').disabled, 'a nut: the buttons wait');
  assert(text(byTest('auto-fridge-not-magnet')).includes('Choose a magnet'), 'and say why: ' + text(byTest('auto-fridge-not-magnet')));
  eq(text(q('label[for=f-d]')), 'Across flats', 'a nut is measured across its flats');
`);

test('Load project again asks first when pockets are not applied yet (EMB-012)', `
  await loaded();
  await click(byTest('reload'));
  await until(() => cmds('project.load').length === 2, 'nothing staged: loads at once');
  await reply(last('cmd', 'project.load'), PROJECT);
  await serveChunks(5);
  await until(() => !byTest('fallback-place').disabled, 'meshes ready');
  await place(PLAN);
  await click(byTest('add'));
  await click(byTest('reload'));
  await until(() => q('[data-dlg=confirm]') || text(q('.oui-confirm')).includes('Load the project again'), 'asked');
  assert(text(document.body).includes('1 pocket change is not applied yet and will be lost.'), 'says what is lost');
  await click(qa('button').find(b => text(b) === 'Keep my pockets'));
  await settle();
  eq([cmds('project.load').length, rows('staged').length], [2, 1], 'kept: no load, the pocket stays');
`);

test('a No to OrcaSlicer\'s prompt to start a program says so and shows where the file is (EMB-010)', `
  await loaded();
  await place({...PLAN, mode: 'open', pause_z: null});
  await click(byTest('add'));
  await click(byTest('apply'));
  await until(() => last('cmd', 'project.apply'), 'apply sent');
  const path = '/storage/cube-embedder-20261114-120000-j1.3mf';
  await reply(last('cmd', 'project.apply'), {path, name: 'c.3mf', pockets: 1, removed: 0, pauses: [], warnings: [], pruned: 0});
  await click(byTest('saved-open'));
  await until(() => last('cmd', 'project.open'), 'open sent');
  await fail(last('cmd', 'project.open'), {code: 'open_denied', detail: 'process denied'});
  await until(() => alerts().includes('did not allow Embedder to start a program'), 'said: ' + alerts());
  eq(text(byTest('saved-path')), path, 'the path is shown to open by hand');
`);

test('a stale job error tells the user to load again', `
  await loaded();
  const m = await place(null);
  await fail(m, {code: 'stale_job', detail: 'the project was loaded again; load it once more'});
  assert(alerts().includes('The project was loaded again. Load it once more'), 'alert: ' + alerts());
  assert(!alerts().includes('load it once more)'), 'the English detail is not repeated after the sentence: ' + alerts());
  assert(byTest('plan-empty') && byTest('add').disabled, 'no preview kept, the panel asks for a face again');
`);

test('without WebGL the page says so and keeps the face form', `
  await loaded();
  eq(text(q('[data-test=no3d] .oui-panel-title')), 'Place without the 3D view', 'the panel says what it is, once');
  assert(text(byTest('no3d')).includes('Choose the face') && !text(byTest('no3d')).includes('not available'), 'then how, not the same thing again: ' + text(byTest('no3d')));
  assert(byTest('no3d').getBoundingClientRect().height < 200, 'as tall as its one row, not a screen of empty panel');
  assert(!byTest('viewer'), 'no 3D view');
  eq(text(byTest('plan-empty')), 'Choose a face and press Place.', 'the plan asks for the face form');
`);

test('settings show the saved values and the user presets', `
  await ready();
  await tab('settings');
  eq(q('#set-xy_clearance').value, '0.2 mm', 'clearance shown');
  assert(!byTest('settings-save') && !byTest('settings-discard'), 'no Save or Discard: settings are saved as they change');
  eq(text(q('.oui-settings-foot')), 'Changes are saved as you make them.', 'and one line says so');
  assert(byTest('presets-empty'), 'no user presets');
`);

test('a changed setting is saved and replans the staged pockets, explaining a missing preset', `
  await loaded();
  const m = await place(PLAN);
  await click(byTest('add'));
  const lid = await place(null);
  await reply(lid, {...PLAN, label: 'Lid magnet'});
  await click(byTest('add'));
  await tab('settings');
  const before = cmds('pocket.plan').length;
  await type(q('#set-xy_clearance'), '0.4');
  q('#set-xy_clearance').blur();
  await until(() => last('cmd', 'settings.save'), 'saved without a Save button');
  eq(last('cmd', 'settings.save').args.settings.xy_clearance, 0.4, 'the new clearance');
  await reply(last('cmd', 'settings.save'), {...SETTINGS, xy_clearance: 0.4});
  await until(() => cmds('pocket.plan').length > before, 'first staged pocket planned again');
  const { job, ...pocket } = m.args;
  const first = last('cmd', 'pocket.plan');
  eq([first.args.object, first.args.tri, first.args.preset, first.args.others.length], [pocket.object, pocket.tri, pocket.preset, 1], 'same pocket, the other one along');
  await reply(first, {...PLAN, size: [6.8, 6.8, 3.2]});
  await until(() => cmds('pocket.plan').length > before + 1, 'second staged pocket planned again');
  await fail(last('cmd', 'pocket.plan'), {code: 'unknown_preset', detail: 'user-x'});
  await until(() => alerts().includes('saved size is missing'), 'missing preset notice');
  assert(alerts().includes('Lid magnet'), 'names the dropped pocket: ' + alerts());
  await tab('embed');
  assert(text(byTest('staged')).includes('Ø6 × 3 mm disc') && !text(byTest('staged')).includes('Lid magnet'), 'staged: ' + text(byTest('staged')));
`);

test('a changed setting plans the pocket in hand again even with nothing staged', `
  await loaded();
  await place(PLAN);
  await tab('settings');
  const before = cmds('pocket.plan').length;
  await type(q('#set-cover_magnet'), '2');
  q('#set-cover_magnet').blur();
  await until(() => last('cmd', 'settings.save'), 'saved');
  await reply(last('cmd', 'settings.save'), {...SETTINGS, cover_magnet: 2});
  await until(() => cmds('pocket.plan').length > before, 'the pocket in hand planned again with the new settings');
`);

test('auto fridge pockets that answer after the project was loaded again are dropped', `
  await loaded();
  await click(byTest('auto-fridge-2'));
  await until(() => last('cmd', 'pocket.auto_fridge'), 'auto_fridge sent');
  const m = last('cmd', 'pocket.auto_fridge');
  const loads = cmds('project.load').length;
  await click(byTest('reload'));
  await until(() => cmds('project.load').length > loads, 'loaded again');
  await reply(last('cmd', 'project.load'), {...PROJECT, job: 'j2'});
  const p1 = {object: 0, part: 0, tri: 0, point: [104, 110, 0], preset: 'magnet-disc-6x3', mode: 'embedded'};
  await reply(m, {count: 1, items: [{args: p1, plan: {...PLAN, face: 'bottom', pause_z: 3.8, point: [104, 110, 0]}}]});
  await settle();
  eq(rows('staged').length, 0, 'pockets of the old project never enter the new one');
`);

test('Centre on the face plans again with center and keeps it for Apply', `
  await loaded();
  const m = await place(PLAN);
  assert(!('center' in m.args), 'off by default');
  const before = cmds('pocket.plan').length;
  await click(q('#f-center'));
  await until(() => cmds('pocket.plan').length > before, 'planned again');
  eq(last('cmd', 'pocket.plan').args.center, true, 'center sent');
  await reply(last('cmd', 'pocket.plan'), PLAN);
  await click(byTest('add'));
  await click(byTest('apply'));
  await until(() => last('cmd', 'project.apply'), 'apply sent');
  eq(last('cmd', 'project.apply').args.pockets[0].center, true, 'center kept for Apply');
`);

test('Auto fridge magnet stages symmetric bottom pockets in one click', `
  await loaded();
  await click(byTest('auto-fridge-2'));
  await until(() => last('cmd', 'pocket.auto_fridge'), 'auto_fridge sent');
  const m = last('cmd', 'pocket.auto_fridge');
  eq([m.args.job, m.args.object, m.args.count, m.args.preset], ['j1', 0, 2, 'magnet-disc-6x3'], 'auto_fridge args');
  const p1 = {object: 0, part: 0, tri: 0, point: [104, 110, 0], preset: 'magnet-disc-6x3', mode: 'embedded'};
  const p2 = {object: 0, part: 0, tri: 0, point: [116, 110, 0], preset: 'magnet-disc-6x3', mode: 'embedded'};
  await reply(m, {
    count: 2,
    items: [
      {args: p1, plan: {...PLAN, face: 'bottom', pause_z: 3.8, point: [104, 110, 0]}},
      {args: p2, plan: {...PLAN, face: 'bottom', pause_z: 3.8, point: [116, 110, 0]}},
    ],
  });
  await settle();
  eq(rows('staged').length, 2, 'two bottom pockets staged');
  eq(rows('staged')[0][1], 'Cube · bottom · embedded · pause at Z 3.80 mm', 'bottom row');
`);

test('auto fridge keeps pockets placed by hand on the bottom and replaces only its own (EMB-005)', `
  await loaded();
  await place({...PLAN, face: 'bottom'});
  await click(byTest('add'));
  await click(qa('[data-test=polarity] button').at(-1));
  const auto = (x) => ({args: {object: 0, part: 0, tri: 0, point: [x, 110, 0], preset: 'magnet-disc-6x3', mode: 'embedded', fridge: true},
    plan: {...PLAN, face: 'bottom', pause_z: 3.8, point: [x, 110, 0]}});
  await click(byTest('auto-fridge-2'));
  await until(() => last('cmd', 'pocket.auto_fridge'), 'auto_fridge sent');
  eq(last('cmd', 'pocket.auto_fridge').args.polarity, 'S', 'auto keeps the polarity');
  eq(last('cmd', 'pocket.auto_fridge').args.others.length, 1, 'avoid the manual pocket');
  await reply(last('cmd', 'pocket.auto_fridge'), {count: 2, short: false, items: [auto(104), auto(116)]});
  await settle();
  eq(rows('staged').length, 3, 'the pocket placed by hand stays next to the two auto ones');
  await click(byTest('auto-fridge-1'));
  await until(() => cmds('pocket.auto_fridge').length === 2, 'second press sent');
  eq(last('cmd', 'pocket.auto_fridge').args.others.length, 1, 'replace prior auto cuts, avoid the manual one');
  await reply(last('cmd', 'pocket.auto_fridge'), {count: 1, short: false, items: [auto(110)]});
  await settle();
  eq(rows('staged').length, 2, 'a second press replaces the first auto set, not the hand-placed pocket');
`);

test('auto fridge says when fewer magnets fit than were asked for (EMB-004)', `
  await loaded();
  await click(byTest('auto-fridge-4'));
  await until(() => last('cmd', 'pocket.auto_fridge'), 'auto_fridge sent');
  await reply(last('cmd', 'pocket.auto_fridge'), {count: 1, short: true, items: [{args: {object: 0, part: 0, tri: 0, point: [100, 100, 0], preset: 'magnet-disc-6x3', mode: 'embedded', fridge: true},
    plan: {...PLAN, face: 'bottom', point: [100, 100, 0]}}]});
  await until(() => qa('.oui-toast').map(toastText).join(' | ').includes('Fewer magnets fit'), 'the notice says fewer were placed');
`);

test('a kept embedded pocket that can no longer pause says why on its row and holds Apply until it is marked (EMB-001)', `
  await loaded({...PROJECT, existing: [{...PROJECT.existing[0], block: 'raft'}]});
  assert(text(byTest('existing-block')).includes('the model prints on a raft'), 'the row says why: ' + text(byTest('existing-block')));
  await place({...PLAN, mode: 'open', pause_z: null});
  await click(byTest('add'));
  assert(byTest('apply').disabled, 'Apply waits for the blocked pocket');
  assert(text(byTest('summary')).includes('Mark it for removal'), 'and the footer says so: ' + text(byTest('summary')));
  await click(q('#rm-9'));
  assert(!byTest('existing-block') && !byTest('apply').disabled, 'marked for removal: Apply works');
`);

for (const lang of ['en', 'pt_BR', 'es', 'de', 'zh_CN', 'pl_PL', 'ru_RU']) test('insert identity and nut flats in ' + lang, `
  const nut = {id: 'user-nut', name: 'Hex 7', kind: 'nut', shape: 'disc', d: 7, t: 3, builtin: false};
  const magnet = {id: 'user-card', name: 'NFC card', kind: 'magnet', shape: 'disc', d: 7, t: 3, builtin: false};
  await until(() => last('cmd', 'hello'), 'hello');
  await reply(last('cmd', 'hello'), {version: '0.1.0', settings: SETTINGS});
  await until(() => last('cmd', 'presets.list'), 'presets');
  await reply(last('cmd', 'presets.list'), {...PRESETS, user: [nut, magnet]});
  await tab('settings');
  const description = text(q('[data-test=user-presets] li'));
  assert(description.includes('7') && description.includes('3') && !description.includes('Ø'), 'across flats, no diameter: ' + description);
  await tab('embed');
  await click(byTest('load'));
  await reply(last('cmd', 'project.load'), PROJECT);
  await serveChunks(5);
  const correct = el => text(el).includes('NFC card') && text(el).includes('7') && !/85[,.]6/.test(text(el));
  await place({...PLAN, label: 'NFC card', insert: magnet});
  assert(correct(byTest('plan-label')), 'saved disc name and size in the plan: ' + text(byTest('plan-label')));
  await click(byTest('add'));
  assert(['staged', 'inserts', 'pauses'].every(key => correct(byTest(key))), 'same name and size throughout the list');
  await click(byTest('apply'));
  await reply(last('cmd', 'project.apply'), {...SAVED, pauses: [{top_z: 19.2, items: [{label: 'NFC card', insert: magnet, n: 1}]}]});
  assert(correct(byTest('result-pauses')), 'result uses insert data too');
`, { lang });

test('insert identity distinguishes retained polarity, removal and open result with no pause', `
  const row = (id, x, polarity) => ({...PROJECT.existing[0], id, object: 0, object_name: 'Tile', point: [x,110,18.4], polarity, mode: 'open', copies: 1, insert: PRESETS.builtin[0]});
  const south = row('2:4', 115, 'S'), north = row('2:3', 105, 'N');
  await loaded({...PROJECT, existing: [north, south]});
  const control = x => document.getElementById('rm-' + x.id);
  const name = x => control(x).getAttribute('aria-label');
  for (const item of [north, south]) {
    for (const textPart of [item.polarity + ' up', 'Tile', String(item.point[0])]) {
      assert(name(item).includes(textPart) && text(control(item).closest('li')).includes(textPart), 'visible and accessible ' + textPart + ': ' + name(item));
    }
  }
  assert(name(north) !== name(south), 'distinct controls');
  await click(control(north));
  assert(name(north).includes('Keep') && name(north).includes('N up') && name(south).includes('Remove'), 'undo the right pocket');
  await click(control(north));
  await click(control(north));
  await click(byTest('apply'));
  eq(last('cmd', 'project.apply').args.remove, ['2:3'], 'the N pocket alone goes');
  await reply(last('cmd', 'project.apply'), {...SAVED, pockets: 0, removed: 1, placements: [south]});
  const result = text(byTest('placements'));
  assert(result.includes('S up') && result.includes('Tile') && result.includes('115') && !result.includes('N up'), 'open polarity independent of pauses: ' + result);
  assert(!byTest('result-pauses'), 'no invented pause');
`);

test('effective pauses exclude a user command and a nonprinting object throughout the page', `
  await loaded();
  for (const [reason, copies] of [['existing_gcode_at_layer', 1], ['not_printing', 0]]) {
    await place({...PLAN, target_z: 19.2, pause_z: null, copies, suppressed: reason, warnings: [reason]});
    assert(!byTest('plan-pause') && byTest('plan-cover') && byTest('plan-warning'), 'cover and warning without a promised pause');
    await click(byTest('add'));
    assert(!byTest('pauses') && !text(byTest('staged')).includes('pause at Z'), 'no instruction for an omitted pause');
  }
  await click(byTest('apply'));
  await reply(last('cmd', 'project.apply'), {...SAVED, warnings: ['existing_gcode_at_layer', 'not_printing']});
  assert(!byTest('result-pauses') && text(byTest('result')).includes('no pause'), 'result matches the schedule');
`);

test('effective pauses refresh a changed grid with no unrelated edits', `
  await loaded({...PROJECT, refresh_pauses: true, existing: [{...PROJECT.existing[0], copies: 1, pause_z: 19.1}]});
  assert(text(byTest('pauses')).includes('19.10'), 'the retained insert has the new height');
  eq(text(byTest('apply')), 'Refresh pauses', 'explicit refresh');
  await click(byTest('apply'));
  eq(last('cmd', 'project.apply').args, {job: 'j1', pockets: [], remove: []}, 'no unrelated cuts');
  await reply(last('cmd', 'project.apply'), {...SAVED, pockets: 0, pauses: [{top_z: 19.1, items: [{label: '6x3 magnet', n: 1}]}]});
  assert(text(byTest('result-banner')).includes('Pauses updated') && text(byTest('result-pauses')).includes('19.10'), 'refreshed copy');
`);

test('a kept pause that OrcaSlicer will not run is said on the result (EMB-003)', `
  await loaded();
  await place({...PLAN, mode: 'open', pause_z: null});
  await click(byTest('add'));
  await click(byTest('apply'));
  await until(() => last('cmd', 'project.apply'), 'apply sent');
  await reply(last('cmd', 'project.apply'), {path: '/storage/c.3mf', name: 'c.3mf', pockets: 1, removed: 0,
    pauses: [{top_z: 19.2, extra: 'Embedder: insert 1 x 6x3 magnet', items: [{label: '6x3 magnet', polarity: null, n: 1}]}], warnings: ['pause_will_not_run'], pruned: 0});
  assert(text(byTest('result')).includes('OrcaSlicer will not stop there'), 'the warning is on the card: ' + text(byTest('result')));
  assert(!byTest('result-pauses'), 'even an older reply cannot announce an ignored pause');
`);

test('removing one auto fridge pocket plans the rest of that object again', `
  await loaded();
  await click(byTest('auto-fridge-2'));
  await until(() => last('cmd', 'pocket.auto_fridge'), 'auto_fridge sent');
  const mk = x => ({object: 0, part: 0, tri: 0, point: [x, 110, 0], preset: 'magnet-disc-6x3', mode: 'embedded', fridge: true});
  const weak = {...PLAN, face: 'bottom', pause_z: 3.8, warnings: []};
  await reply(last('cmd', 'pocket.auto_fridge'), {count: 2, items: [{args: mk(104), plan: weak}, {args: mk(116), plan: weak}]});
  await settle();
  eq(rows('staged').length, 2, 'two staged');
  const before = cmds('pocket.plan').length;
  await click(qa('[data-test=staged] button[aria-label]')[0]);
  await until(() => cmds('pocket.plan').length > before, 'the remaining fridge pocket is planned again');
  const m = last('cmd', 'pocket.plan');
  eq(m.args.fridge, true, 'with its fridge marker');
  await reply(m, {...weak, warnings: ['weak_magnet_hold']});
  await settle();
  eq(qa('[data-test=hold-warning]').map(text), ['Cube: These magnets may not hold this model. Use larger or stronger magnets, or more of them, and test the hold.'], 'the advisory shows for the pocket left, once, above the rows');
  eq(qa('[data-test=row-hold]').length, 1, 'and its row carries the mark');
`);

test('a failed re-plan of the fridge pockets left never keeps the old plan as enough', `
  await loaded();
  await click(byTest('auto-fridge-2'));
  await until(() => last('cmd', 'pocket.auto_fridge'), 'auto_fridge sent');
  const mk = x => ({object: 0, part: 0, tri: 0, point: [x, 110, 0], preset: 'magnet-disc-6x3', mode: 'embedded', fridge: true});
  const ok = {...PLAN, face: 'bottom', pause_z: 3.8, warnings: []};
  await reply(last('cmd', 'pocket.auto_fridge'), {count: 2, items: [{args: mk(104), plan: ok}, {args: mk(116), plan: ok}]});
  await settle();
  const before = cmds('pocket.plan').length;
  await click(qa('[data-test=staged] button[aria-label]')[0]);
  await until(() => cmds('pocket.plan').length > before, 'the remaining fridge pocket is planned again');
  await fail(last('cmd', 'pocket.plan'), {code: 'internal', detail: 'boom'});
  await settle();
  assert(text(byTest('hold-warnings')).includes('rough estimate'), 'the list says the hold is unknown: ' + text(byTest('hold-warnings')));
`);

test('auto fridge says its hold advisory once for the object, not on every row; a pocket keeps its own warnings', `
  await loaded();
  await click(byTest('auto-fridge-auto'));
  await until(() => last('cmd', 'pocket.auto_fridge'), 'auto_fridge sent');
  eq([last('cmd', 'pocket.auto_fridge').args.object, last('cmd', 'pocket.auto_fridge').args.count], [0, 'auto'], 'the selected object, as many as it takes');
  const mk = x => ({object: 0, part: 0, tri: 0, point: [x, 110, 0], preset: 'magnet-disc-6x3', mode: 'embedded', fridge: true});
  const plan = extra => ({...PLAN, face: 'bottom', pause_z: 3.8, warnings: ['hold_uncertain', ...extra]});
  await reply(last('cmd', 'pocket.auto_fridge'), {count: 4, items: [{args: mk(96), plan: plan([])}, {args: mk(104), plan: plan(['thin_cover'])},
    {args: mk(110), plan: plan([])}, {args: mk(116), plan: plan([])}]});
  await settle();
  eq(rows('staged').length, 4, 'four pockets');
  eq(qa('[data-test=hold-warning]').map(text), ['Cube: Hold strength is a rough estimate for this model. Test it before you rely on it.'], 'said once, naming the object (the plate has two)');
  eq(qa('[data-test=row-hold]').length, 4, 'each row it covers carries a mark');
  assert(qa('[data-test=row-hold] .oui-sr').every(e => text(e).startsWith('Hold strength is a rough estimate')), 'and says the sentence to a screen reader');
  eq(qa('[data-test=row-warning]').map(text), ['The cover is thinner than two layers; the insert may show through.'], 'the warning of one pocket stays on its row');
  eq(qa('[data-test=pauses] li').map(text), ['Z 3.80 mm: insert 4 pcs Ø6 × 3 mm disc'], 'a count and the insert, not the same sign twice');
`);

test('fridge magnets for all objects: the tick sends every object with the count chosen', `
  await loaded();
  assert(byTest('auto-fridge').closest('.em-list') && !q('.em-form [data-test=auto-fridge]'), 'the action sits with the list it fills, not among the settings of a pocket');
  eq(qa('[data-test=auto-fridge] button').map(b => text(b) + '|' + (b.getAttribute('aria-label') || '')), ['Auto|Auto', '1|1 magnet', '2|2 magnets', '4|4 magnets'], 'the counts, named for a screen reader');
  await click(q('#f-fridge-all'));
  await click(byTest('auto-fridge-4'));
  await until(() => last('cmd', 'pocket.auto_fridge'), 'sent');
  eq([last('cmd', 'pocket.auto_fridge').args.object, last('cmd', 'pocket.auto_fridge').args.count], ['all', 4], 'all objects, four each');
  const args = {object: 0, part: 0, tri: 0, point: [110, 110, 0], mode: 'embedded', preset: 'magnet-disc-6x3', fridge: true};
  await reply(last('cmd', 'pocket.auto_fridge'), {count: 1, short: true, skipped: [{object: 1, name: 'Tile', code: 'cut_object'}], items: [{args, plan: PLAN}]});
  await until(() => qa('.oui-toast').some(el => toastText(el).includes('Tile') && toastText(el).includes('connector')), 'names the omitted object and reason');
`);

for (const [width, cols] of [[1280, 'three columns'], [960, 'two columns']]) {
  test(`${cols}: after a click on a face the plan, its warnings, Add pocket and Apply are in the window and the page is one screen`, `
  await loaded({...PROJECT, blocks: ['by_object']});
  await place({...PLAN, warnings: ['thin_cover', 'nfc_near_magnet', 'breaks_surface']});
  const box = el => el.getBoundingClientRect();
  const inWindow = el => box(el).height > 0 && box(el).top >= 0 && box(el).bottom <= innerHeight;
  assert(byTest('blocks'), 'with a banner above the panels');
  eq(text(byTest('blocks')), 'Embedded pockets are off for this plate. Because the print sequence is By object, and OrcaSlicer ignores pauses then. Open pockets still work.', 'which reads as one explanation');
  assert(inWindow(byTest('add')) && !byTest('add').disabled && !byTest('add').classList.contains('oui-btn-secondary'), 'Add pocket, the one thing to press, as the main button');
  assert(qa('[data-test=plan-warning]').length === 3 && qa('[data-test=plan-warning]').every(inWindow), 'every warning of the pocket');
  assert(box(qa('[data-test=plan-warning]')[2]).bottom <= box(byTest('plan-label')).top, 'the warnings come before the facts');
  assert(inWindow(byTest('plan-pause')) && inWindow(byTest('plan-cover')), 'where it pauses and what covers it');
  eq(qa('#em-plan-state dt').map(text), ['Insert', 'Pause', 'Cover'], 'three facts');
  assert(!byTest('plan-more').open && text(q('summary', byTest('plan-more'))) === 'Dimensions', 'the geometry is behind Dimensions');
  assert(inWindow(byTest('apply')), 'Apply');
  assert(${width === 1280} ? box(byTest('no3d')).right <= box(q('.em-list')).left : box(byTest('no3d')).bottom <= box(q('.em-list')).top && box(byTest('no3d')).left >= box(q('.em-form')).right,
    '${cols}: ' + ${JSON.stringify(width === 1280 ? 'the list beside the view' : 'the list under the view, beside the form')});
  eq(document.documentElement.scrollHeight, innerHeight, 'the page is one screen: nothing is a scroll away');
  // the list: what the project already holds comes first, and nothing is laid over the footer
  const parts = ['existing', 'staged-empty', 'auto-fridge'].map(n => box(byTest(n)));
  assert(parts[0].bottom <= parts[1].top && parts[1].bottom <= parts[2].top, 'the project pockets, then the empty line, then fridge magnets: none over another');
  const body = q('.em-list > .oui-panel-body'), foot = q('.em-list > .oui-panel-foot');
  assert(box(body).bottom <= box(foot).top + 1 && getComputedStyle(body).overflowY === 'auto', 'the list scrolls above its footer, never under it');
  assert(!byTest('summary'), 'and the footer does not count zero pockets');
`, { width });
}

test('a command that answers at once is never said to be still working; one that takes long is, after a moment', `
  await loaded();
  let seen = 0;
  const obs = new MutationObserver(() => { if (byTest('waiting')) seen++; });
  obs.observe(document.body, { subtree: true, childList: true });
  // Reply in the command's microtask, before click() waits for animation frames. A slow frame must not turn
  // this instant-response fixture into a genuinely slow command whose waiting banner would be correct.
  const postMessage = window.orca.postMessage;
  let instantReply = false;
  window.orca.postMessage = function (message) {
    postMessage.call(this, message);
    if (message.type === 'cmd' && message.cmd === 'pocket.auto_fridge') {
      queueMicrotask(() => {
        __t.handler({ type: 'reply', id: message.id, result: {count: 0, items: []} });
        instantReply = true;
      });
    }
  };
  try {
    await click(byTest('auto-fridge-2'));
    assert(last('cmd', 'pocket.auto_fridge') && instantReply, 'the instant command was recorded and answered');
  } finally {
    window.orca.postMessage = postMessage;
  }
  await tab('settings');
  await until(() => last('cmd', 'copies.status'), 'the copies check, which nobody asked for by name');
  await sleep(900);
  eq(seen, 0, 'no banner came and went, and none for a background read');
  await tab('embed');
  // Timed from the click: under load the settle after a click can itself outlast SLOW_MS, and then the banner is right.
  const clicked = performance.now();
  byTest('auto-fridge-2').click();
  await sleep(250);
  assert(!byTest('waiting') || performance.now() - clicked >= 600, 'not at once');
  await until(() => byTest('waiting'), 'said once it takes long');
  obs.disconnect();
  eq(text(byTest('waiting')), 'Still working: Placing bottom magnet pockets…', 'in plain words');
`);

test('a preset that is gone is said without its internal id', `
  await loaded();
  const m = await place(null);
  await fail(m, {code: 'unknown_preset', detail: 'user-deadbeef'});
  await until(() => alerts().includes('preset was not found'), 'said: ' + alerts());
  assert(!document.body.innerText.includes('user-deadbeef'), 'the id is not shown: ' + alerts());
`);

test('a failed command says so in words; what Python said is offered to copy, never shown', `
  await loaded();
  await click(q('#rm-9'));
  await click(byTest('apply'));
  await until(() => last('cmd', 'project.apply'), 'apply sent');
  await fail(last('cmd', 'project.apply'), {code: 'internal', detail: 'KeyError: printable_area'});
  assert(alerts().includes('Apply failed: Embedder ran into an unexpected problem'), 'alert: ' + alerts());
  assert(!document.body.innerText.includes('KeyError'), 'no exception text on the page');
  await click(btn('Copy details', q('.oui-toasts')));
  await until(() => toasts().some(t => /^Copied\\.|^Could not copy\\./.test(toastText(t))), 'the copy is confirmed, or the text is given to copy by hand');
`);

test('the list says which inserts to have ready, open pockets and copies included', `
  await loaded();
  await place({...PLAN, copies: 2});
  await click(byTest('add'));
  await place({...PLAN, mode: 'open', pause_z: null, label: '25 mm NFC sticker', kind: 'nfc'});
  await click(byTest('add'));
  eq(text(q('#em-inserts-l')), 'Have ready at the printer', 'inserts heading');
  eq(qa('[data-test=inserts] li').map(text), ['2 Ø6 × 3 mm disc', '1 Ø25 mm sticker'], 'inserts lines: the count as a chip, then the insert');
  eq(qa('[data-test=inserts] .em-kind').map(e => e.dataset.kind), ['magnet', 'nfc'], 'each with the mark of its kind');
  eq(rows('staged'), [['Ø6 × 3 mm disc', 'Cube · top · embedded · pause at Z 19.00 mm'], ['Ø25 mm sticker', 'Cube · top · open']], 'rows');
`);

test('object targets: auto placement identifies an incompatible transform returned by the host', `
  await loaded();
  await click(byTest('auto-fridge-2'));
  await until(() => last('cmd', 'pocket.auto_fridge'), 'auto_fridge sent');
  await fail(last('cmd', 'pocket.auto_fridge'), {code: 'pocket_blocked', detail: 'instances_differ'});
  assert(alerts().includes('incompatible transforms') && !alerts().includes('Use Open'), 'alert: ' + alerts());
`);

test('object targets: a late transform refusal explains how to recover and retains the draft', `
  await loaded();
  await place(PLAN);
  await click(byTest('add'));
  await click(byTest('apply'));
  await until(() => last('cmd', 'project.apply'), 'apply sent');
  await fail(last('cmd', 'project.apply'), {code: 'invalid_transform'});
  assert(alerts().includes('Check its scale and reload the project'), 'alert: ' + alerts());
  eq(rows('staged').length, 1, 'the staged pocket is retained');
`);

for (const lang of ['en', 'pt_BR', 'es', 'de', 'zh_CN', 'pl_PL', 'ru_RU']) test('Apply stays reachable after a transform refusal in ' + lang, lids + `
  await openProject({objects: pair});
  await until(() => canvas() && text(q('[data-test=viewer] .oui-panel-meta')).includes('×'), 'cube ready');
  canvas().scrollIntoView({block: 'center'});
  await settle();
  await place3d(TOP_A);
  await click(byTest('add'));
  const apply = byTest('apply'), foot = apply.closest('footer');
  foot.scrollIntoView({block: 'center'});
  apply.focus();
  await press('Enter');
  const initial = cmds('project.apply');
  eq(initial.length, 1, 'one keyboard request');
  await fail(initial[0], {code: 'invalid_transform'});
  const alert = q('.oui-toast[role=alert]');
  assert(alert && toastText(alert) && alert.getAttribute('aria-live') === 'assertive', 'announced error');
  await until(() => !alert.getAnimations().length, 'alert in place');
  const a = alert.getBoundingClientRect(), f = foot.getBoundingClientRect(), b = apply.getBoundingClientRect();
  assert(a.top >= 0 && a.bottom <= innerHeight && f.top >= 0 && f.bottom <= innerHeight, 'alert and footer in view');
  assert(a.bottom <= f.top || a.top >= f.bottom, 'the alert leaves the entire footer clear');
  const point = {op: 'clickAt', x: b.left + b.width / 2, y: b.top + b.height / 2};
  assert(!apply.disabled && apply.contains(document.elementFromPoint(point.x, point.y)), 'can retry without closing the alert');
  await cdp(point);
  assert(apply.disabled, 'pending retry');
  await cdp(point);
  const attempts = cmds('project.apply');
  eq(attempts.length, 2, 'a double click retries only once');
  eq(attempts[1].args, initial[0].args, 'same draft');
  await reply(attempts[1], SAVED);
  assert(byTest('result') && !byTest('apply'), 'recovered');
`, {lang, width: 380, height: 700, gl: true});

for (const lang of ['en', 'pt_BR', 'es', 'de', 'zh_CN', 'pl_PL', 'ru_RU']) test('Retry stays visible when Apply is still saving in ' + lang, `
  await loaded();
  await place(PLAN);
  await click(byTest('add'));
  const button = byTest('apply');
  button.scrollIntoView({block: 'end'});
  await settle();
  await click(button);
  const first = last('cmd', 'project.apply');
  await fail(first, {code: 'apply_busy', detail: ''});
  await until(() => byTest('apply-unknown') && !button.disabled, 'retry available');
  await settle();
  const b = button.getBoundingClientRect();
  assert(b.top >= 0 && b.bottom <= innerHeight, 'Retry is fully visible at ' + b.bottom + ' of ' + innerHeight);
  const x = b.left + b.width / 2, y = b.top + b.height / 2;
  assert(button.contains(document.elementFromPoint(x, y)), 'busy notice leaves Retry clear');
  await cdp({op: 'clickAt', x, y});
  const requests = cmds('project.apply');
  eq(requests.length, 2, 'exactly one explicit retry');
  eq(requests[1].args, first.args, 'same request');
  await reply(requests[1], SAVED);
  assert(byTest('result'), 'result recovered');
`, {lang, width: 380, height: 700});

test('Retry stays visible without undoing a deliberate scroll away from Apply', `
  await loaded();
  await place(PLAN);
  await click(byTest('add'));
  await click(byTest('apply'));
  const first = last('cmd', 'project.apply');
  window.scrollTo(0, 0);
  await settle();
  assert(byTest('apply').getBoundingClientRect().top >= innerHeight, 'scrolled away');
  await fail(first, {code: 'apply_busy', detail: ''});
  await until(() => byTest('apply-unknown'), 'pending explanation');
  await settle();
  eq(scrollY, 0, 'no jump to the offscreen action');
  eq(cmds('project.apply').length, 1, 'no automatic retry');
`, {width: 380, height: 700});

test('Apply refused for one staged pocket says which pocket and why', `
  await loaded();
  await place(PLAN);
  await click(byTest('add'));
  await click(byTest('apply'));
  await until(() => last('cmd', 'project.apply'), 'apply sent');
  await fail(last('cmd', 'project.apply'), {code: 'pocket_blocked', detail: 'pocket 1: no_floor'});
  assert(alerts().includes('A staged pocket can no longer be made (pocket 1: no printed layer would sit under the pocket'), 'alert: ' + alerts());
`);

test('Apply refused for a kept embedded pocket says which object and why', `
  await loaded();
  await place(PLAN);
  await click(byTest('add'));
  await click(byTest('apply'));
  await until(() => last('cmd', 'project.apply'), 'apply sent');
  await fail(last('cmd', 'project.apply'), {code: 'kept_blocked', detail: 'Lid: raft'});
  assert(alerts().includes('An embedded pocket already in this object can no longer get its pause, because embedded pockets no longer work there. Mark that pocket for removal, or change the project back (Lid: the model prints on a raft)'), 'alert: ' + alerts());
`);

test('a cut object is named in the error', `
  await loaded();
  const m = await place(null);
  await fail(m, {code: 'cut_object', detail: 'Lid'});
  assert(alerts().includes('This object was cut with connectors; Embedder cannot add parts to it (Lid)'), 'alert: ' + alerts());
`);

test('a project without a part list says why in words', `
  await loaded();
  const m = await place(null);
  await fail(m, {code: 'no_model_settings', detail: 'the project has no model_settings.config'});
  assert(alerts().includes('no OrcaSlicer part list'), 'alert: ' + alerts());
`);

test('settings show the old copies and clear them after asking', `
  await ready();
  await tab('settings');
  await until(() => last('cmd', 'copies.status'), 'status asked');
  await reply(last('cmd', 'copies.status'), {count: 3, bytes: 3 * 1024 * 1024, kept: 2, confirmation: 'seen', review: ['old.3mf']});
  assert(text(byTest('copies-review')).includes('old.3mf'), 'unverified copy is separate');
  eq(text(byTest('copies-status')), '3 old copies can be deleted (3.0 MB).', 'status');
  await click(byTest('copies-clear'));
  await no();
  assert(!last('cmd', 'copies.clear'), 'nothing cleared when the answer is no');
  await click(byTest('copies-clear'));
  await yes();
  await until(() => last('cmd', 'copies.clear'), 'clear sent');
  eq(last('cmd', 'copies.clear').args, {confirmation: 'seen'}, 'confirm exactly the displayed set');
  await reply(last('cmd', 'copies.clear'), {removed: 2, freed: 2 * 1024 * 1024, failed: 1, count: 1, bytes: 1024 * 1024, kept: 2, confirmation: 'next'});
  assert(alerts().includes('could not be deleted'), 'failure said: ' + alerts());
  assert(text(document.body).includes('Deleted 2 old copies, 2.0 MB freed.'), 'freed shown');
  eq(text(byTest('copies-status')), '1 old copy can be deleted (1.0 MB).', 'status after');
  await tab('embed');
  await tab('settings');
  await until(() => cmds('copies.status').length === 2, 'asked again when the tab opens');
`);

test('the cover row and Save as preset carry their icons', `
  await loaded();
  await place(PLAN);
  const cover = qa('[data-test=plan] dt').find(d => text(d) === 'Cover');
  assert(cover && q('svg.oui-icon', cover), 'layers icon on the cover row');
  await custom();
  const save = byTest('save-preset');
  assert(q('svg.oui-icon', save) && text(save) === 'Save as preset', 'save icon on Save as preset: ' + text(save));
`);

test('a custom size is saved as a preset through a dialog with one field; going back saves nothing', `
  await loaded();
  await custom();
  assert(byTest('custom-dims') && text(byTest('preset')) === 'Custom size…', 'the fields open under the list, which names the choice');
  await type(q('#f-d'), '12'); q('#f-d').blur(); await settle();
  byTest('save-preset').focus();
  await click(byTest('save-preset'));
  await until(dialogOpen, 'dialog');
  assert(dialogText().includes('Give this size a name'), 'dialog text: ' + dialogText());
  assert(q('[data-dlg=confirm]').disabled, 'no name, no save');
  await no();
  assert(!last('cmd', 'presets.save'), 'nothing saved when the answer is Cancel');
  await until(() => document.activeElement === byTest('save-preset'), 'focus returns to the button that asked');
  await click(byTest('save-preset'));
  await until(() => q('#dlg-input'), 'dialog again');
  await type(q('#dlg-input'), 'Fridge 12');
  await press('Enter');
  await until(() => last('cmd', 'presets.save'), 'save sent');
  eq(last('cmd', 'presets.save').args, {preset: {name: 'Fridge 12', kind: 'magnet', shape: 'disc', d: 12, t: 3}}, 'preset arguments');
  const mine = {id: 'user-1', name: 'Fridge 12', kind: 'magnet', shape: 'disc', d: 12, t: 3, builtin: false};
  await reply(last('cmd', 'presets.save'), {id: 'user-1', user: [mine]});
  await until(() => byTest('preset'), 'back to the preset list');
  eq(text(byTest('preset')), 'Fridge 12', 'the new preset is chosen');
  eq(q('[data-test=preset] .em-kind').dataset.kind, 'magnet', 'with the mark of its kind');
`);

test('a cleared size field is marked and never sent: no plan, no preset, no auto pockets until it is filled in', `
  await loaded();
  await custom();
  await place(PLAN);
  const before = cmds('pocket.plan').length;
  await type(q('#f-d'), ''); q('#f-d').blur(); await settle();
  await sleep(400);
  eq(cmds('pocket.plan').length, before, 'nothing planned with a missing diameter');
  assert(q('#f-d').classList.contains('oui-invalid') || q('#f-d').closest('.oui-invalid'), 'the field is marked');
  assert(byTest('save-preset').disabled && byTest('auto-fridge-auto').disabled, 'Save as preset and the auto pockets wait for it');
  assert(byTest('plan') && !toasts().length, 'the pocket in hand stays, with no error');
  await type(q('#f-d'), '8'); q('#f-d').blur();
  await until(() => cmds('pocket.plan').length > before, 'filled in: planned again');
  eq(last('cmd', 'pocket.plan').args.custom.d, 8, 'with the new diameter');
`);

test('deleting a preset asks first, with the way back focused', `
  await until(() => last('cmd', 'hello'), 'hello sent');
  await reply(last('cmd', 'hello'), {version: '0.1.0', settings: SETTINGS});
  await until(() => last('cmd', 'presets.list'), 'presets asked');
  const mine = {id: 'user-1', name: 'Fridge 12', kind: 'nfc', shape: 'block', l: 30, w: 20, t: 1, builtin: false};
  const inch = {id: 'user-2', name: 'Quarter inch', kind: 'magnet', shape: 'disc', d: 6.35, t: 1.59, builtin: false};
  await reply(last('cmd', 'presets.list'), {...PRESETS, user: [mine, inch]});
  await tab('settings');
  eq(rows('user-presets'), [['Fridge 12', 'NFC tag · 30 × 20 × 1 mm block'], ['Quarter inch', 'Magnet · Ø6.35 × 1.59 mm disc']],
    'the preset rows, their size written as in the picker, to two decimals');
  await click(btn('Delete Fridge 12'));
  await until(dialogOpen, 'dialog');
  assert(dialogText().includes('"Fridge 12" will be removed'), 'what will happen: ' + dialogText());
  await until(() => document.activeElement === q('[data-dlg=cancel]'), 'focus starts on the way out');
  eq(text(q('[data-dlg=cancel]')), 'Cancel', 'which is called Cancel');
  assert(q('[data-dlg=confirm]').classList.contains('oui-btn-danger') && text(q('[data-dlg=confirm]')) === 'Delete', 'the action is named on the red button');
  await press('Escape');
  await until(() => !dialogOpen(), 'Escape closes');
  assert(!last('cmd', 'presets.delete'), 'Escape deletes nothing');
  await click(btn('Delete Fridge 12'));
  await yes();
  await until(() => last('cmd', 'presets.delete'), 'delete sent');
  eq(last('cmd', 'presets.delete').args, {id: 'user-1'}, 'delete arguments');
  await reply(last('cmd', 'presets.delete'), {user: []});
  assert(byTest('presets-empty'), 'list empty again');
`);

test('deleting a preset drops every staged pocket made with it, the one in hand too, and never re-plans it with another insert', `
  await until(() => last('cmd', 'hello'), 'hello sent');
  await reply(last('cmd', 'hello'), {version: '0.1.0', settings: SETTINGS});
  await until(() => last('cmd', 'presets.list'), 'presets asked');
  const big = {id: 'user-1', name: 'Big', kind: 'magnet', shape: 'disc', d: 12, t: 3, builtin: false};
  await reply(last('cmd', 'presets.list'), {...PRESETS, user: [big]});
  await click(byTest('load'));
  await until(() => last('cmd', 'project.load'), 'load sent');
  await reply(last('cmd', 'project.load'), PROJECT);
  await serveChunks(5);
  await until(() => !byTest('fallback-place').disabled, 'meshes ready');
  await choose(byTest('preset'), 'Big');
  await place({...PLAN, label: 'Big'});
  await click(byTest('add'));
  await place({...PLAN, label: 'Big'});
  await click(byTest('add'));
  eq(cmds('pocket.plan').map(m => m.args.preset), ['user-1', 'user-1'], 'both made with Big');
  await click(qa('.oui-listrow-pick')[0]);
  await tab('settings');
  const before = cmds('pocket.plan').length;
  await click(btn('Delete Big'));
  await yes();
  await until(() => last('cmd', 'presets.delete'), 'delete sent');
  await reply(last('cmd', 'presets.delete'), {user: []});
  await until(() => open('pocket.plan').length, 'the staged pockets planned again');
  for (let k = 0; k < 5; k++) {
    for (const m of open('pocket.plan')) { answered.add(m.id); await fail(m, {code: 'unknown_preset', detail: 'user-1'}); }
    await sleep(300);
  }
  eq(cmds('pocket.plan').slice(before).map(m => m.args.preset).filter(p => p !== 'user-1'), [], 'no pocket planned again with another insert');
  await tab('embed');
  eq(rows('staged').length, 0, 'both pockets dropped');
  eq(text(byTest('preset')), 'Ø6 × 3 mm disc', 'the form falls back to the default preset');
`);

test('settings are saved as they change: one status line, Retry when saving fails, the last change always lands', `
  await ready();
  await tab('settings');
  await type(q('#set-cover_nfc'), '0.8');
  q('#set-cover_nfc').blur();
  await until(() => last('cmd', 'settings.save'), 'saved by itself');
  eq(last('cmd', 'settings.save').args.settings, {cover_nfc: 0.8}, 'only the value changed: a save from another window stays');
  await sleep(700);
  assert(!byTest('waiting'), 'a save is never announced as a command still working');
  await fail(last('cmd', 'settings.save'), {code: 'internal', detail: 'disk full'});
  await until(() => byTest('settings-failed'), 'the failure is said on the status line');
  assert(!toasts().length && !document.body.innerText.includes('disk full'), 'once, and without what Python said');
  eq(q('#set-cover_nfc').value, '0.8 mm', 'what was typed is kept');
  await click(byTest('settings-retry'));
  await until(() => cmds('settings.save').length === 2, 'sent again');
  // a change made while that save is out goes after it
  await type(q('#set-cover_nfc'), '0.9');
  q('#set-cover_nfc').blur();
  await sleep(600);
  eq(cmds('settings.save').length, 2, 'one save out at a time');
  await reply(last('cmd', 'settings.save'), {...SETTINGS, cover_nfc: 0.8});
  await until(() => cmds('settings.save').length === 3, 'the newer value follows');
  eq(last('cmd', 'settings.save').args.settings.cover_nfc, 0.9, 'the last change');
  await reply(last('cmd', 'settings.save'), {...SETTINGS, cover_nfc: 0.9});
  await until(() => byTest('settings-saved'), 'saved');
  eq([text(byTest('settings-saved')), q('#set-cover_nfc').value], ['Saved', '0.9 mm'], 'the line says so and the field keeps the last value');
`);

test("a change made while a save is out never writes back over another window's setting", `
  await ready();
  await tab('settings');
  await type(q('#set-xy_clearance'), '0.4');
  q('#set-xy_clearance').blur();
  await until(() => last('cmd', 'settings.save'), 'saved');
  await type(q('#set-z_clearance'), '0.3');
  q('#set-z_clearance').blur();
  await sleep(600);
  eq(cmds('settings.save').length, 1, 'one save out at a time');
  await reply(last('cmd', 'settings.save'), {...SETTINGS, xy_clearance: 0.4, cover_magnet: 2});   // another window saved the cover
  await until(() => cmds('settings.save').length === 2, 'the newer change follows');
  eq(last('cmd', 'settings.save').args.settings, {z_clearance: 0.3}, "only this window's change, not the old cover");
  await reply(last('cmd', 'settings.save'), {...SETTINGS, xy_clearance: 0.4, z_clearance: 0.3, cover_magnet: 2});
  await until(() => byTest('settings-saved'), 'saved');
  eq(q('#set-cover_magnet').value, '2.0 mm', "the other window's cover shows");
`);

test('settings are one page: every section is in sight, with no list of pages', `
  await ready();
  await tab('settings');
  const visible = el => !!el && el.getClientRects().length > 0;
  eq(qa('#em-view-settings .oui-panel-title').filter(visible).map(text), ['Pockets', 'My presets', 'Old project copies', 'General'], 'four sections, all shown');
  assert(!q('.oui-settings-nav') && !q('.oui-settings-link') && !byTest('settings-back'), 'nothing to pick a page from');
  assert(visible(byTest('lang')) && visible(byTest('version')) && visible(byTest('copies-clear')), 'language, version and old copies without a click');
  const [left, right] = [q('#set-xy_clearance'), byTest('lang')].map(e => e.getBoundingClientRect());
  assert(right.left > left.right, 'two columns when there is room');
  const bar = q('.oui-settings-foot').getBoundingClientRect();
  assert(Math.abs(bar.bottom - innerHeight) <= 1, 'the status line is along the bottom edge: ' + bar.bottom);
`);

test('settings in a narrow window: one column, the status line stays, nothing overflows', `
  await ready();
  await tab('settings');
  const [first, second] = [q('#set-xy_clearance'), byTest('lang')].map(e => e.getBoundingClientRect());
  assert(second.top > first.bottom, 'one column');
  const bar = q('.oui-settings-foot').getBoundingClientRect();
  assert(bar.height > 0 && bar.bottom <= innerHeight + 1, 'the status line is in the window: ' + bar.bottom);
  assert(document.documentElement.scrollWidth <= innerWidth, 'nothing overflows');
`, { width: 480 });

test('a setting left empty is flagged on its row and nothing is saved until it has a value', `
  await ready();
  await tab('settings');
  await type(q('#set-cover_nfc'), '');
  q('#set-cover_nfc').blur();
  await settle();
  const row = q('#set-cover_nfc').closest('.oui-formrow');
  eq(text(q('[role=alert]', row)), 'Enter a value.', 'said on the row');
  await type(q('#set-xy_clearance'), '0.3');
  q('#set-xy_clearance').blur();
  await sleep(700);
  assert(!last('cmd', 'settings.save'), 'nothing is saved with a value missing');
  await type(q('#set-cover_nfc'), '0.7');
  q('#set-cover_nfc').blur();
  await until(() => last('cmd', 'settings.save'), 'saved once every value is there');
  eq([last('cmd', 'settings.save').args.settings.cover_nfc, last('cmd', 'settings.save').args.settings.xy_clearance], [0.7, 0.3], 'both changes');
  assert(!q('[role=alert]', row), 'flag gone');
`);

test('the language choice is sent to the plugin and the page follows it', `
  await ready();
  await tab('settings');
  await click(byTest('lang'));
  await until(() => qa('[role=option]').length === 8, 'language options');
  eq(qa('[role=option]').map(text).slice(1), ['English', 'Português (Brasil)', 'Español', 'Deutsch', '简体中文', 'Polski', 'Русский'], 'each language in its own name');
  await click(qa('[role=option]').find(o => text(o) === 'Português (Brasil)'));
  eq(last('ui_language').value, 'pt-BR', 'choice sent');
  eq(document.documentElement.lang, 'pt-BR', 'document language');
  eq(text(q('[data-tab=embed]')), 'Embutir', 'tabs follow');
  assert(text(byTest('embed-empty')).includes('Nenhum projeto carregado'), 'the page follows');
`);

test('three columns side by side: the form, the view and the list fill the window', `
  await loaded();
  const r = name => q(name).getBoundingClientRect();
  const form = r('.em-form'), view = r('.em-stage-panel'), list = r('.em-list');
  eq([Math.round(form.width), Math.round(list.width)], [320, 380], 'side columns');
  assert(form.right < view.left && view.right < list.left, 'in reading order: form, view, list');
  eq([form.top, list.top], [view.top, view.top], 'on one line');
  assert(form.height > innerHeight - 110 && Math.round(form.bottom) === Math.round(list.bottom) && list.bottom < innerHeight, 'the panels take the window height under the bar: ' + form.height);
  eq(document.documentElement.scrollHeight, innerHeight, 'and the page is one screen');
  // A classic scrollbar keeps its gutter reserved (scrollbar-gutter: stable) even while the page does not scroll; the
  // root's clientWidth then still counts the gutter, so the content is at most that wide, and narrower by the gutter.
  const root = document.documentElement;
  assert(root.scrollWidth <= root.clientWidth, 'nothing wider than the window: ' + root.scrollWidth + ' > ' + root.clientWidth);
  eq(getComputedStyle(document.documentElement).scrollbarGutter, 'stable', 'a scrollbar appearing does not narrow the page');
  const foot = r('.em-list .oui-panel-foot');
  assert(Math.abs(foot.bottom - list.bottom) < 2, 'Apply sits at the foot of the list');
  document.documentElement.style.setProperty('--orca-bg', '#151515');   // the host's theme, not the runner's
  await until(() => document.documentElement.classList.contains('orca-dark'), 'dark', 15000);
  eq(getComputedStyle(q('.em-form .oui-panel-head')).backgroundColor, 'rgba(0, 0, 0, 0)', 'panel headers are neutral: no tinted strip');
  eq(getComputedStyle(q('.em-form')).backgroundColor, 'rgb(45, 45, 49)', "panels are OrcaSlicer's panel grey");
  eq(getComputedStyle(q('.em-list .oui-panel-head .oui-panel-icon')).color, 'rgb(185, 220, 108)', 'the list icon is lime; nothing else in the header is');
  // The token, not the button's computed colour: that one is still in its 120 ms transition right after the theme changed.
  eq(getComputedStyle(document.documentElement).getPropertyValue('--oui-primary').trim(), '#00675b', "the primary action is OrcaSlicer's teal");
  eq(getComputedStyle(byTest('apply')).height, '32px', 'control height');
  eq(getComputedStyle(q('.em-form')).borderRadius, '6px', 'panel radius');
`);

test('one column when the window is narrow, in the order form, view, list; nothing overflows', `
  await loaded();
  const r = name => q(name).getBoundingClientRect();
  const form = r('.em-form'), view = r('.em-stage-panel'), list = r('.em-list');
  assert(form.bottom <= view.top && view.bottom <= list.top, 'stacked in order');
  const room = document.documentElement.clientWidth;   // the window less a classic scrollbar, where the system draws one
  eq([form.left, view.left, list.left], [16, 16, 16], 'page gutter');
  eq([form.width, view.width, list.width], [room - 32, room - 32, room - 32], 'full width');
  eq(document.documentElement.scrollWidth, room, 'nothing wider than the window');
  const bar = r('.oui-appbar');
  assert(r('.oui-appbar-tabs').top > r('.oui-appbar-id').top && bar.height < 110, 'tabs drop to a second line');
  for (const b of qa('button').filter(b => b.getClientRects().length && text(b))) assert(b.scrollWidth <= b.clientWidth + 1, 'label fits its button: ' + text(b));
  const bin = q('#rm-9').getBoundingClientRect(), icon = q('#rm-9 svg').getBoundingClientRect();
  assert(icon.left >= bin.left && icon.right <= bin.right && bin.right <= r('.em-list').right, 'and an icon button holds its icon, inside the panel');
`, { width: 480, lang: 'pt_BR' });

// ------------------------------------------------------------------ one scroll owner per view
// The foundation's NEST check (ui-foundation 5.17.1, scripts/shots.mjs): a box that scrolls inside another scrolling box,
// or inside a page that scrolls itself, is a scroll in a scroll. Popovers and dialogs (position: fixed) and boxes marked
// data-scroll-ok are left out. Every view, at the review's window sizes and OrcaSlicer's dock.
const NEST = `(() => {
  const scrolls = e => { const s = getComputedStyle(e); return /auto|scroll/.test(s.overflowY) && e.clientHeight > 0 && e.scrollHeight > e.clientHeight + 1; };
  const name = e => e.tagName.toLowerCase() + (typeof e.className === 'string' && e.className.trim() ? '.' + e.className.trim().split(/\\s+/).slice(0, 2).join('.') : '');
  const fixed = e => { for (let a = e; a; a = a.parentElement) if (getComputedStyle(a).position === 'fixed') return true; return false; };
  const all = [...document.querySelectorAll('body *')].filter(scrolls);
  const page = document.documentElement.scrollHeight > innerHeight + 1;
  return all.filter(e => !e.closest('[data-scroll-ok]') && !fixed(e)).flatMap(e => {
    const up = all.filter(a => a !== e && a.contains(e));
    return up.length ? [name(e) + ' in ' + up.map(name).join(' > ')] : page ? [name(e) + ' in the scrolling page'] : [];
  });
})()`;
// A project with many pockets already in it (a long list) and a plan with every warning (a tall plan in the form).
const MANY = `({...PROJECT, existing: Array.from({length: 24}, (_, i) => ({id: String(20 + i), object_id: '1', name: 'Embedder 6x3 magnet ' + i, label: '6x3 magnet', mode: 'embedded'}))})`;
const WARNED = `({...PLAN, warnings: ['thin_cover', 'nfc_near_magnet', 'breaks_surface', 'existing_gcode_at_layer', 'weak_magnet_hold', 'excessive_magnet_hold']})`;
const VIEWS = {
  'empty': `await ready();`,
  'loaded': `await loaded(${MANY});`,
  'planned': `await loaded(${MANY}); await place(${WARNED}); await settle();`,
  'settings': `await ready(); await tab('settings');`,
  'dialog': `await ready(); await tab('settings'); await until(() => last('cmd', 'copies.status'), 'status asked');
    await reply(last('cmd', 'copies.status'), {count: 3, bytes: 3 * 1024 * 1024, kept: 2, confirmation: 'seen', review: ['old.3mf']}); await click(byTest('copies-clear')); await until(() => q('.oui-dialog'), 'the question');`,
};
for (const [view, steps] of Object.entries(VIEWS)) for (const [width, height] of [[1280, 720], [1900, 1000], [420, 800], [380, 700], [960, 520]])
  test(`one scroll owner: ${view} at ${width}x${height}`, `
  ${steps}
  await settle(); await sleep(150);
  const nested = ${NEST};
  assert(!nested.length, 'a scroll in a scroll: ' + nested.join(' | '));
`, { width, height });

// ------------------------------------------------------------------ moving pockets
test('a pocket of the list taken in hand is changed by the form in place; a change that blocks it is not taken', `
  await loaded();
  await place(PLAN);
  await click(byTest('add'));
  await place({...PLAN, label: 'Second'});
  await click(byTest('add'));
  eq(text(byTest('staged-help')), 'Select a pocket to change it.', 'without the 3D view there is no dragging to offer');
  const picks = () => qa('.oui-listrow-pick');
  const pressed = () => picks().map(b => b.getAttribute('aria-pressed'));
  eq(pressed(), ['false', 'false'], 'nothing in hand at first');
  const before = cmds('pocket.plan').length;
  await click(picks()[1]);
  eq(pressed(), ['false', 'true'], 'the row is a toggle');
  eq(qa('[data-test=staged] li').map(li => li.hasAttribute('data-selected')), [false, true], 'and is marked');
  eq(text(q('.em-form .oui-panel-title')), 'Selected pocket', 'the form says what it changes');
  assert(byTest('done') && !byTest('add'), 'nothing to add: the pocket is on the list already');
  assert(text(byTest('plan-label')) === 'Second' && text(byTest('plan-at')).startsWith('X 100.0 · Y 100.0 · Z 20.0 mm'), 'its plan and where it is: ' + text(byTest('plan')));
  eq(cmds('pocket.plan').length, before, 'taking a pocket in hand plans nothing: it is shown as it is');
  await click(qa('[data-test=mode] button').find(b => text(b) === 'Open'));
  await until(() => cmds('pocket.plan').length > before, 'the change is planned');
  const m = last('cmd', 'pocket.plan');
  eq([m.args.mode, m.args.others.length], ['open', 1], 'the pocket in hand, checked against the other one only');
  await reply(m, {...PLAN, mode: 'open', pause_z: null, label: 'Second'});
  eq(rows('staged'), [['Ø6 × 3 mm disc', 'Cube · top · embedded · pause at Z 19.00 mm'], ['Second', 'Cube · top · open']], 'its row follows');
  eq(text(byTest('staged-count')), '2', 'no pocket was added');
  eq(qa('[data-test=pauses] li').map(text), ['Z 19.00 mm: insert 1 pc Ø6 × 3 mm disc'], 'the pauses follow too');
  await click(qa('[data-test=mode] button').find(b => text(b) === 'Embedded'));
  await until(() => cmds('pocket.plan').length > before + 1, 'planned again');
  await reply(last('cmd', 'pocket.plan'), {blocked: {code: 'no_floor', detail: ''}, preview: null, mode: 'embedded'});
  assert(notes().includes('The pocket stays as it was: no printed layer would sit under the pocket'), 'the refusal is said: ' + notes());
  eq(rows('staged')[1], ['Second', 'Cube · top · open'], 'and the pocket is as before');
  assert(text(q('#em-mode-note')).includes('Open at the surface'), 'the form shows it as it is again: ' + text(q('#em-mode-note')));
  eq(pressed(), ['false', 'true'], 'still in hand');
  await click(byTest('done'));
  eq(pressed(), ['false', 'false'], 'Done lets go of it');
  assert(byTest('add') && byTest('plan-empty') && text(q('.em-form .oui-panel-title')) === 'New pocket', 'the form is for a new pocket again');
  await click(picks()[0]);
  await click(btn('Remove 1 · Ø6 × 3 mm disc'));
  assert(byTest('add') && !byTest('done') && text(byTest('staged-count')) === '1', 'removing the pocket in hand lets go of it');
  await click(picks()[0]);
  await place(PLAN);
  eq(pressed(), ['false'], 'placing a new pocket lets go of the one in hand');
  eq(text(byTest('staged-count')), '1', 'and moves nothing');
`);

test('Apply waits while a change to a pocket of the list is still planned, then writes the change', `
  await loaded();
  await place(PLAN);
  await click(byTest('add'));
  await click(q('.oui-listrow-pick'));
  const before = cmds('pocket.plan').length;
  await click(qa('[data-test=mode] button').find(b => text(b) === 'Open'));
  await until(() => cmds('pocket.plan').length > before, 'the change is planned');
  assert(byTest('apply').disabled, 'Apply is off while the change is planned');
  await click(byTest('apply'));
  await settle();
  eq(cmds('project.apply').length, 0, 'nothing is written from the old row');
  await reply(last('cmd', 'pocket.plan'), {...PLAN, mode: 'open', pause_z: null});
  await until(() => !byTest('apply').disabled, 'the change is in its row: Apply is on again');
  await click(byTest('apply'));
  await until(() => last('cmd', 'project.apply'), 'apply sent');
  eq(last('cmd', 'project.apply').args.pockets.map(p => p.mode), ['open'], 'the copy gets the change');
`);

test('an auto fridge pocket taken in hand and left as it is can be applied', `
  await loaded();
  await click(byTest('auto-fridge-2'));
  await until(() => last('cmd', 'pocket.auto_fridge'), 'auto_fridge sent');
  // the arguments as Python's auto fridge writes them
  const mk = x => ({object: 0, part: 0, tri: 0, point: [x, 110, 0], mode: 'embedded', preset: 'magnet-disc-6x3', cover: 0.4, fridge: true, magnet_grade: 'N52'});
  const plan = {...PLAN, face: 'bottom', pause_z: 3.8, warnings: []};
  await reply(last('cmd', 'pocket.auto_fridge'), {count: 2, items: [{args: mk(104), plan}, {args: mk(116), plan}]});
  await until(() => rows('staged').length === 2, 'two staged');
  await click(q('.oui-listrow-pick'));
  await settle();
  assert(!byTest('apply').disabled, 'Apply is on: nothing in hand changed');
`);

test('a let-go change still planned for its row holds Apply back until its answer', `
  await loaded();
  await place(PLAN);
  await click(byTest('add'));
  await click(q('.oui-listrow-pick'));
  const before = cmds('pocket.plan').length;
  await click(qa('[data-test=mode] button').find(b => text(b) === 'Open'));
  await until(() => cmds('pocket.plan').length > before, 'the change is planned');
  await click(byTest('done'));
  assert(byTest('apply').disabled, 'Apply is off while the row waits for its plan');
  await answerPlans(args => ({...PLAN, mode: args.mode, pause_z: null}));
  await until(() => !byTest('apply').disabled, 'the row took the change: Apply is on again');
  await click(byTest('apply'));
  await until(() => last('cmd', 'project.apply'), 'apply sent');
  eq(last('cmd', 'project.apply').args.pockets.map(p => p.mode), ['open'], 'the copy gets the change');
`);

test('recover startup after both hello and preset listing fail', `
  await until(() => last('cmd', 'hello'), 'hello');
  await fail(last('cmd', 'hello'), {code: 'internal', detail: 'first'});
  await until(() => last('cmd', 'presets.list'), 'presets');
  await fail(last('cmd', 'presets.list'), {code: 'internal', detail: 'second'});
  await click(byTest('hello-retry'));
  await until(() => cmds('hello').length === 2, 'hello retry');
  await reply(last('cmd', 'hello'), {version: '0.1.0', settings: SETTINGS});
  await until(() => cmds('presets.list').length === 2, 'retry missing presets');
  await reply(last('cmd', 'presets.list'), PRESETS);
  await click(byTest('load'));
  await reply(last('cmd', 'project.load'), PROJECT);
  await serveChunks(5);
  const m = await place(PLAN);
  eq(m.args.preset, 'magnet-disc-6x3', 'the default insert is usable again');
`);

test('recover remaining controls after only the initial preset list fails', `
  await until(() => last('cmd', 'hello'), 'hello');
  await reply(last('cmd', 'hello'), {version: '0.1.0', settings: SETTINGS});
  await until(() => last('cmd', 'presets.list'), 'presets');
  await fail(last('cmd', 'presets.list'), {code: 'internal', detail: 'offline'});
  await until(() => byTest('hello-retry') && byTest('load').disabled, 'a missing list has a retry');
  await click(byTest('hello-retry'));
  await reply(last('cmd', 'hello'), {version: '0.1.0', settings: SETTINGS});
  await until(() => cmds('presets.list').length === 2, 'retry the absent list');
  await reply(last('cmd', 'presets.list'), PRESETS);
  await until(() => !byTest('load').disabled, 'can load again');
`);

test('recover remaining controls after the selected row fails a replan', `
  await loaded();
  await place(PLAN);
  await click(byTest('add'));
  await click(q('[data-test=staged] .oui-listrow-pick'));
  assert(byTest('plan-pause') && byTest('plan-size'), 'the current preview is visible');
  await tab('settings');
  const field = q('#set-cover_magnet');
  await type(field, '1.5'); field.blur();
  await until(() => last('cmd', 'settings.save'), 'saved');
  await reply(last('cmd', 'settings.save'), {...SETTINGS, cover_magnet: 1.5});
  await until(() => cmds('pocket.plan').length === 2, 'replanning');
  await fail(last('cmd', 'pocket.plan'), {code: 'internal', detail: 'temporary'});
  await tab('embed');
  eq(cmds('pocket.plan').length, 2, 'a failed selected plan waits for an explicit retry');
  assert(byTest('stale') && !byTest('plan-pause') && !byTest('plan-size') && byTest('apply').disabled, 'no stale instructions');
  await click(byTest('retry-plan'));
  await reply(last('cmd', 'pocket.plan'), {...PLAN, pause_z: 18.6});
  await until(() => !byTest('apply').disabled, 'the refreshed row is valid');
  eq(cmds('pocket.plan').length, 3, 'one request suffices for both views');
  assert(text(byTest('plan-pause')).includes('18.60') && text(byTest('staged')).includes('18.60'), 'updated together');
`);

test('recover remaining controls after removing the magnet next to a staged NFC tag', `
  await loaded();
  await place(PLAN);
  await click(byTest('add'));
  await choose(byTest('preset'), 'Ø25 mm sticker');
  const tag = {...PLAN, kind: 'nfc', label: '25 mm NFC sticker'};
  await place({...tag, warnings: ['nfc_near_magnet']});
  await click(byTest('add'));
  assert(byTest('row-warning'), 'warning where both are staged');
  await click(q('[data-test=staged] button[aria-label]'));
  await until(() => cmds('pocket.plan').length === 3, 'the surviving tag is checked again');
  assert(!last('cmd', 'pocket.plan').args.others, 'the removed magnet stays out of proximity checks');
  await reply(last('cmd', 'pocket.plan'), tag);
  await until(() => !byTest('row-warning') && !byTest('apply').disabled, 'no obsolete proximity warning');
`);

test('recover a rejected or absent replan with the original row still editable', `
  await loaded();
  await place(PLAN);
  await click(byTest('add'));
  await tab('settings');
  const field = q('#set-cover_magnet');
  await type(field, '1.5'); field.blur(); await settle();
  await until(() => last('cmd', 'settings.save'), 'saved');
  await reply(last('cmd', 'settings.save'), {...SETTINGS, cover_magnet: 1.5});
  await until(() => cmds('pocket.plan').length === 2, 'replanning');
  const row = last('cmd', 'pocket.plan');
  await fail(row, {code: 'internal', detail: 'temporary bridge failure'});
  await tab('embed');
  assert(byTest('stale') && byTest('apply').disabled, 'the old preview cannot be applied');
  eq(rows('staged').length, 1, 'the row is kept');
  const expire = deadline(20000);
  await click(byTest('retry-plan'));
  const lost = last('cmd', 'pocket.plan');
  eq(lost.args, row.args, 'retry the same row');
  await expire();
  assert(!byTest('retry-plan').disabled && byTest('apply').disabled, 'a missing reply can be retried');
  await click(byTest('retry-plan'));
  await reply(last('cmd', 'pocket.plan'), {...PLAN, pause_z: 18.6});
  await until(() => !byTest('apply').disabled, 'valid preview');
  await reply(lost, PLAN);
  assert(!byTest('stale') && text(byTest('staged')).includes('18.60'), 'the expired reply is ignored');
`);

test('recover a lost replan by loading a new job without waiting for the old reply', `
  await loaded();
  await place(PLAN);
  await click(byTest('add'));
  await tab('settings');
  const field = q('#set-cover_magnet');
  await type(field, '1.5'); field.blur(); await settle();
  await until(() => last('cmd', 'settings.save'), 'saved');
  await reply(last('cmd', 'settings.save'), {...SETTINGS, cover_magnet: 1.5});
  await until(() => cmds('pocket.plan').length === 2, 'replanning');
  const lost = last('cmd', 'pocket.plan');
  await tab('embed');
  await click(byTest('reload'));
  await confirmReload();
  await reply(last('cmd', 'project.load'), {...PROJECT, job: 'next'});
  await serveChunks(5);
  await place(PLAN);
  await click(byTest('add'));
  assert(!byTest('apply').disabled, 'the prior job cannot hold Apply');
  await fail(lost, {code: 'internal', detail: 'old'});
  assert(!byTest('apply').disabled && !byTest('stale'), 'an old fault cannot mark the new rows stale');
`);

test('recover missing mesh chunks and a dropped move', `
  await ready();
  await click(byTest('load'));
  let expire = deadline(20000);
  await reply(last('cmd', 'project.load'), PROJECT);
  await until(() => open('mesh.chunk').length, 'first chunk');
  answered.add(last('cmd', 'mesh.chunk').id);
  await expire();
  await click(byTest('mesh-retry'));
  await serveChunks(5);
  await place(PLAN);
  await click(byTest('add'));
  await click(q('.oui-listrow-pick'));
  await click(qa('[data-test=mode] button').find(b => text(b) === 'Open'));
  await until(() => cmds('pocket.plan').length === 2, 'the change is planned');
  expire = deadline(20000);
  await click(byTest('done'));
  await expire();
  assert(byTest('apply').disabled && byTest('stale'), 'the unacknowledged move stays pending for review');
  await click(byTest('retry-plan'));
  eq(last('cmd', 'pocket.plan').args.mode, 'open', 'keep the attempted edit');
  await reply(last('cmd', 'pocket.plan'), {...PLAN, mode: 'open', pause_z: null});
  await until(() => !byTest('apply').disabled, 'retry released the move guard');
`);

test('recover a late Apply including the path while an identical retry is pending', `
  await loaded();
  await place({...PLAN, revision: 'original'});
  await click(byTest('add'));
  const expire = deadline(300000);
  await click(byTest('apply'));
  const first = last('cmd', 'project.apply');
  assert(byTest('reload').disabled, 'no reload while writing');
  eq(first.args.pockets[0].revision, 'original', 'Apply is bound to the preview');
  await expire();
  assert(byTest('apply-unknown') && !byTest('apply').disabled, 'explain how to retrieve a result');
  assert(byTest('staged').inert, 'the exact request stays frozen');
  eq(cmds('project.apply').length, 1, 'no automatic retry');
  await click(byTest('apply'));
  const second = last('cmd', 'project.apply');
  eq(second.args, first.args, 'same operation');
  await reply(first, SAVED);
  await until(() => byTest('result'), 'the original success has its saved copy');
  await fail(second, {code: 'apply_busy', detail: ''});
  assert(byTest('result') && !byTest('staged'), 'a racing refusal cannot undo success');
  await click(byTest('saved-open'));
  eq(last('cmd', 'project.open').args.path, SAVED.path, 'open the exact saved file');
`);

test('recover a lost Apply through a busy reply and the saved result on retry', `
  await loaded();
  await place(PLAN);
  await click(byTest('add'));
  const expire = deadline(300000);
  await click(byTest('apply'));
  const first = last('cmd', 'project.apply');
  await expire();
  await click(byTest('apply'));
  await fail(last('cmd', 'project.apply'), {code: 'apply_busy', detail: ''});
  assert(byTest('apply-unknown') && byTest('staged').inert, 'still saving');
  await click(byTest('apply'));
  eq(last('cmd', 'project.apply').args, first.args, 'retry cannot change the operation');
  await reply(last('cmd', 'project.apply'), SAVED);
  await until(() => byTest('result'), 'retry retrieved the saved result');
  await until(() => !alerts().includes('failed'), 'the busy notice leaves after a successful retry');
  await fail(first, {code: 'internal', detail: 'late'});
  assert(!alerts().includes('failed') && byTest('result'), 'the old failure cannot replace a confirmed result');
`);

test('recover a late Load and ignore an older delayed Load after a retry', `
  await loaded();
  let expire = deadline(300000);
  await click(byTest('reload'));
  const first = last('cmd', 'project.load');
  await expire();
  assert(byTest('load-unknown') && !byTest('apply'), 'no changes to an uncertain job');
  await reply(first, {...PROJECT, job: 'late', name: 'late'});
  await serveChunks(5);
  eq(text(byTest('project-name')), 'late', 'a late Load installs the new project');
  expire = deadline(300000);
  await click(byTest('reload'));
  const old = last('cmd', 'project.load');
  await expire();
  await click(byTest('reload'));
  await reply(last('cmd', 'project.load'), {...PROJECT, job: 'latest', name: 'latest'});
  await serveChunks(5);
  await reply(old, {...PROJECT, job: 'old', name: 'old'});
  eq(text(byTest('project-name')), 'latest', 'a superseded reply stays out');
`);

test('recover a stale preview from another window and wait for review before another Apply', `
  await loaded();
  await place({...PLAN, revision: 'old'});
  await click(byTest('add'));
  await click(byTest('apply'));
  await fail(last('cmd', 'project.apply'), {code: 'stale_preview', detail: ''});
  assert(byTest('apply').disabled, 'wait for a new preview');
  await until(() => cmds('hello').length === 2, 'read shared settings');
  await reply(last('cmd', 'hello'), {version: '0.1.0', settings: {...SETTINGS, cover_magnet: 3}});
  await until(() => cmds('presets.list').length === 2, 'read shared presets');
  await reply(last('cmd', 'presets.list'), PRESETS);
  await until(() => cmds('pocket.plan').length === 2, 'new preview');
  await reply(last('cmd', 'pocket.plan'), {...PLAN, pause_z: 17.2, revision: 'new'});
  await until(() => !byTest('apply').disabled, 'ready for review');
  eq(cmds('project.apply').length, 1, 'no automatic Apply');
  assert(text(byTest('staged')).includes('17.20'), 'review the new height');
  await click(byTest('apply'));
  eq(last('cmd', 'project.apply').args.pockets[0].revision, 'new', 'only the reviewed plan');
`);

test('an Apply answer that comes after another project was loaded leaves that project alone', `
  await loaded();
  await place(PLAN);
  await click(byTest('add'));
  const expire = deadline(300000);
  await click(byTest('apply'));
  await until(() => last('cmd', 'project.apply'), 'apply sent');
  const out = last('cmd', 'project.apply');
  await expire();   // after a timeout the user can explicitly abandon this job
  await click(byTest('reload'));
  await confirmReload();   // pockets are staged: the bar asks first (EMB-012)
  await until(() => cmds('project.load').length === 2, 'loads again');
  await reply(last('cmd', 'project.load'), {...PROJECT, job: 'j2', name: 'other'});
  await serveChunks(5);
  await until(() => !byTest('fallback-place').disabled, 'meshes ready');
  await place(PLAN);
  await click(byTest('add'));
  await reply(out, {path: '/storage/cube-embedder-20261114-120000-j1.3mf', name: 'cube-embedder-20261114-120000-j1.3mf', pockets: 1, removed: 0, pauses: [], warnings: [], pruned: 0});
  await settle();
  assert(!byTest('result-banner') && !byTest('result'), 'no result of the old project shows under the new one');
  assert(text(byTest('earlier')).includes('cube-embedder-20261114-120000-j1.3mf'), 'earlier copy is still available separately');
  await click(q('[data-test=earlier] summary'));
  await until(() => q('[data-test=earlier] [data-test=saved-open]'), 'the old result has its own Open action');
  eq(text(byTest('staged-count')), '1', 'the new project keeps its staged pocket');
  assert(byTest('apply') && !byTest('apply').disabled, 'and can still be applied');
`);

test('a click on a pocket selects it, a click on its row too; Escape and a click on nothing let go of it', `
  await loaded3d();
  eq([stage().getAttribute('role'), stage().tabIndex, stage().getAttribute('aria-label')], ['application', 0, '3D view'], 'the view is one focusable widget');
  const keys = q('#' + stage().getAttribute('aria-describedby'));
  assert(keys.classList.contains('oui-sr') && text(keys).includes('arrow keys move it 0.5 mm'), 'its keys are described: ' + text(keys));
  assert(text(q('.em-hint')).includes('drag a pocket to move it'), 'the hint says a pocket can be dragged: ' + text(q('.em-hint')));
  const m = await place3d(TOP_A);
  assert(Math.abs(m.args.point[2] - 20) < 1e-3 && dist(m.args.point, [100, 100, 20]) < 3, 'the spot is on the top face: ' + m.args.point);
  await click(byTest('add'));
  eq(text(byTest('staged-help')), 'Select a pocket to change it. Drag it in the 3D view to move it.', 'the list says how');
  const pressed = () => q('.oui-listrow-pick').getAttribute('aria-pressed');
  eq(pressed(), 'false', 'on the list, not in hand');
  eq(await clickAt(TOP_A), null, 'a click on a pocket places nothing');
  eq(pressed(), 'true', 'it takes the pocket in hand, and its row shows it');
  assert(byTest('done') && text(byTest('plan-pause')).includes('19'), 'the form shows the pocket');
  eq(document.activeElement, stage(), 'the keyboard is in the view');
  await press('Escape');
  eq(pressed(), 'false', 'Escape lets go');
  assert(byTest('add') && byTest('plan-empty'), 'back to a new pocket');
  await click(q('.oui-listrow-pick'));
  eq(pressed(), 'true', 'the row takes it in hand as well');
  eq(await clickAt(NOTHING), null, 'beside the part there is nothing to place');
  eq(pressed(), 'false', 'a click on nothing lets go');
  await click(q('.oui-listrow-pick'));
  const fresh = await clickAt(FRONT);
  assert(fresh && Math.abs(fresh.args.point[1] - 90) < 1e-3, 'a click on a face places a new pocket there: ' + (fresh && fresh.args.point));
  eq([pressed(), text(byTest('staged-count')), fresh.args.others.length], ['false', '1', 1], 'the pocket that was in hand is let go, not moved');
`, { gl: true });

test('dragging a pocket slides it over the surface: the camera stays, one plan is out at a time, the release plans like a click', `
  await loaded3d();
  await click(q('#f-center'));
  const m = await place3d(TOP_A);
  eq(m.args.center, true, 'placed with Centre on the face');
  const before = cmds('pocket.plan').length;
  await dragTo(TOP_A, TOP_B);
  assert(stage().hasAttribute('data-drag'), 'the pocket is being dragged');
  eq(cmds('pocket.plan').length, before + 1, 'one plan is out, however many moves');
  const live = last('cmd', 'pocket.plan');
  assert(!('center' in live.args) && !q('#f-center').checked, 'centring is off for a pocket moved by hand');
  assert(live.args.point[0] > m.args.point[0] + 0.2 && Math.abs(live.args.point[2] - 20) < 1e-3, 'planned on the way, on the surface: ' + live.args.point);
  answered.add(live.id);
  await reply(live, planAt(live.args, {warnings: ['breaks_surface']}));
  assert(qa('[data-test=plan-warning]').map(text).join().includes('reaches outside the part'), 'a warning shows while dragging');
  await until(() => open('pocket.plan').length === 1, 'the newest spot is planned once the answer is in');
  eq(cmds('pocket.plan').length, before + 2, 'and only that one');
  const there = await answerPlans(() => TILTED);
  assert(text(byTest('plan-blocked')).includes('the face is tilted'), 'a spot that blocks the pocket says so while dragging');
  await sleep(300);
  eq(cmds('pocket.plan').length, before + 2, 'nothing more is asked while the pointer rests');
  await drop(TOP_B);
  assert(!stage().hasAttribute('data-drag'), 'released');
  await until(() => open('pocket.plan').length === 1, 'the release plans where the pocket lies');
  const final = open('pocket.plan')[0];
  eq(final.args, there.args, 'the same arguments as a click there, without center');
  assert(final.args.point[0] - m.args.point[0] > 2 && Math.abs(final.args.point[2] - 20) < 1e-3, 'well to the right, on the top face: ' + final.args.point);
  await answerPlans(() => TILTED);
  assert(text(byTest('plan-blocked')).includes('the face is tilted') && byTest('add').disabled, 'a new pocket dropped on a blocked spot stays there, flagged, as after a click');
  await press('Delete');
  assert(byTest('plan-empty'), 'Delete drops the pocket in hand');
  const again = await clickAt(TOP_A);
  assert(dist(again.args.point, m.args.point) < 1e-3, 'the camera did not turn under the drag: ' + again.args.point + ' vs ' + m.args.point);
`, { gl: true });

test('a pocket of the list dropped where it cannot be made goes back; a good drop updates its row, the pauses and Apply', `
  await loaded3d();
  const m = await place3d(TOP_A);
  await click(byTest('add'));
  await dragTo(TOP_A, TOP_B);
  eq(q('.oui-listrow-pick').getAttribute('aria-pressed'), 'true', 'dragging a pocket of the list takes it in hand');
  assert(!open('pocket.plan')[0].args.others, 'it is not checked against itself');
  await answerPlans(planAt);
  eq(rows('staged'), [['Ø6 × 3 mm disc', 'Cube · top · embedded · pause at Z 19.00 mm']], 'the list waits for the release');
  await drop(TOP_B);
  await until(() => open('pocket.plan').length === 1, 'the release plans');
  await answerPlans(() => TILTED);
  assert(notes().includes('The pocket stays as it was: the face is tilted'), 'the refusal is said: ' + notes());
  eq(rows('staged'), [['Ø6 × 3 mm disc', 'Cube · top · embedded · pause at Z 19.00 mm']], 'the pocket is where it was');
  assert(text(byTest('plan-pause')).includes('19') && q('.oui-listrow-pick').getAttribute('aria-pressed') === 'true', 'still in hand, as it was');
  await dragTo(TOP_A, TOP_B);
  await answerPlans(planAt);
  await drop(TOP_B);
  await until(() => open('pocket.plan').length === 1, 'the release plans');
  const final = open('pocket.plan')[0];
  await answerPlans(args => planAt(args, {pause_z: 12.4}));
  eq(rows('staged'), [['Ø6 × 3 mm disc', 'Cube · top · embedded · pause at Z 12.40 mm']], 'the row follows the move');
  eq(qa('[data-test=pauses] li').map(text), ['Z 12.40 mm: insert 1 pc Ø6 × 3 mm disc'], 'and so do the pauses');
  assert(!notes().includes('stays as it was'), 'the refusal is gone: ' + notes());
  eq(text(byTest('staged-count')), '1', 'no pocket was added');
  await click(byTest('apply'));
  await until(() => last('cmd', 'project.apply'), 'apply sent');
  const written = last('cmd', 'project.apply').args.pockets;
  const { job, ...moved } = final.args;
  eq(written, [moved], 'Apply writes the pocket where it was dropped');
  assert(written[0].point[0] - m.args.point[0] > 2, 'which is not where it was placed: ' + written[0].point);
`, { gl: true });

test('arrow keys step the pocket in hand along its face, R turns it, Delete removes it; a held key never floods the plugin', `
  await loaded3d();
  const m = await place3d(TOP_A);
  eq(document.activeElement, stage(), 'a click puts the keyboard in the view');
  const where = text(byTest('plan-at'));
  await press('ArrowRight');
  await until(() => open('pocket.plan').length === 1, 'the step is planned');
  let step = await answerPlans(planAt);
  assert(Math.abs(dist(step.args.point, m.args.point) - 0.5) < 1e-3 && step.args.point[0] > m.args.point[0], 'half a millimetre to the right: ' + step.args.point);
  assert(Math.abs(step.args.point[2] - 20) < 1e-3, 'along the face');
  assert(text(byTest('plan-at')) !== where, 'the position follows: ' + text(byTest('plan-at')));
  assert(byTest('plan-at-live').getAttribute('aria-live') === 'polite' && text(byTest('plan-at-live')).endsWith(text(byTest('plan-at'))), 'and is said in a live region, so a move is announced');
  const from = step.args.point;
  await press('ArrowUp', true);
  await until(() => open('pocket.plan').length === 1, 'the big step is planned');
  step = await answerPlans(planAt);
  assert(Math.abs(dist(step.args.point, from) - 5) < 1e-3, 'Shift: 5 mm: ' + step.args.point);
  const start = step.args.point, base = cmds('pocket.plan').length;
  await sleep(150);   // past the pause between two plans, so the first press is planned at once
  // a held key: no waiting between repeats, nor for the page to settle, which under load could outlast PLAN_WAIT_MS
  await press('ArrowRight', false, true); await press('ArrowRight', false, true); await press('ArrowRight', false, true);
  await sleep(300);
  eq(cmds('pocket.plan').length, base + 1, 'one plan is out while the key repeats');
  await answerPlans(planAt);
  await until(() => cmds('pocket.plan').length === base + 2, 'then the newest spot is planned');
  await answerPlans(planAt);
  step = last('cmd', 'pocket.plan');
  assert(Math.abs(dist(step.args.point, start) - 1.5) < 1e-3, 'three steps on: ' + step.args.point);
  await sleep(300);
  eq(cmds('pocket.plan').length, base + 2, 'and only once');
  for (let k = 0; k < 6 && !notes().includes('no face there'); k++) { await press('ArrowUp', true); await sleep(150); await answerPlans(planAt); }
  assert(notes().includes('There is no face there'), 'the face ends: ' + notes());
  const edge = cmds('pocket.plan').length;
  await press('ArrowUp', true);
  await sleep(300);
  eq(cmds('pocket.plan').length, edge, 'and nothing is planned past it');
  assert(notes().includes('There is no face there'), 'the line stays while the pocket is at the edge: ' + notes());
  await press('r');
  await until(() => open('pocket.plan').length === 1, 'the turn is planned');
  step = await answerPlans(planAt);
  eq(step.args.spin, 15, 'R: 15 degrees');
  assert(text(byTest('plan-at')).endsWith('turned 15°') && !notes().includes('no face there'), 'said with the position: ' + text(byTest('plan-at')));
  await press('r', true);
  await until(() => open('pocket.plan').length === 1, 'the turn back is planned');
  step = await answerPlans(planAt);
  assert(!('spin' in step.args), 'Shift+R turns it back');
  await click(byTest('add'));
  await click(q('.oui-listrow-pick'));
  stage().focus();
  await press('ArrowLeft');
  await until(() => open('pocket.plan').length === 1, 'a pocket of the list steps too');
  assert(!open('pocket.plan')[0].args.others, 'not checked against itself');
  await answerPlans(args => planAt(args, {pause_z: 12.4}));
  eq(rows('staged')[0][1], 'Cube · top · embedded · pause at Z 12.40 mm', 'its row follows');
  await press('Delete');
  assert(byTest('staged-empty') && text(byTest('staged-count')) === '0' && byTest('add'), 'Delete takes it off the list');
`, { gl: true });

test('a pocket of the list let go before its move is planned still moves; a move that cannot be made says so', `
  await loaded3d();
  await place3d(TOP_A);
  await click(byTest('add'));
  await dragTo(TOP_A, TOP_B);
  await answerPlans(planAt);
  await drop(TOP_B);
  await until(() => open('pocket.plan').length === 1, 'the release plans');
  await press('Escape');
  eq(q('.oui-listrow-pick').getAttribute('aria-pressed'), 'false', 'Escape let go of it before the answer came');
  await answerPlans(args => planAt(args, {pause_z: 12.4}));
  eq(rows('staged'), [['Ø6 × 3 mm disc', 'Cube · top · embedded · pause at Z 12.40 mm']], 'the row moved all the same');
  await click(q('.oui-listrow-pick'));
  stage().focus();
  await press('ArrowLeft');
  await until(() => open('pocket.plan').length === 1, 'the step is planned');
  await click(byTest('done'));
  await answerPlans(args => planAt(args, {pause_z: 7.2}));
  eq(rows('staged')[0][1], 'Cube · top · embedded · pause at Z 7.20 mm', 'Done before the answer keeps the step');
  await click(q('.oui-listrow-pick'));
  stage().focus();
  await press('ArrowLeft');
  await until(() => open('pocket.plan').length === 1, 'the step is planned');
  await press('Escape');
  await answerPlans(() => TILTED);
  eq(rows('staged')[0][1], 'Cube · top · embedded · pause at Z 7.20 mm', 'a step that cannot be made leaves the row');
  assert(toasts().map(toastText).join(' | ').includes('The pocket stays as it was: the face is tilted'), 'and says so: ' + toasts().map(toastText));
  eq(q('.oui-listrow-pick').getAttribute('aria-pressed'), 'false', 'without taking it back in hand');
`, { gl: true });

test('Add pocket waits for the plan of where the pocket is; the plan is announced when the drag ends', `
  await loaded3d();
  await place3d(TOP_A);
  assert(!byTest('add').disabled, 'planned: it can be added');
  await press('ArrowRight');
  await until(() => open('pocket.plan').length === 1, 'the step is planned');
  assert(byTest('add').disabled, 'not while the step is planned');
  await answerPlans(planAt);
  assert(!byTest('add').disabled, 'then it can');
  await dragTo(TOP_A, TOP_B);
  eq([q('#em-plan-state'), byTest('plan-at-live')].map(e => e.getAttribute('aria-live')), ['off', 'off'], 'the plan is not read out on every move of a drag');
  await answerPlans(planAt);
  assert(byTest('add').disabled, 'nor while dragging');
  await drop(TOP_B);
  await until(() => open('pocket.plan').length === 1, 'the release plans');
  eq(q('#em-plan-state').getAttribute('aria-live'), 'polite', 'the plan of the drop is read out');
  assert(byTest('add').disabled, 'nor before the release is planned');
  const final = await answerPlans(planAt);
  await click(byTest('add'));
  await click(byTest('apply'));
  await until(() => last('cmd', 'project.apply'), 'apply sent');
  eq(last('cmd', 'project.apply').args.pockets.map(p => p.point), [final.args.point], 'the pocket added is the one dropped');
`, { gl: true });

test('keyboard placement starts an NFC pocket, edits, rotates and applies without a pointer', `
  await ready();
  const enter = async el => { el.focus(); await press('Enter'); };
  await enter(byTest('load'));
  await until(() => last('cmd', 'project.load'), 'load from the keyboard');
  await reply(last('cmd', 'project.load'), PROJECT);
  await serveChunks(5);
  await until(() => canvas(), 'WebGL is present');
  const preset = q('[aria-labelledby=ins-l][role=combobox]');
  preset.focus();
  await press('Enter'); await press('ArrowDown'); await press('Enter');
  await enter(stage());
  assert(byTest('manual-place').open && document.activeElement === byTest('fallback-place'), 'Enter opens the controls and focuses Place');
  await press('Enter');
  await until(() => last('cmd', 'pocket.plan'), 'first hit without a pointer');
  const first = await answerPlans(a => planAt(a, {label: '25 mm NFC sticker', kind: 'nfc'}));
  eq([first.args.preset, first.args.point], ['nfc-sticker-25', [100,100,20]], 'a non-magnet on a model surface');
  await enter(byTest('add'));
  await enter(q('[data-test=staged] .oui-listrow-pick'));
  stage().focus();
  await press('ArrowRight');
  await until(() => open('pocket.plan').length, 'keyboard step');
  const step = await answerPlans(planAt);
  assert(Math.abs(dist(step.args.point, first.args.point) - 0.5) < 0.001, 'moved half a millimetre');
  await press('r');
  await until(() => open('pocket.plan').length, 'keyboard turn');
  await answerPlans(planAt);
  await press('Escape');
  await enter(byTest('apply'));
  const saved = last('cmd', 'project.apply').args.pockets[0];
  eq([saved.point, saved.spin, saved.preset], [step.args.point, 15, first.args.preset], 'Apply keeps the keyboard edits');
`, { gl: true });

test('keyboard placement chooses a normal part and offset and restores focus after removing a row', `
  await ready();
  await click(byTest('load'));
  const parts = [part(0), {...part(1), name: 'Hole', subtype: 'negative_part'}, {...part(2), name: 'Wing'}];
  await reply(last('cmd', 'project.load'), {...PROJECT, objects: [object(0, {parts})]});
  await serveChunks(15);
  await click(byTest('fallback-part'));
  await until(() => qa('[role=option]').length, 'normal parts');
  eq(qa('[role=option]').length, 2, 'no negative parts');
  await click(qa('[role=option]').find(el => text(el).includes('Wing')));
  await click(byTest('offsets'));
  await type(q('#offset-a'), '3'); q('#offset-a').blur();
  await type(q('#offset-b'), '-2'); q('#offset-b').blur();
  const m = await place(PLAN);
  eq([m.args.part, m.args.point], [2, [103,98,20]], 'the selected part and point');
  await click(byTest('add'));
  await click(q('[data-test=staged] .oui-listrow-pick'));
  eq(text(byTest('fallback-move')), 'Move here', 'the selected row can be moved without WebGL');
  eq(text(byTest('fallback-place')), 'New pocket', 'a new pocket can still be started without changing the selected one');
  await type(q('#offset-a'), '-3'); q('#offset-a').blur();
  const moved = await place(PLAN, 'fallback-move');
  eq([moved.args.part, moved.args.point], [2, [97,98,20]], 'move on the same chosen part');
  eq(rows('staged').length, 1, 'Move updates the same row');
  await click(byTest('done'));
  await type(q('#offset-a'), '6'); q('#offset-a').blur();
  await place(PLAN);
  await click(byTest('add'));
  for (const n of [1, 0]) {
    q('[data-test=staged] button[aria-label]').focus();
    await press('Enter');
    eq(rows('staged').length, n, 'one row removed');
    const target = n ? q('[data-test=staged] .oui-listrow-pick') : byTest('fallback-place');
    assert(document.activeElement === target, 'focus follows removal to the next action');
  }
  assert(document.documentElement.scrollWidth <= innerWidth, 'no horizontal overflow');
`, { width: 420 });

test('keyboard placement cannot rotate a wall slot with R and Open restores rotation', `
  await loaded3d();
  await place3d(FRONT, {shape: 'slot'});
  const n = cmds('pocket.plan').length;
  stage().focus();
  await press('r'); await press('R', true);
  assert(q('#f-spin').disabled && !text(byTest('plan-at')).includes('turned'), 'no ineffective rotation');
  eq(cmds('pocket.plan').length, n, 'no unchanged request');
  await click(qa('[data-test=mode] button').find(b => text(b) === 'Open'));
  await until(() => open('pocket.plan').length, 'Open');
  await answerPlans(planAt);
  stage().focus();
  await press('r');
  await until(() => open('pocket.plan').length, 'rotation is back');
  eq(last('cmd', 'pocket.plan').args.spin, 15, 'effective open turn');
`, { gl: true });

test('keyboard placement recovers when the WebGL context disappears mid-drag', `
  await loaded3d();
  const first = await place3d(TOP_A);
  await click(byTest('add'));
  await dragTo(TOP_A, TOP_B);
  assert(byTest('apply').disabled, 'drag in progress');
  canvas().dispatchEvent(new Event('webglcontextlost', {cancelable: true}));
  await until(() => byTest('no3d') && !byTest('viewer'), 'numeric picker took over');
  await dropAfterLoss();
  await answerPlans(planAt);
  await until(() => !byTest('apply').disabled, 'the cancelled drag releases Apply');
  assert(document.activeElement === byTest('fallback-place'), 'focus is on an available placement control');
  await click(byTest('apply'));
  eq(last('cmd', 'project.apply').args.pockets[0].point, first.args.point, 'restore the position before the drag');
  async function dropAfterLoss() { await pointer('mouseReleased', 0, 0); }
`, { gl: true });

test('a lost WebGL context hands over to the numeric form instead of a blank view (EMB-019)', `
  await loaded3d();
  canvas().dispatchEvent(new Event('webglcontextlost', {cancelable: true}));
  await until(() => byTest('fallback-place') && !byTest('viewer'), 'the numeric form took over');
`, { gl: true });

test('with Centre on the face the pocket is shown, and the arrows step it, from the middle of the face', `
  await loaded3d();
  await click(q('#f-center'));
  const MID = [100, 100, 20];
  const m = await clickAt(TOP_B);
  assert(m && m.args.center && dist(m.args.point, MID) > 2, 'clicked well off the middle: ' + (m && m.args.point));
  await answerPlans(args => args.center ? planAt({...args, point: MID}, {point: MID}) : planAt(args, {point: args.point}));
  assert(/^X 100(\\.0)? · Y 100(\\.0)? · Z 20(\\.0)? mm$/.test(text(byTest('plan-at'))), 'the position is where the pocket was planned: ' + text(byTest('plan-at')));
  await press('ArrowRight');
  await until(() => open('pocket.plan').length === 1, 'the step is planned');
  const step = open('pocket.plan')[0];
  assert(Math.abs(dist(step.args.point, MID) - 0.5) < 1e-3 && step.args.point[0] > MID[0], 'half a millimetre right of the middle: ' + step.args.point);
  assert(!('center' in step.args), 'no longer centred');
`, { gl: true });

test('in one column a scroll made while the view has the focus is not undone when the plan above grows', `
  await loaded3d();
  const top = () => canvas().getBoundingClientRect().top;
  const m = await clickAt(FRONT);
  assert(m && document.activeElement === stage(), 'the view has the focus and a plan is out');
  const y = scrollY;
  window.scrollBy(0, -80);
  await settle();
  assert(scrollY < y - 40, 'scrolled: ' + y + ' to ' + scrollY);
  const after = top();
  await answerPlans(planAt);
  await until(() => !document.getAnimations().some(a => a.playState === 'running'), 'animations over');
  await frame(); await frame();
  assert(Math.abs(top() - after) <= 2, 'the view stays where the user scrolled it: ' + after + ' to ' + top());
`, { gl: true, width: 480 });

test('a click beside the pocket of the list in hand starts a new pocket without the shape of that pocket', `
  await loaded3d();
  await place3d(TOP_A);
  await click(byTest('add'));
  await click(q('.oui-listrow-pick'));
  assert(await clickAt(FRONT), 'a new pocket is planned');
  const p = spot(FRONT);
  await pointer('mouseMoved', p.x + 1, p.y);
  await settle();
  assert(!stage().hasAttribute('data-over'), 'nothing to grab there before the new pocket is planned');
  await answerPlans(planAt);
  await pointer('mouseMoved', p.x, p.y);
  await settle();
  assert(stage().hasAttribute('data-over'), 'then its own shape is');
`, { gl: true });

test('a click on the pocket of the list in hand keeps it in hand; on a new pocket it places that pocket again', `
  await loaded3d();
  const m = await place3d(TOP_A);
  await click(byTest('add'));
  await click(q('.oui-listrow-pick'));
  eq(await clickAt(TOP_A), null, 'nothing is planned');
  eq([q('.oui-listrow-pick').getAttribute('aria-pressed'), text(byTest('staged-count'))], ['true', '1'], 'it stays in hand, and no pocket is added');
  assert(byTest('done'), 'Done is still offered');
  await click(byTest('done'));
  const fresh = await place3d(FRONT);
  const again = await clickAt(FRONT);
  assert(again && dist(again.args.point, fresh.args.point) < 1e-2, 'a new pocket is placed again where its own shape is clicked: ' + (again && again.args.point));
`, { gl: true });

test('a pocket of the list let go twice before the answers come takes the newest move, though the older answer comes first', `
  await loaded3d();
  await place3d(TOP_A);
  await click(byTest('add'));
  await dragTo(TOP_A, TOP_B);
  await answerPlans(planAt);
  await drop(TOP_B);
  await until(() => open('pocket.plan').length === 1, 'the release plans');
  await press('Escape');
  await until(() => open('pocket.plan').length === 2, 'letting go plans the drop for the row');
  const first = last('cmd', 'pocket.plan');
  await click(q('.oui-listrow-pick'));
  stage().focus();
  await press('ArrowLeft');
  await until(() => open('pocket.plan').length === 3, 'the step is planned');
  await press('Escape');
  await until(() => open('pocket.plan').length === 4, 'letting go plans the step for the row');
  const second = last('cmd', 'pocket.plan');
  assert(first.id !== second.id && dist(first.args.point, second.args.point) > 1, 'two moves: ' + first.args.point + ' / ' + second.args.point);
  answered.add(first.id);
  await reply(first, planAt(first.args, {pause_z: 12.4}));
  answered.add(second.id);
  await reply(second, planAt(second.args, {pause_z: 7.2}));
  await answerPlans(planAt);
  eq(rows('staged')[0][1], 'Cube · top · embedded · pause at Z 7.20 mm', 'the newest move stands');
`, { gl: true });

test('a move planned for its row after letting go says nothing when it fails after the project was loaded again', `
  await loaded3d();
  await place3d(TOP_A);
  await click(byTest('add'));
  await click(q('.oui-listrow-pick'));
  stage().focus();
  await press('ArrowLeft');
  await until(() => open('pocket.plan').length === 1, 'the step is planned');
  await press('Escape');
  await until(() => open('pocket.plan').length === 2, 'letting go plans the step for the row');
  const kept = last('cmd', 'pocket.plan');
  await click(byTest('reload'));
  await confirmReload();   // pockets are staged: the bar asks first (EMB-012)
  await until(() => cmds('project.load').length === 2, 'loaded again');
  await reply(last('cmd', 'project.load'), PROJECT);
  answered.add(kept.id);
  await fail(kept, {code: 'stale_job', detail: 'the project was loaded again; load it once more'});
  assert(!text(document.body).includes('Placing the pocket failed'), 'no error for a project that is gone: ' + alerts());
`, { gl: true });

test('the 3D view says how to move a pocket in Portuguese too, and the hint stays inside a narrow view', `
  await loaded3d();
  eq(stage().getAttribute('aria-label'), 'Visualização 3D', 'the widget is named');
  assert(text(q('#em-view-keys')).includes('as setas o movem 0,5 mm'), 'keys: ' + text(q('#em-view-keys')));
  const hint = q('.em-hint'), box = q('.em-stage').getBoundingClientRect(), r = hint.getBoundingClientRect();
  assert(text(hint).includes('arraste um bolso para movê-lo'), 'hint: ' + text(hint));
  assert(r.left >= box.left && r.right <= box.right && r.bottom <= box.bottom && r.top > box.top + box.height / 2, 'the hint sits at the foot of the view');
  const inset = (() => { const p = document.createElement('i'); p.style.background = 'var(--oui-inset)'; document.body.append(p); const c = getComputedStyle(p).backgroundColor; p.remove(); return c; })();
  eq(getComputedStyle(q('.em-stage')).backgroundColor, inset, 'the stage behind the 3D view is the neutral inset grey, not a tint');
  await place3d([0, 0]);
  await click(byTest('add'));
  eq(text(byTest('staged-help')), 'Selecione um bolso para alterá-lo. Arraste-o na visualização 3D para movê-lo.', 'the list says how');
  for (const b of qa('button').filter(b => b.getClientRects().length && text(b))) assert(b.scrollWidth <= b.clientWidth + 1, 'label fits its button: ' + text(b));
  eq(document.documentElement.scrollWidth, document.documentElement.clientWidth, 'nothing wider than the window');
`, { gl: true, width: 480, lang: 'pt_BR' });

test('in one column the view stays put under the pointer while the plan above it grows and shrinks', `
  await loaded3d();
  const top = () => Math.round(canvas().getBoundingClientRect().top);
  const plan = () => Math.round(byTest('plan').getBoundingClientRect().height);
  // The messages of the plan animate their height, and the view is put back each time a frame is drawn. A layout forced
  // between two frames sees more of the animation than was drawn, so measure once nothing moves. Scrolling snaps to
  // whole pixels, hence the 2 px.
  const still = async (was, what) => {
    await until(() => !document.getAnimations().some(a => a.playState === 'running'), 'animations over');
    await frame(); await frame();
    assert(Math.abs(top() - was) <= 2, what + ': ' + was + ' to ' + top());
  };
  assert(q('.em-form').getBoundingClientRect().bottom <= q('.em-stage-panel').getBoundingClientRect().top, 'the form is above the view');
  const at = top(), empty = plan();
  await place3d(FRONT);
  assert(plan() > empty + 50, 'the plan above the view grew: ' + empty + ' to ' + plan());
  await still(at, 'and the view did not move under the pointer');
  await click(byTest('add'));
  canvas().scrollIntoView({ block: 'center' });
  await settle();
  const held = top(), short = plan();
  await dragTo(FRONT, [0.05, 0.02]);
  assert(q('.oui-listrow-pick').getAttribute('aria-pressed') === 'true' && plan() > short + 50, 'the drag took the pocket in hand, and its plan is shown above');
  await still(held, 'the view stays where the drag began');
  await answerPlans(() => TILTED);
  assert(byTest('plan-blocked') && plan() < short + 50, 'a blocked spot makes the plan short again');
  await still(held, 'and the pocket does not slip from under the pointer');
  // Every frame as it is drawn: an observer made after the page's own runs after it, once the view was put back.
  const drawn = [];
  const frames = new ResizeObserver(() => drawn.push(top()));
  frames.observe(document.body);
  await drop([0.05, 0.02]);
  await answerPlans(() => TILTED);
  assert(notes().includes('The pocket stays as it was'), 'dropped there, the pocket goes back and the plan says so: ' + notes());
  await still(held, 'and the view is still in its place');
  frames.disconnect();
  assert(drawn.length > 1 && drawn.every(t => Math.abs(t - held) <= 2), 'in every frame drawn while the note unfolded: ' + drawn);
`, { gl: true, width: 480 });

// ------------------------------------------------------------------ runner
// The 3D scenarios render with software WebGL, which takes a whole core per page: run side by side they slow each
// other's frames past the page's own timings (a drag holds its next plan back for PLAN_WAIT_MS), so they get one
// lane of their own, next to the WORKERS lanes of the rest.
const workers = workerCount();   // WORKERS, default 2, at most 4: pages of the one browser
const glWorkers = Number(process.env.GL_WORKERS ?? 1);
if (!Number.isSafeInteger(glWorkers) || glWorkers < 1) throw new Error('GL_WORKERS must be a positive integer');
const filter = process.argv[2];
const chosen = scenarios.filter(s => !filter || s.name.includes(filter));
const page = await builtPage();
const dir = await mkdtemp(join(tmpdir(), 'embedder-page-'));
// One browser for every lane; with software WebGL when a 3D scenario runs (the others get NO_WEBGL).
const browser = await launch({ gpu: chosen.some(s => s.gl) });
let failed = 0;
const results = [];
try {
  const lanes = (list, n) => Array.from({ length: Math.min(n, list.length) }, (_, w) => list.filter((_, i) => i % n === w));
  const indexed = chosen.map((sc, k) => ({ sc, k }));
  await Promise.all([...lanes(indexed.filter(x => !x.sc.gl), workers), ...lanes(indexed.filter(x => x.sc.gl), glWorkers)].map(async lane => {
    for (const { sc, k } of lane) {
      const boot = { version: 'test', lang: sc.lang ?? 'en', pref: sc.pref ?? 'auto' };
      const file = join(dir, `p${k}.html`);
      await writeFile(file, preparePage(page, boot));
      const p = await browser.newPage();
      const started = Date.now();
      try {
        await p.size(sc.width ?? 1280, sc.height ?? 900);
        await p.init(MOCK_HOST + (sc.gl ? '' : NO_WEBGL) + 'try { localStorage.clear(); } catch {}');
        if (sc.intl) await p.call('Emulation.setLocaleOverride', { locale: sc.intl });   // the system's own language
        await p.goto(pathToFileURL(file).href);
        const body = `(async () => { ${HELPERS} ${PRELUDE}
          await until(() => document.querySelector('#app > *'), 'app mounted');
          ${sc.body}
          await settle();
          return { violations: __t.violations, rejections: __t.rejections, errors: __t.errors };
        })()`;
        const probe = await p.evaluate(body);
        if (probe.violations.length || probe.rejections.length || probe.errors.length) throw new Error('page problems: ' + JSON.stringify(probe));
        // SHOTS=<dir>: a screenshot of each scenario's end, to look at (the scroll-owner views at each size).
        if (process.env.SHOTS) await writeFile(join(process.env.SHOTS, sc.name.replace(/[^\w.-]+/g, '_') + '.png'), await p.screenshot());
        results.push({ name: sc.name, ok: true, ms: Date.now() - started });
        console.log(`ok   ${sc.name}`);
      } catch (e) {
        failed++;
        results.push({ name: sc.name, ok: false, error: String(e.message || e) });
        console.log(`FAIL ${sc.name}\n     ${String(e.message || e).split('\n')[0]}`);
      } finally {
        await p.close();
      }
    }
  }));
} finally {
  await browser.close();
  await rm(dir, { recursive: true, force: true, maxRetries: 10, retryDelay: 100 });
}
if (process.env.RESULTS) await writeFile(process.env.RESULTS, JSON.stringify(results, null, 2));
console.log(`${chosen.length - failed}/${chosen.length} page scenarios passed`);
if (failed || !chosen.length) process.exit(1);
console.log('PASS');
