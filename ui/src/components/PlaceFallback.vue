<script setup lang="ts">
import { OuiPanel } from '@orca-plugins/ui-foundation/src/components';
import { box } from '@orca-plugins/ui-foundation/src/icons';
import { s } from '../app/store';
import { t } from '../core/i18n';
import FacePicker from './FacePicker.vue';
</script>

<template>
  <OuiPanel class="em-fallback" :title="t('no3d.title')" :icon="box" tone="sky" data-test="no3d">
    <FacePicker :key="s.object ?? -1" />
  </OuiPanel>
</template>
<style>
.em-fallback.em-stage-panel { height: auto; align-self: start; }
</style>
