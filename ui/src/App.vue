<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import Button from '@orca-plugins/ui-foundation/src/ui/Button.vue';
import { OuiAppBar, OuiIcon, OuiStatus, OuiToastHost, type OuiState } from '@orca-plugins/ui-foundation/src/components';
import { magnet, refresh, settings } from '@orca-plugins/ui-foundation/src/icons';
import ConfirmDialog from './components/ConfirmDialog.vue';
import NoticeArea from './components/NoticeArea.vue';
import EmbedView from './components/EmbedView.vue';
import SettingsView from './components/SettingsView.vue';
import { s, start, tracker } from './app/store';
import { reloadProject, targets } from './app/project';
import { t, tn } from './core/i18n';

const stop = start();
onBeforeUnmount(stop);
const tabs = computed(() => [
  { value: 'embed', label: t('nav.embed'), icon: magnet },
  { value: 'settings', label: t('nav.settings'), icon: settings },
]);
// The bar's chip is for what is out of the ordinary: the plugin not answering, a load under way.
// No project, a project loaded or a copy just written has none: the page (or its success banner) already says so.
const state = computed<{ kind: OuiState; label: string } | null>(() =>
  s.error ? { kind: 'error', label: t('state.error') }
  : s.loading ? { kind: 'busy', label: t('state.loading') }
  : null);
</script>

<template>
  <OuiAppBar v-model="s.tab" :name="t('app.brand')" :tabs="tabs" :tabs-label="t('nav.label')">
    <template #mark>
      <!-- The brand kit's micro mark (assets/embedder-micro-24.svg): the bars are white on the teal tile, the insert its ink. -->
      <svg viewBox="0 0 24 24" fill="currentColor"><title>{{ t('about.text', { version: s.version || '—' }) }}</title>
        <rect x="3" y="3" width="18" height="3" rx=".5" /><rect x="3" y="18" width="18" height="3" rx=".5" />
        <rect x="3" y="8" width="4" height="3" rx=".5" /><rect x="17" y="8" width="4" height="3" rx=".5" />
        <rect x="3" y="13" width="4" height="3" rx=".5" /><rect x="17" y="13" width="4" height="3" rx=".5" />
        <circle class="em-mark-insert" cx="12" cy="12" r="3" /></svg>
    </template>
    <template #status>
      <OuiStatus v-if="state" :state="state.kind" data-test="state">{{ state.label }}</OuiStatus>
      <span v-if="s.project" class="oui-truncate em-project" data-test="project">
        <strong data-test="project-name">{{ s.project.name }}</strong> · {{ t('load.plate', { plate: s.project.plate, plates: s.project.plates }) }} · {{ tn('load.objects', targets.count) }}
      </span>
    </template>
    <template v-if="s.project && !s.loading" #actions>
      <Button :label="t('load.again')" severity="secondary" size="small" data-test="reload" :disabled="tracker.isBusy('apply')" @click="reloadProject">
        <template #icon><OuiIcon :icon="refresh" :size="14" /></template></Button>
    </template>
  </OuiAppBar>

  <main class="oui-page em">
    <NoticeArea />
    <div v-show="s.tab === 'embed'" id="em-view-embed" class="em-view" role="tabpanel" aria-labelledby="oui-tab-embed"><EmbedView /></div>
    <div v-show="s.tab === 'settings'" id="em-view-settings" class="em-view" role="tabpanel" aria-labelledby="oui-tab-settings"><SettingsView /></div>
  </main>
  <ConfirmDialog />
  <!-- Keep the wrapped summary and Apply clear. A pending outcome adds a second explanation above Retry. -->
  <OuiToastHost :label="t('msg.region')" :style="s.tab === 'embed' && (s.staged.length || s.remove.length || s.project?.refresh_pauses)
    ? { '--oui-toast-bottom': s.applyUnknown ? 'min(16rem, 50vh)' : 'min(11rem, 40vh)' } : undefined" />
</template>

<style>
/* Manrope has Latin glyphs only. Chinese text takes the system's Simplified Chinese font, named here so a Japanese or
   Traditional Chinese one isn't picked first for the shared Han characters. It comes before Manrope, so the quotes
   and punctuation between Chinese words are drawn full width too. */
html:lang(zh-CN) { --oui-font: 'PingFang SC', 'Microsoft YaHei', 'Noto Sans CJK SC', 'Noto Sans SC', 'Source Han Sans SC', 'Manrope', system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; }
/* Embedder's brand colours for the kinds of insert (assets/asset-manifest.json, palette.magnet and palette.nfc; nuts
   take a steel blue of their own). On the root, where the 3D view reads them. */
:root { --em-magnet: #8c4b08; --em-nfc: #6541a6; --em-nut: #2b6cb0; --em-ink: #202731; }
:root.orca-dark { --em-magnet: #f2bc7a; --em-nfc: #c7b5ff; --em-nut: #9cc3ef; }
/* A classic scrollbar (Windows) appearing when the page grows must not narrow the page and flip the Embed layout. */
html { scrollbar-gutter: stable; }
.em-mark-insert { fill: var(--em-ink); }
/* Under 520 px the project line (its name is the 3D view's title) leaves and the chip stays. */
@container oui-appbar (max-width: 520px) { .em-project { display: none; } }
/* The view takes the page's height under the notices: the Embed panels fill it as one screen, and Settings keeps its
   status line along the bottom edge. */
.em { grid-template-rows: auto 1fr; }
.em-view { display: grid; gap: var(--oui-s3); min-width: 0; }
.em-project > strong { font-weight: 700; color: var(--oui-text); }

/* Shared by the Embed panels and Settings: what kind of insert a thing is, as a dot (in a line of text) or a tile (on a row). */
.em-kind { flex: none; display: inline-grid; place-items: center; width: 10px; height: 10px; border-radius: 50%; color: var(--em-magnet); background: currentColor; }
.em-kind[data-kind='nfc'] { color: var(--em-nfc); border-radius: 2px; }
.em-kind[data-kind='nut'] { color: var(--em-nut); border-radius: 2px; }
.em-kind.em-kind-lg { width: 28px; height: 28px; border-radius: var(--oui-radius); background: color-mix(in srgb, currentColor 16%, transparent); font-weight: 700; }
.em-row-id { flex: 1 1 0; display: grid; gap: 1px; min-width: 0; }
.em-row-id > .oui-strong { overflow-wrap: anywhere; }
.em-note { display: flex; align-items: flex-start; gap: 6px; }
.em-note > .oui-icon { margin-top: 1px; }
</style>
