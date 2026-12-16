<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import Button from '@orca-plugins/ui-foundation/src/ui/Button.vue';
import InputNumber from '@orca-plugins/ui-foundation/src/ui/InputNumber.vue';
import Select from '@orca-plugins/ui-foundation/src/ui/Select.vue';
import { OuiIcon } from '@orca-plugins/ui-foundation/src/components';
import { target } from '@orca-plugins/ui-foundation/src/icons';
import { s } from '../app/store';
import { bothBlocked, currentObject, meshesOf, moveTo, placeAt } from '../app/project';
import { centrePick, offsetAxes, partMesh, type Approach } from '../core/pick';
import { vDecimal } from '../core/decimal';
import { locale, t } from '../core/i18n';

const parts = computed(() => (currentObject()?.parts ?? []).filter(p => p.subtype === 'normal_part'));
const part = ref(parts.value[0]?.part);
const face = ref<Approach>('top');
const faces = computed(() => [
  { value: 'top', label: t('face.top') }, { value: 'bottom', label: t('face.bottom') },
  ...['x-', 'x+', 'y-', 'y+'].map(value => ({ value, label: t('face.side') + ' · ' + value.toUpperCase() })),
]);
const offsets = ref(false);
const values = ref<[number | null, number | null]>([0, 0]);
const disabled = computed(() => !!bothBlocked.value || s.mesh.state !== 'ready' || part.value == null || (offsets.value && values.value.includes(null)));
watch([part, face], () => { values.value = [0, 0]; });

function place(move: boolean) {
  const obj = currentObject();
  if (!obj || disabled.value || (move && s.selected == null)) return;
  const source = meshesOf(obj.object).find(m => m.part === part.value);
  const [a, b] = values.value;
  if (!source) return;
  const mesh = partMesh(source);
  try {
    const hit = centrePick([mesh], face.value, offsets.value && a != null && b != null ? [a, b] : undefined);
    if (hit && offsets.value) s.center = false;
    if (move) moveTo(hit);
    else void placeAt(hit);
  } finally {
    mesh.geometry.dispose();
    (mesh.material as { dispose(): void }).dispose();
  }
}
</script>

<template>
  <div class="em-face-picker">
    <p id="face-help" class="oui-meta">{{ t('no3d.help') }}</p>
    <div v-if="parts.length > 1" class="oui-field">
      <label id="part-l">{{ t('place.part') }}</label>
      <Select v-model="part" :options="parts.map(p => ({ value: p.part, label: (p.part + 1) + ' · ' + p.name }))"
              option-label="label" option-value="value" aria-labelledby="part-l" data-test="fallback-part" fluid />
    </div>
    <div class="em-fallback-row">
      <label id="face-l" class="oui-strong">{{ t('place.face') }}</label>
      <Select v-model="face" :options="faces" option-label="label" option-value="value"
              aria-labelledby="face-l" aria-describedby="face-help" data-test="fallback-face" />
      <Button :label="t('place.offsets')" severity="secondary" size="small" text data-test="offsets" :aria-expanded="offsets"
              aria-controls="em-offsets" @click="offsets = !offsets" />
    </div>
    <div v-show="offsets" id="em-offsets" class="em-two">
      <div v-for="(axis, i) in offsetAxes(face)" :key="axis" class="oui-field">
        <label :for="i ? 'offset-b' : 'offset-a'">{{ 'XYZ'[axis] }}</label>
        <InputNumber v-model="values[i]" v-decimal :locale="locale" :input-id="i ? 'offset-b' : 'offset-a'" :max-fraction-digits="2"
                     :invalid="values[i] == null" :suffix="' ' + t('unit.mm')" fluid />
      </div>
    </div>
    <Button v-if="s.selected != null" id="em-move" :label="t('place.move')" severity="secondary"
            :disabled="disabled" data-test="fallback-move" @click="place(true)" />
    <Button id="em-place" :label="t(s.selected == null ? 'place.button' : 'form.title')" severity="secondary"
            :disabled="disabled" data-test="fallback-place" @click="place(false)">
      <template #icon><OuiIcon :icon="target" :size="14" /></template></Button>
  </div>
</template>
<style>
.em-face-picker { display: grid; grid-template-columns: minmax(0, 1fr); gap: var(--oui-s2); }
.em-fallback-row { display: flex; flex-wrap: wrap; align-items: center; gap: var(--oui-s2) var(--oui-s3); }
</style>
