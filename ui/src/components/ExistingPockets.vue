<script setup lang="ts">
import Button from '@orca-plugins/ui-foundation/src/ui/Button.vue';
import { OuiHint, OuiIcon, OuiListRow } from '@orca-plugins/ui-foundation/src/components';
import { trash, warning } from '@orca-plugins/ui-foundation/src/icons';
import { s } from '../app/store';
import { markRemove, targets } from '../app/project';
import { t, tMaybe, insertLabel, placementText } from '../core/i18n';
import type { Existing } from '../app/types';

/** Why a kept embedded pocket stops Apply, while it is not marked for removal. */
const blockText = (x: Existing) => (x.block && !s.remove.includes(x.id)
  ? t('list.keptBlocked', { reason: tMaybe(`block.${x.block}`, x.block).replace(/\.$/, '') }) : '');
function location(x: Existing): string {
  // An older reply can identify the model without telling us which copy the coordinates refer to.
  const entries = s.project?.objects;
  const o = x.object == null ? entries?.find(o => o.id === x.object_id && (x.instance == null || o.instance === x.instance)) : entries?.[x.object];
  if (!o || o.id !== x.object_id || (x.object_name && o.name !== x.object_name)) return placementText(x);
  const { label, name, scope } = targets.value.options[o.object];
  const source = x.object != null || x.instance != null ? label : x.object_name || scope ? name : undefined;
  return [placementText(x, source), scope].filter(Boolean).join(' · ');
}
const name = (x: Existing) => [insertLabel(x.label, x.insert), location(x)].filter(Boolean).join(' · ');
</script>

<!-- The pockets an earlier Apply left in the project, as rows like the staged ones. The bin marks one for removal in
     the new copy: its row is struck through and says so, with Undo in the bin's place. An embedded one whose pause can
     no longer be written says why on its row, and Apply waits until it is marked for removal. -->
<template>
  <div class="em-existing">
    <div class="em-labelled em-existing-head"><p id="em-existing-l" class="oui-label">{{ t('list.existing') }}</p><OuiHint :label="t('list.existing')">{{ t('list.existingHelp') }}</OuiHint></div>
    <ul class="oui-list" aria-labelledby="em-existing-l" data-test="existing">
      <OuiListRow v-for="x in s.project?.existing ?? []" :key="x.id" :data-removed="s.remove.includes(x.id) || undefined">
        <span class="em-row-id">
          <span class="oui-strong em-existing-name">{{ insertLabel(x.label, x.insert) }}</span>
          <span v-if="location(x)" class="oui-meta oui-num">{{ location(x) }}</span>
          <span class="oui-meta" role="status">{{ s.remove.includes(x.id) ? t('list.willRemove') : t(`mode.${x.mode}`) }}</span>
          <span v-if="blockText(x)" class="oui-meta em-warn em-note" data-test="existing-block"><OuiIcon :icon="warning" :size="13" />{{ blockText(x) }}</span>
          <span v-else-if="x.suppressed && !s.remove.includes(x.id)" class="oui-meta em-warn">{{ tMaybe('warn.' + x.suppressed, x.suppressed) }}</span>
        </span>
        <template #actions>
          <!-- One button that changes its face, so the focus stays on it through a press. -->
          <Button :id="'rm-' + x.id" text size="small" :severity="s.remove.includes(x.id) ? 'secondary' : 'danger'" :label="s.remove.includes(x.id) ? t('list.undo') : undefined"
                  :aria-label="s.remove.includes(x.id) ? t('list.keepExisting', { label: name(x) }) : t('list.removeExisting', { label: name(x), mode: t(`mode.${x.mode}`) })"
                  @click="markRemove(x.id, !s.remove.includes(x.id))">
            <template v-if="!s.remove.includes(x.id)" #icon><OuiIcon :icon="trash" :size="14" /></template></Button>
        </template>
      </OuiListRow>
    </ul>
  </div>
</template>

<style>
.em-existing-head { padding: var(--oui-s3) var(--oui-s4) var(--oui-s1); }
.em-existing .oui-listrow { min-height: 44px; }
.em-existing .oui-listrow[data-removed] .em-existing-name { text-decoration: line-through; color: var(--oui-muted); }
.em-list .oui-panel-body > * + .em-existing { border-top: 1px solid var(--oui-border); }
</style>
