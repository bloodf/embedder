<script setup lang="ts">
import { computed } from 'vue';
import Button from '@orca-plugins/ui-foundation/src/ui/Button.vue';
import { OuiBanner, OuiIcon, OuiReadout, OuiSavedCopy } from '@orca-plugins/ui-foundation/src/components';
import { pause, refresh } from '@orca-plugins/ui-foundation/src/icons';
import { s, tracker } from '../app/store';
import { loadProject, openResult } from '../app/project';
import { t, tn, tMaybe, fmt, insertLabel, placementText } from '../core/i18n';
import { splitLead } from '../app/logic';

// The copy is named after the project it was made from: its file name (a time stamp and an id) and the folder it is
// kept in are storage details. The shared card shows the path only when OrcaSlicer could not open the copy and the
// user has to find the file.
const props = defineProps<{ previous?: boolean }>();
const result = computed(() => props.previous ? s.earlier : s.result);
const opened = computed(() => props.previous ? s.earlierOpened : s.opened);
const time = computed(() => props.previous ? s.earlierAt : s.applies);
const name = computed(() => (props.previous ? null : s.project?.name) || result.value?.name || '');
const said = computed(() => {
  const r = result.value;
  if (!r) return '';
  if (!r.pockets && !r.removed) return t('result.refreshed', { name: name.value });
  if (!r.pockets && r.removed) return tn('result.removedOnly', r.removed, { name: name.value });
  return [tn('result.added', r.pockets, { name: name.value }), r.removed ? tn('result.alsoRemoved', r.removed) : ''].filter(Boolean).join(' ');
});
const warnings = computed(() => (result.value?.warnings ?? []).map(w => [w, ...splitLead(tMaybe(`warn.${w}`, w))] as const));
type PauseItem = NonNullable<typeof s.result>['pauses'][number]['items'][number];
/** "2 pcs Ø6 × 3 mm disc (N up)": what goes in at a pause, in the page's words (the G-code comment is English). */
const itemText = (i: PauseItem) => tn('pause.item', i.n, { label: insertLabel(i.label, i.insert) + (i.polarity ? ` (${t(`polarity.${i.polarity}`)})` : '') });
// Once OrcaSlicer was asked to open the copy, Open is the second try, not the step still to do (`asked`).
const asked = computed(() => opened.value === 'asked');
const labels = computed(() => ({ heading: t('result.heading'), open: t(asked.value ? 'result.openAgain' : 'result.open'), copyPath: t('result.copyPath'), copied: t('common.copied'), path: t('result.pathLabel') }));
</script>

<!-- After Apply the job is over: the new copy is the project now, so the page offers to open it and asks for
     Load project again before any more pockets (a second Apply on the old copy would drop the first one's). -->
<template>
  <section v-if="result" class="em-result" data-test="result" :aria-label="t('result.title')">
    <OuiBanner tone="success" :title="t('result.title')" data-test="result-banner" dismissible :dismiss-key="'result:' + time + ':' + result.path"><span>{{ said }}</span></OuiBanner>

    <!-- What to do at the printer is the main line: where the print stops and what goes in. -->
    <div v-if="result.pauses.length && !result.warnings.includes('pause_will_not_run')" class="oui-hero em-result-pauses" data-test="result-pauses">
      <OuiReadout v-for="p in result.pauses" :key="p.top_z" :icon="pause" :label="t('plan.pause')" :value="'Z ' + fmt.number(p.top_z, 2)" :unit="t('unit.mm')" size="lg" :sub="p.items.map(itemText).join(', ')" />
    </div>
    <OuiBanner v-for="[w, lead, rest] in warnings" :key="w" tone="warn" :title="lead" data-test="result-warning"><template v-if="rest">{{ rest }}</template></OuiBanner>
    <ul v-if="result.placements?.length" class="oui-list" :aria-label="t('list.inserts')" data-test="placements">
      <li v-for="p in result.placements" :key="p.id + '/' + p.object" class="em-placement">
        <span class="oui-strong">{{ insertLabel(p.label, p.insert) }} · {{ t(`mode.${p.mode}`) }}</span>
        <span class="oui-meta oui-num">{{ placementText(p) }}</span>
      </li>
    </ul>

    <OuiSavedCopy :title="name" :meta="t('result.meta', { time: fmt.time(time / 1000) })" :file="result.name" :path="result.path" :labels="labels"
                  :failed="opened === 'none'" :status="opened ? t(asked ? 'result.asked' : 'result.none') : undefined"
                  :status-state="opened ? (asked ? 'pending' : 'warn') : undefined" :asked="asked" :opening="tracker.isBusy('open')" @open="openResult(props.previous)">
      <template #actions>
        <Button v-if="!props.previous" :label="t('load.again')" severity="secondary" :disabled="!!s.loading" data-test="result-reload" @click="loadProject"><template #icon><OuiIcon :icon="refresh" :size="14" /></template></Button>
      </template>
      <p data-test="result-copy">{{ t('result.copy') }}</p>
      <p data-test="result-next">{{ t('result.next') }}</p>
      <p v-if="result.pruned" data-test="result-pruned">{{ tn('result.pruned', result.pruned) }}</p>
    </OuiSavedCopy>
  </section>
</template>

<style>
.em-result { display: grid; gap: var(--oui-s3); width: min(100%, 880px); margin-top: var(--oui-s4); }
.em-result-pauses { display: flex; flex-wrap: wrap; gap: var(--oui-s4) var(--oui-s8); }
.em-placement { display: grid; gap: var(--oui-s1); padding: var(--oui-s2) 0; overflow-wrap: anywhere; }
</style>
