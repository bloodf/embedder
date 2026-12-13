// Locale resolution, the seven message tables, Polish and Russian plurals, insert labels and decimal input.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { decimalSign, interpolate, LOCALES, normalizeLocale, parseInsertLabel, pastedDecimal, pluralKey, resolveLocale } from '../../src/core/i18n-core.ts';
import { en, ptBR } from '../../src/core/messages.ts';
import { es } from '../../src/core/messages-es.ts';
import { de } from '../../src/core/messages-de.ts';
import { zhCN } from '../../src/core/messages-zh.ts';
import { pl } from '../../src/core/messages-pl.ts';
import { ru } from '../../src/core/messages-ru.ts';

const TABLES = { 'pt-BR': ptBR, es, de, 'zh-CN': zhCN, pl, ru } as const;

test('locale resolution: explicit choice, host, browser, English', () => {
  assert.equal(normalizeLocale('pt_BR'), 'pt-BR');
  assert.equal(normalizeLocale('en-GB'), 'en');
  assert.equal(normalizeLocale('es'), 'es');
  assert.equal(normalizeLocale('es_MX'), 'es');
  assert.equal(normalizeLocale('de_AT'), 'de');
  assert.equal(normalizeLocale('zh_CN'), 'zh-CN');
  assert.equal(normalizeLocale('zh_TW'), 'zh-CN');
  assert.equal(normalizeLocale('zh-Hans-CN'), 'zh-CN');
  for (const code of ['pl', 'pl_PL', 'pl-PL', 'PL', 'PL_pl']) assert.equal(normalizeLocale(code), 'pl', code);
  assert.equal(resolveLocale('auto', 'pl_PL', ['en']), 'pl');
  for (const code of ['ru', 'ru_RU', 'ru-RU', 'RU', 'ru-UA']) assert.equal(normalizeLocale(code), 'ru', code);
  assert.equal(resolveLocale('auto', 'ru_RU', ['en']), 'ru');
  assert.equal(resolveLocale('auto', null, ['ru-RU', 'en']), 'ru');
  assert.equal(normalizeLocale('fr'), null);
  assert.equal(normalizeLocale(''), null);
  assert.equal(resolveLocale('pt-BR', 'en', ['en']), 'pt-BR');
  assert.equal(resolveLocale('zh-CN', 'de', ['en']), 'zh-CN');
  assert.equal(resolveLocale('auto', 'pt', ['en']), 'pt-BR');
  assert.equal(resolveLocale('auto', 'de', ['en']), 'de');
  assert.equal(resolveLocale('auto', 'ja', ['fr', 'es-ES']), 'es');
  assert.equal(resolveLocale('auto', null, ['fr']), 'en');
  assert.equal(interpolate('{a} and {b}', { a: 1 }), '1 and {b}');
  assert.deepEqual([...LOCALES], ['en', 'pt-BR', 'es', 'de', 'zh-CN', 'pl', 'ru']);
});

test('every language has every key, no empty text and the same placeholders; no sibling-plugin wording', () => {
  const holes = (s: string) => [...s.matchAll(/\{(\w+)\}/g)].map(m => m[1]).sort().join(',');
  for (const [lang, table] of Object.entries(TABLES)) {
    // Polish and Russian add a "_few" form to each plural pair, and nothing else.
    const extra = Object.keys(table).filter(k => !(k in en));
    assert.deepEqual(extra, lang === 'pl' || lang === 'ru' ? Object.keys(en).filter(k => k.endsWith('_other')).map(k => k.replace(/_other$/, '_few')) : [], `extra keys of ${lang}`);
    for (const k of extra) assert.equal(holes((table as Record<string, string>)[k]), holes(en[k.replace(/_few$/, '_other') as keyof typeof en]), `placeholders of ${lang} ${k}`);
    assert.deepEqual(Object.keys(table).filter(k => k in en).sort(), Object.keys(en).sort(), `keys of ${lang}`);
    for (const k of Object.keys(en) as (keyof typeof en)[]) {
      assert.ok(table[k].trim(), `${lang} ${k} is empty`);
      assert.equal(holes(table[k]), holes(en[k]), `placeholders of ${lang} ${k}`);
      assert.doesNotMatch(en[k] + table[k], /Kobra|Anycubic|printer agent|Spoolman/i, `foreign wording in ${lang} ${k}`);
    }
  }
});

test('the translations are translated: no long English sentence is left in another language', () => {
  for (const [lang, table] of Object.entries(TABLES)) {
    const same = (Object.keys(en) as (keyof typeof en)[]).filter(k => !k.startsWith('lang.') && table[k] === en[k] && /\s\w+\s\w+/.test(en[k]));
    assert.deepEqual(same, [], `${lang} still in English`);
  }
});

test('Chinese uses full-width punctuation around its words', () => {
  for (const [k, v] of Object.entries(zhCN)) assert.doesNotMatch(v, /[一-鿿][,;:?!]|[一-鿿]\.(?!\d)/, `half-width punctuation in zh-CN ${k}`);
});

test('the English insert labels the plugin sends become the page messages; own names stay', () => {
  assert.deepEqual(parseInsertLabel('6x3 magnet'), { key: 'preset.disc', dims: { d: 6, t: 3 } });
  assert.deepEqual(parseInsertLabel('10x5x2 magnet'), { key: 'preset.block', dims: { l: 10, w: 5, t: 2 } });
  assert.deepEqual(parseInsertLabel('25 mm NFC sticker'), { key: 'preset.sticker', dims: { d: 25 } });
  assert.deepEqual(parseInsertLabel('30x2 NFC coin'), { key: 'preset.coin', dims: { d: 30, t: 2 } });
  assert.deepEqual(parseInsertLabel('NFC card'), { key: 'preset.card', dims: { l: 85.6, w: 54, t: 0.9 } });
  assert.deepEqual(parseInsertLabel('12.5x4 magnet'), { key: 'preset.disc', dims: { d: 12.5, t: 4 } });   // a custom size
  assert.deepEqual(parseInsertLabel('20x10x1.5 NFC'), { key: 'preset.block', dims: { l: 20, w: 10, t: 1.5 } });
  assert.deepEqual(parseInsertLabel('22x0.6 NFC'), { key: 'preset.coin', dims: { d: 22, t: 0.6 } });
  assert.equal(parseInsertLabel('Fridge magnets'), null);
  assert.equal(parseInsertLabel('6x3 magnet extra'), null);
});

test('decimal input: the locale sign, and "2.5" pasted means two and a half in every language', () => {
  assert.deepEqual(LOCALES.map(decimalSign), ['.', ',', ',', ',', '.', ',', ',']);
  assert.equal(pastedDecimal('2.5', ','), '2,5');
  assert.equal(pastedDecimal('2,5', '.'), '2.5');
  assert.equal(pastedDecimal(' 2.5 mm ', ','), '2,5');
  assert.equal(pastedDecimal('12', ','), '12');
  assert.equal(pastedDecimal('-1.25', ','), '-1,25');
  assert.equal(pastedDecimal('abc', ','), null);
  assert.equal(pastedDecimal('1.2.3', ','), null);
  assert.equal(pastedDecimal('2．5', '.'), '2.5');
  assert.equal(pastedDecimal('2，5', ','), '2,5');
});

test('Polish plurals: one, few and many (1, 2, 5, 12, 22); other languages keep one and other', () => {
  const say = (lang: string, table: Record<string, string>, base: string, n: number) =>
    interpolate(table[pluralKey(lang, base, n, k => k in table)], { n, removed: 0, size: '1 MB' });
  const ns = [1, 2, 5, 12, 22];
  assert.deepEqual(ns.map(n => say('pl', pl, 'load.objects', n)), ['1 obiekt', '2 obiekty', '5 obiektów', '12 obiektów', '22 obiekty']);
  assert.deepEqual(ns.map(n => say('pl', pl, 'copies.status', n)), [
    '1 starą kopię można usunąć (1 MB).', '2 stare kopie można usunąć (1 MB).', '5 starych kopii można usunąć (1 MB).',
    '12 starych kopii można usunąć (1 MB).', '22 stare kopie można usunąć (1 MB).']);
  assert.deepEqual(ns.map(n => say('pl', pl, 'list.toAdd', n)), ['1 kieszeń do dodania', '2 kieszenie do dodania', '5 kieszeni do dodania', '12 kieszeni do dodania', '22 kieszenie do dodania']);
  assert.equal(interpolate(pl['list.summary'], { what: say('pl', pl, 'list.toRemove', 2) }), '2 kieszenie do usunięcia. Zastosuj zapisuje nową kopię.');
  assert.equal(say('pl', pl, 'result.pruned', 104), '104 starsze kopie zostały usunięte z folderu wtyczki.');
  assert.deepEqual(ns.map(n => say('en', en, 'load.objects', n)), ['1 object', '2 objects', '5 objects', '12 objects', '22 objects']);
});

test('Russian plurals: one, few and many (1, 2, 5, 11, 12, 21, 22, 25, 111), never "1 карманов"', () => {
  const say = (base: string, n: number) => interpolate(ru[pluralKey('ru', base, n, k => k in ru) as keyof typeof ru], { n, size: '1 МБ', name: 'Tile' });
  const ns = [1, 2, 5, 11, 12, 21, 22, 25, 111];
  assert.deepEqual(ns.map(n => say('load.objects', n)), ['1 объект', '2 объекта', '5 объектов', '11 объектов', '12 объектов', '21 объект', '22 объекта', '25 объектов', '111 объектов']);
  assert.deepEqual(ns.map(n => say('form.autoFridgeN', n)), ['1 магнит', '2 магнита', '5 магнитов', '11 магнитов', '12 магнитов', '21 магнит', '22 магнита', '25 магнитов', '111 магнитов']);
  assert.deepEqual([1, 3, 5].map(n => say('copies.cleared', n)), [
    'Удалена 1 старая копия, освобождено 1 МБ.', 'Удалены 3 старые копии, освобождено 1 МБ.', 'Удалено 5 старых копий, освобождено 1 МБ.']);
  assert.equal(interpolate(ru['list.summary'], { what: say('list.toAdd', 24) }), '24 кармана будут добавлены. «Применить» сохраняет новую копию.');
  assert.equal(say('list.toRemove', 25), '25 карманов будет удалено');
  assert.equal(say('result.added', 0), '0 карманов добавлено в новую копию проекта Tile.');
  assert.equal(decimalSign('ru'), ',');
});

test('the Apply result and the copy counts agree with their number in every language', () => {
  const say = (lang: string, table: Record<string, string>, base: string, n: number) =>
    interpolate(table[pluralKey(lang, base, n, k => k in table)], { n, size: '1 MB' });
  const named = (lang: string, table: Record<string, string>, base: string, n: number) =>
    interpolate(table[pluralKey(lang, base, n, k => k in table)], { n, name: 'Tile' });
  const all = { en, ...TABLES } as Record<string, Record<string, string>>;
  // The result is said in whole sentences: what was added to the copy of the project, then (only when there is any)
  // what was removed. No file name, and never "0 removed".
  assert.deepEqual(Object.entries(all).map(([lang, table]) => named(lang, table, 'result.added', 1)), [
    '1 pocket added to a new copy of Tile.', '1 bolso adicionado a uma nova cópia de Tile.', '1 alojamiento añadido a una nueva copia de Tile.',
    '1 Tasche zu einer neuen Kopie von Tile hinzugefügt.', '已在 Tile 的新副本中添加 1 个凹槽。', 'Dodano 1 kieszeń do nowej kopii projektu Tile.',
    '1 карман добавлен в новую копию проекта Tile.']);
  assert.deepEqual(Object.entries(all).map(([lang, table]) => named(lang, table, 'result.alsoRemoved', 2)), [
    '2 pockets removed.', '2 bolsos removidos.', '2 alojamientos quitados.', '2 Taschen entfernt.', '已移除 2 个凹槽。', 'Usunięto 2 kieszenie.', '2 кармана удалены.']);
  assert.equal(named('pl', pl, 'result.added', 5), 'Dodano 5 kieszeni do nowej kopii projektu Tile.');
  assert.equal(named('en', en, 'result.removedOnly', 1), '1 pocket removed in a new copy of Tile.');
  // What goes in at a pause: a count and the insert, never "2 × Ø6 × 3 mm" with the same sign twice.
  assert.deepEqual([1, 2].map(n => interpolate(en[n === 1 ? 'pause.item_one' : 'pause.item_other'], { n, label: 'Ø6 × 3 mm disc' })), ['1 pc Ø6 × 3 mm disc', '2 pcs Ø6 × 3 mm disc']);
  assert.deepEqual(['copies.cleared', 'copies.failed', 'copies.clearText'].map(k => say('en', en, k, 1)), [
    'Deleted 1 old copy, 1 MB freed.', '1 copy could not be deleted; it may be open in another program.',
    '1 old project copy (1 MB) will be deleted from the plugin folder. Copies OrcaSlicer may have open are kept. Copies you saved over with Save are kept.']);
  assert.equal(say('pt-BR', ptBR, 'copies.cleared', 1), '1 cópia antiga apagada, 1 MB liberados.');
  // A count goes through a plural message, never straight into one fixed sentence.
  for (const k of Object.keys(en)) if (/\{(n|pockets)\}/.test(en[k as keyof typeof en]) && !/_(one|other)$/.test(k))
    assert.ok(['obj.instance', 'err.pocketN'].includes(k), `${k} takes a count without a plural form`);
});
