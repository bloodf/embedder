// The primitives' own texts (dialog close, empty lists…) come from the foundation: every language of this page has them
// there, so a translated page never shows English, and setOuiLocale (main.ts) switches them.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { fileURLToPath } from 'node:url';
import { runnerImport } from 'vite';
import { LOCALES } from '../../src/core/i18n-core.ts';
import type { UiTexts } from '@orca-plugins/ui-foundation/src/uiLocale.ts';

// The foundation ships TypeScript sources, which node does not load from node_modules: vite loads them.
const load = async <T>(path: string): Promise<T> =>
  (await runnerImport<T>(fileURLToPath(new URL(`../../node_modules/@orca-plugins/ui-foundation/src/${path}`, import.meta.url)))).module;

const shape = (o: object): string[] =>
  Object.entries(o).flatMap(([k, v]) => (v && typeof v === 'object' ? shape(v).map(s => `${k}.${s}`) : [k])).sort();
const values = (o: object): string[] => Object.values(o).flatMap(v => (typeof v === 'object' ? values(v) : [v]));

test('every language of the page has the same primitive texts in the foundation, none empty, none left in English', async () => {
  const { UI_TEXT, uiLocale } = await load<typeof import('@orca-plugins/ui-foundation/src/uiLocale.ts')>('uiLocale.ts');
  const en: UiTexts = UI_TEXT.en;
  for (const lang of LOCALES) {
    const t = uiLocale(lang);
    assert.equal(t, UI_TEXT[lang], lang);
    assert.deepEqual(shape(t), shape(en), lang);
    assert.ok(values(t).every(v => v !== ''), `${lang}: no empty text`);
    for (const k of ['searchMessage', 'selectionMessage'] as const) assert.match(t[k], /\{0\}/, `${lang} ${k}`);
    if (lang !== 'en') {
      assert.notEqual(t.emptyMessage, en.emptyMessage, lang);
      assert.notEqual(t.aria.close, en.aria.close, lang);
    }
  }
});
