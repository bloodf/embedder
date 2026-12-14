import { computed, ref } from 'vue';
import { en, ptBR, type MessageKey } from './messages';
import { es } from './messages-es';
import { de } from './messages-de';
import { zhCN } from './messages-zh';
import { pl } from './messages-pl';
import { ru } from './messages-ru';
import { interpolate, isLocale, parseInsertLabel, pluralKey, resolveLocale, type LangPref, type Locale } from './i18n-core';
import { boot } from './boot';
import type { Placement, Preset, StoredInsert } from '../app/types';

const PREF_KEY = 'embedder.lang';
const dicts: Record<Locale, Record<MessageKey, string>> = { en, 'pt-BR': ptBR, es, de, 'zh-CN': zhCN, pl, ru };

// The explicit choice lives in the plugin's settings (boot "pref"); localStorage is only a fallback cache.
let persist: (value: LangPref) => void = () => {};
export function onLangPref(fn: (value: LangPref) => void): void { persist = fn; }
function readPref(): LangPref {
  const fromHost = (boot as { pref?: unknown }).pref;
  if (isLocale(fromHost) || fromHost === 'auto') return fromHost;
  try {
    const v = localStorage.getItem(PREF_KEY);
    return isLocale(v) ? v : 'auto';
  } catch { return 'auto'; }
}

export const langPref = ref<LangPref>(readPref());
const hostLang = ref<unknown>(null);
export const locale = computed<Locale>(() => resolveLocale(langPref.value, hostLang.value, navigator.languages ?? [navigator.language]));
export const autoLocale = computed<Locale>(() => resolveLocale('auto', hostLang.value, navigator.languages ?? [navigator.language]));

export function setHostLanguage(value: unknown): void { hostLang.value = value; }
export function setLangPref(value: LangPref): void {
  langPref.value = value;
  persist(value);
  try { if (value === 'auto') localStorage.removeItem(PREF_KEY); else localStorage.setItem(PREF_KEY, value); } catch { /* per-viewer only */ }
}

export function t(key: MessageKey, params?: Record<string, unknown>): string {
  return interpolate(dicts[locale.value][key] ?? en[key] ?? key, params);
}
/** Plural keys come as "<base>_one" / "<base>_other", plus "<base>_few" in Polish and Russian (pluralKey). */
export function tn(base: string, n: number, params?: Record<string, unknown>): string {
  const table = dicts[locale.value] as Record<string, string>;
  const key = pluralKey(locale.value, base, n, k => k in table) as MessageKey;
  return interpolate(table[key] ?? en[key] ?? key, { n, ...params });
}
/** A message key when it exists (state names, codes from Python); otherwise the raw value. */
export function tMaybe(key: string, fallback: string, params?: Record<string, unknown>): string {
  return key in en ? t(key as MessageKey, params) : fallback;
}

export const fmt = {
  number: (v: number, digits = 0) => new Intl.NumberFormat(locale.value, { maximumFractionDigits: digits, minimumFractionDigits: digits }).format(v),
  time: (unix: number) => new Intl.DateTimeFormat(locale.value, { timeStyle: 'short' }).format(new Date(unix * 1000)),
};

/** "6x3 magnet" as the page language writes it ("Ø6 × 3 mm disc"); the user's own preset names stay as typed. */
export function insertLabel(label: string | undefined, insert?: StoredInsert): string {
  if (insert) {
    if (insert.kind === 'unknown') return insert.name;
    if (insert.builtin) return presetLabel(insert);
    const size = sizeLabel(insert);
    return insert.id === 'custom' ? size : [insert.name, t(`kind.${insert.kind}`), size].join(' · ');
  }
  if (label == null) return '?';
  const parsed = parseInsertLabel(label);
  if (!parsed) return label;
  const nf = new Intl.NumberFormat(locale.value, { maximumFractionDigits: 2 });
  const dims = Object.fromEntries(Object.entries(parsed.dims).map(([k, v]) => [k, nf.format(v)]));
  return t(parsed.key, dims);
}

// Up to two decimals, as a size of one's own is typed (6.35 × 1.59 mm) and insertLabel writes it.
const dim = (v: number | undefined) => new Intl.NumberFormat(locale.value, { maximumFractionDigits: 2 }).format(v ?? 0);
/** A preset's size in words, whatever it is called: "Ø6 × 3 mm disc", "20 × 10 × 3 mm block". */
export function sizeLabel(p: Preset): string {
  if (p.kind === 'nut' && p.shape === 'disc') return t('preset.nut', { d: dim(p.d), t: dim(p.t) });
  if (p.kind === 'nfc' && p.shape === 'disc') return t('preset.coin', { d: dim(p.d), t: dim(p.t) });
  return p.shape === 'disc' ? t('preset.disc', { d: dim(p.d), t: dim(p.t) }) : t('preset.block', { l: dim(p.l), w: dim(p.w), t: dim(p.t) });
}

/** One part can cut several instances. Keep the actual component, copy and plate coordinates together. */
export function placementText(x: Placement): string {
  const name = x.instance ? t('obj.instance', { name: x.object_name, n: x.instance + 1 }) : x.object_name;
  const [a, b, c] = (x.point ?? []).map(v => fmt.number(v, 1));
  return [x.polarity ? t(`polarity.${x.polarity}`) : '', name, x.point ? t('plan.atValue', { x: a, y: b, z: c }) : '',
    x.object != null ? '#' + x.id : ''].filter(Boolean).join(' · ');
}
/** A preset as the picker, the list and Settings name it: the user's own by its name, a built-in by what it is. */
export function presetLabel(p: Preset): string {
  if (!p.builtin) return p.name;
  if (p.id.startsWith('nfc-sticker')) return t('preset.sticker', { d: dim(p.d) });
  if (p.id.startsWith('nfc-coin')) return t('preset.coin', { d: dim(p.d), t: dim(p.t) });
  if (p.id === 'nfc-card') return t('preset.card', { l: dim(p.l), w: dim(p.w), t: dim(p.t) });
  if (p.id.startsWith('nut-hex-m')) return t('preset.hexNut', { size: p.id.slice('nut-hex-m'.length).toUpperCase() });
  if (p.id.startsWith('nut-square-m')) return t('preset.squareNut', { size: p.id.slice('nut-square-m'.length).toUpperCase() });
  return sizeLabel(p);
}

/** "A, B and C" as the page language lists things. */
export function listOf(items: string[]): string {
  return new Intl.ListFormat(locale.value, { style: 'long', type: 'conjunction' }).format(items);
}
