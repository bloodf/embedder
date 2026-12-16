import { createApp, watch } from 'vue';
import { installOrcaUI } from '@orca-plugins/ui-foundation/src';
import { setOuiLocale } from '@orca-plugins/ui-foundation/src/components';
import { boot } from './core/boot';
import { locale, setHostLanguage } from './core/i18n';
import { followHostTheme } from './core/theme';
import App from './App.vue';

document.body.classList.add('orca-ui');
setHostLanguage(boot.lang);
followHostTheme();
const app = createApp(App);
installOrcaUI(app, 'en', 'teal');
// The primitives' and shared components' own texts (dialog close, empty lists…) follow the page language too; the
// foundation has them in every language of this page.
watch(locale, l => {
  document.documentElement.lang = l;
  setOuiLocale(l);
}, { immediate: true });
app.mount('#app');
