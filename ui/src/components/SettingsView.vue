<script setup lang="ts">
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue';
import Button from '@orca-plugins/ui-foundation/src/ui/Button.vue';
import Select from '@orca-plugins/ui-foundation/src/ui/Select.vue';
import InputNumber from '@orca-plugins/ui-foundation/src/ui/InputNumber.vue';
import { OuiEmpty, OuiFormRow, OuiFormSection, OuiIcon, OuiListRow, OuiSettings, OuiStatus } from '@orca-plugins/ui-foundation/src/components';
import { files, insert, refresh, rfid, ruler, settings as cog, tag, trash } from '@orca-plugins/ui-foundation/src/icons';
import { s, saveSettings, deletePreset, leavePreset, tracker } from '../app/store';
import { splitLead } from '../app/logic';
import { applying, replanStaged } from '../app/project';
import { ask } from '../core/dialog';
import { t, tn, langPref, setLangPref, autoLocale, fmt, locale, sizeLabel } from '../core/i18n';
import { vDecimal } from '../core/decimal';
import { LOCALES, type LangPref } from '../core/i18n-core';
import type { CopiesCleared, CopiesStatus, FridgeSurface, MagnetGrade, Preset } from '../app/types';

// Ten controls, one page (OuiSettings' stack layout): no list of sections to pick from. Nothing here has a Save
// button: a change is saved as it is made (a moment after the last one), and the line along the bottom says so, or
// that saving failed, with Retry.
const sections = computed(() => [
  { id: 'set-pockets', label: t('settings.pockets'), icon: ruler }, { id: 'set-presets', label: t('settings.presets'), icon: tag },
  { id: 'set-copies', label: t('copies.title'), icon: files }, { id: 'set-general', label: t('settings.general'), icon: cog }]);
type Knob = 'xy_clearance' | 'z_clearance' | 'cover_magnet' | 'cover_nfc';
const knobs: { key: Knob; max: number }[] = [
  { key: 'xy_clearance', max: 1 }, { key: 'z_clearance', max: 1 }, { key: 'cover_magnet', max: 10 }, { key: 'cover_nfc', max: 10 }];
const form = reactive<{ xy_clearance: number | null; z_clearance: number | null; cover_magnet: number | null; cover_nfc: number | null; magnet_grade: MagnetGrade; fridge_surface: FridgeSurface }>({
  xy_clearance: null, z_clearance: null, cover_magnet: null, cover_nfc: null, magnet_grade: 'N35', fridge_surface: 'steel' });
const gradeOptions = computed(() => (['N35', 'N42', 'N52', 'ferrite'] as MagnetGrade[]).map(value => ({ value, label: t(`grade.${value}`) })));
const presetsEmpty = computed(() => splitLead(t('settings.presetsEmpty')));
const surfaceOptions = computed(() => (['steel', 'stainless', 'board'] as FridgeSurface[]).map(value => ({ value, label: t(`surface.${value}`) })));
function reset() {
  const v = s.settings;
  if (!v) return;
  knobs.forEach(k => { form[k.key] = v[k.key]; });
  form.magnet_grade = v.magnet_grade ?? 'N35';
  form.fridge_surface = v.fridge_surface ?? 'steel';
}
const all = (v: typeof form) => ({ ...Object.fromEntries(knobs.map(k => [k.key, v[k.key]])), magnet_grade: v.magnet_grade, fridge_surface: v.fridge_surface });
const kept = (v = s.settings): Record<string, unknown> =>
  v ? all({ ...v, magnet_grade: v.magnet_grade ?? 'N35', fridge_surface: v.fridge_surface ?? 'steel' }) : {};
// Only what changed here goes out: a value another window saved meanwhile is never written back over.
const values = () => {
  const saved = kept();
  return Object.fromEntries(Object.entries(all(form)).filter(([k, v]) => v !== saved[k]));
};
const dirty = computed(() => !!s.settings && Object.keys(values()).length > 0);
const valid = computed(() => knobs.every(k => form[k.key] != null));

const SAVE_AFTER_MS = 400;
const status = ref<'' | 'saving' | 'saved' | 'error'>('');
let timer: ReturnType<typeof setTimeout> | undefined;
let saving = false;
// From the first change until it is saved and the staged pockets are planned with it, Apply waits (s.replans):
// otherwise it could write the rows with the settings of before, or race the save on the plugin's side.
let held = false;
function hold(on: boolean) {
  if (on === held) return;
  held = on;
  s.replans += on ? 1 : -1;
}
/** Save what the form holds now. A change made while a save is out is saved after it, so the last one always lands. */
async function flush() {
  clearTimeout(timer);
  timer = undefined;
  if (saving) return;
  if (applying()) {   // never saved under an Apply that is reading the settings: after its answer
    timer = setTimeout(flush, SAVE_AFTER_MS);
    return;
  }
  saving = true;
  let sent = false;
  try {
    while (dirty.value && valid.value) {
      hold(true);   // a retry (Try again, Enter) after a failed save waits Apply out as the first try did
      status.value = 'saving';
      const was: Record<string, unknown> = all(form);
      if (!(await saveSettings(values()))) { status.value = 'error'; break; }   // what saved before still plans below
      status.value = 'saved';
      sent = true;
      // A field not changed while the save was out shows the value as the plugin keeps it (another window's change
      // included), so it is not taken for an edit of this window's; one changed meanwhile goes out next.
      const now = kept();
      const mine: Record<string, unknown> = all(form);
      for (const k of Object.keys(was)) if (mine[k] === was[k]) Object.assign(form, { [k]: now[k] });
    }
  } finally {
    saving = false;
    if (!sent && !timer) hold(false);
  }
  if (!sent) return;
  try {
    await replanStaged();   // the pockets on the list are planned with the new clearances
  } finally {
    if (!saving && !timer) hold(false);   // a change made meanwhile keeps Apply waiting for its own round
  }
}
watch(form, () => {
  if (!dirty.value) {
    if (status.value === 'error') status.value = '';   // back to what is saved: no failure left with nothing to retry
    return;
  }
  if (!valid.value) status.value = '';   // not "Saved" beside a value that is missing
  hold(true);
  clearTimeout(timer);
  timer = setTimeout(flush, SAVE_AFTER_MS);
});
// Settings that come from the plugin (the first answer, a pocket shape kept, a preset deleted) fill the form, unless a
// change of the user's is still on its way out. A field the user changed (a save that failed included) keeps the edit.
watch(() => s.settings, (_, prev) => {
  if (saving || timer) return;
  if (!prev) { reset(); return; }
  const was = kept(prev), now = kept(), mine: Record<string, unknown> = all(form);
  for (const k of Object.keys(was)) if (mine[k] === was[k]) Object.assign(form, { [k]: now[k] });
  if (!dirty.value && status.value === 'error') status.value = '';   // the edit is what is kept now: nothing to retry
}, { immediate: true });
onBeforeUnmount(() => { clearTimeout(timer); timer = undefined; hold(false); });

const langOptions = computed(() => [
  { value: 'auto', label: t('lang.auto', { current: t(`lang.${autoLocale.value}`) }) },
  ...LOCALES.map(value => ({ value, label: t(`lang.${value}`) }))]);

// Old applied copies in the plugin folder: asked each time the tab opens, since an Apply may have pruned some.
const copies = ref<CopiesStatus | null>(null);
const size = (b: number) => (b < 1024 * 1024 ? `${fmt.number(b / 1024, 0)} ${t('unit.kb')}` : `${fmt.number(b / (1024 * 1024), 1)} ${t('unit.mb')}`);
async function loadCopies() {
  const r = await tracker.run<CopiesStatus>({ key: 'copies', label: t('act.copies'), cmd: 'copies.status', background: true });
  if (r.ok) copies.value = r.result;
}
async function clearCopies() {
  const c = copies.value;
  if (!c?.count || !c.confirmation) return;
  if (!(await ask({ title: t('copies.clearTitle'), text: tn('copies.clearText', c.count, { size: size(c.bytes) }), yes: t('copies.clear'), danger: true }))) return;
  const r = await tracker.run<CopiesCleared>({ key: 'copies-clear', label: t('act.copiesClear'), cmd: 'copies.clear', args: { confirmation: c.confirmation } });
  if (!r.ok) { void loadCopies(); return; }
  copies.value = r.result;
  if (r.result.removed) tracker.notify('success', tn('copies.cleared', r.result.removed, { size: size(r.result.freed) }));
  if (r.result.failed) tracker.notify('error', tn('copies.failed', r.result.failed));
}
watch(() => s.tab, tab => { if (tab === 'settings') void loadCopies(); }, { immediate: true });

async function remove(p: Preset) {
  if (await ask({ title: t('preset.deleteTitle'), text: t('preset.deleteText', { name: p.name }), yes: t('preset.delete'), danger: true })) {
    if (applying()) return;   // Apply may still read it: wait for its answer
    s.replans++;   // Apply waits until the pockets made with it are dropped
    try {
      if (!(await deletePreset(p.id))) return;
      await replanStaged();   // drops the pockets made with it, the one in hand too
    } finally { s.replans--; }
    leavePreset();   // replanStaged() also does, but not when it returned early (a newer round, Apply)
  }
}
</script>

<template>
  <OuiSettings class="em-settings" layout="stack" :sections="sections" :nav-label="t('nav.settings')">
    <div class="oui-stack">
      <OuiFormSection id="set-pockets" :icon="ruler" :title="t('settings.pockets')" :description="t('settings.help')">
        <form class="em-setform" data-test="settings-form" @submit.prevent="flush">
          <OuiFormRow v-for="k in knobs" :key="k.key" :label="t(`settings.${k.key}`)" :for="'set-' + k.key" :error="form[k.key] == null && s.settings ? t('settings.required') : undefined">
            <InputNumber v-decimal :locale="locale" v-model="form[k.key]" :input-id="'set-' + k.key" :min="0" :max="k.max" :min-fraction-digits="1" :max-fraction-digits="2" :step="0.1" :suffix="' ' + t('unit.mm')"
                         :invalid="form[k.key] == null && !!s.settings" />
          </OuiFormRow>
          <OuiFormRow :label="t('settings.magnet_grade')" for="set-magnet_grade" :hint="t('settings.fridgeHelp')">
            <Select v-model="form.magnet_grade" input-id="set-magnet_grade" :options="gradeOptions" option-label="label" option-value="value" data-test="magnet-grade" />
          </OuiFormRow>
          <OuiFormRow :label="t('settings.fridge_surface')" for="set-fridge_surface">
            <Select v-model="form.fridge_surface" input-id="set-fridge_surface" :options="surfaceOptions" option-label="label" option-value="value" data-test="fridge-surface" />
          </OuiFormRow>
        </form>
      </OuiFormSection>

      <OuiFormSection id="set-presets" :icon="tag" :title="t('settings.presets')">
        <template v-if="s.user.length" #status><span class="oui-chip oui-num">{{ s.user.length }}</span></template>
        <OuiEmpty v-if="!s.user.length" compact :icon="tag" :title="presetsEmpty[0]" :text="presetsEmpty[1]" data-test="presets-empty" />
        <ul v-else class="oui-list" data-test="user-presets">
          <OuiListRow v-for="p in s.user" :key="p.id">
            <span class="em-kind em-kind-lg" :data-kind="p.kind"><OuiIcon :icon="p.kind === 'nfc' ? rfid : insert" :size="16" /></span>
            <div class="em-row-id"><p class="oui-strong">{{ p.name }}</p><p class="oui-meta oui-num">{{ t(`kind.${p.kind}`) }} · {{ sizeLabel(p) }}</p></div>
            <template #actions>
              <Button outlined severity="danger" size="small" :aria-label="t('preset.deleteNamed', { name: p.name })" :disabled="applying()" @click="remove(p)"><template #icon><OuiIcon :icon="trash" :size="14" /></template></Button>
            </template>
          </OuiListRow>
        </ul>
      </OuiFormSection>
    </div>

    <div class="oui-stack">
      <OuiFormSection id="set-copies" :icon="files" tone="neutral" :title="t('copies.title')" :description="t('copies.help')" data-test="copies">
        <div class="em-copies">
          <span role="status" data-test="copies-status">{{ copies?.count ? tn('copies.status', copies.count, { size: size(copies.bytes) }) : copies ? t('copies.none') : '' }}</span>
          <Button :label="t('copies.clear')" severity="danger" outlined :disabled="!copies?.confirmation" :loading="tracker.isBusy('copies-clear')" data-test="copies-clear" @click="clearCopies">
            <template #icon><OuiIcon :icon="trash" :size="14" /></template></Button>
        </div>
        <details v-if="copies?.review?.length" class="em-review" data-test="copies-review">
          <summary>{{ t('copies.review') }}</summary>
          <ul><li v-for="name in copies.review" :key="name">{{ name }}</li></ul>
        </details>
      </OuiFormSection>

      <OuiFormSection id="set-general" :icon="cog" tone="neutral" :title="t('settings.general')" data-test="general">
        <OuiFormRow :label="t('lang.label')">
          <Select :model-value="langPref" :options="langOptions" option-label="label" option-value="value" :aria-label="t('lang.label')" data-test="lang"
                  @update:model-value="setLangPref($event as LangPref)" />
        </OuiFormRow>
        <p class="oui-meta oui-num em-version" data-test="about">{{ t('about.version') }} <span data-test="version">{{ s.version || '—' }}</span></p>
      </OuiFormSection>
    </div>

    <template #footer>
      <span role="status" class="em-saved" data-test="settings-status">
        <OuiStatus v-if="status === 'saved'" state="ok" variant="plain" data-test="settings-saved">{{ t('settings.saved') }}</OuiStatus>
        <OuiStatus v-else-if="status === 'error'" state="error" variant="plain" data-test="settings-failed">{{ t('settings.saveFailed') }}</OuiStatus>
      </span>
      <Button v-if="status === 'error'" :label="t('common.retry')" severity="secondary" size="small" data-test="settings-retry" @click="flush"><template #icon><OuiIcon :icon="refresh" :size="14" /></template></Button>
      <span class="oui-meta" data-test="settings-autosave">{{ t('settings.autosave') }}</span>
    </template>
  </OuiSettings>
</template>

<style>
/* The settings page brings its own padding; it sits edge to edge in the page. */
.em-settings { margin: calc(-1 * var(--oui-s3)) calc(-1 * var(--oui-s4)) calc(-1 * var(--oui-s6)); }
/* The live region stays rendered so "Saved" is announced; empty, it takes no room. Not :empty, which Vue's anchor
   comment defeats. */
.em-saved:not(:has(*)) { width: 0; margin-inline-end: calc(-1 * var(--oui-s3)); overflow: hidden; }
.em-setform > * + * { border-top: 1px solid var(--oui-border); }
.em-copies { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: var(--oui-s2) var(--oui-s4); padding: var(--oui-s3) var(--oui-s4); }
.em-review { padding: var(--oui-s3) var(--oui-s4); overflow-wrap: anywhere; }
.em-version { padding: var(--oui-s3) var(--oui-s4); }
</style>
