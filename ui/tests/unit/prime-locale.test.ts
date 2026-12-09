// PrimeVue's own labels: every language the foundation has no table for gets every label, with whole week and year lists.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { primeLabels } from '../../src/core/prime-locale.ts';

const shape = (o: Record<string, unknown>): string[] =>
  Object.entries(o).flatMap(([k, v]) => (v && typeof v === 'object' && !Array.isArray(v) ? shape(v as Record<string, unknown>).map(s => `${k}.${s}`) : [k])).sort();

test('every language has the same labels, none empty, with 7 days and 12 months', () => {
  const tables = Object.entries(primeLabels);
  assert.deepEqual(tables.map(([l]) => l).sort(), ['de', 'es', 'pl', 'ru', 'zh-CN']);
  const keys = shape(tables[0][1] as Record<string, unknown>);
  for (const [lang, table] of tables) {
    const t = table as Record<string, unknown>;
    assert.deepEqual(shape(t), keys, lang);
    for (const k of ['dayNames', 'dayNamesShort', 'dayNamesMin']) assert.equal((t[k] as string[]).length, 7, `${lang} ${k}`);
    for (const k of ['monthNames', 'monthNamesShort']) assert.equal((t[k] as string[]).length, 12, `${lang} ${k}`);
    for (const k of ['searchMessage', 'selectionMessage']) assert.match(t[k] as string, /\{0\}/, `${lang} ${k}`);
    assert.ok(Object.values(t).every(v => v !== ''), `${lang}: no empty label`);
  }
});
