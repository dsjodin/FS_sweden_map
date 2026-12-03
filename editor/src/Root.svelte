<script lang="ts">
  // Vyn efter adressen: startsidan (/), guiden (/k/<namn>/forbered) eller editorn (/k/<namn>/). Varje vy
  // laddas för sig, så att startsidan inte behöver vänta på editorns 3D och kartor.
  import { route } from './lib/kartor.svelte';

  const r = route();
  try {                                            // editorns tema (ui.svelte.ts) gäller också startsidan och guiden
    document.documentElement.dataset.theme = JSON.parse(localStorage.getItem('byggeditor2.theme') || '"system"');
  } catch { /* privat läge */ }
  const view = r.view === 'start' ? import('./views/Start.svelte')
    : r.view === 'forbered' ? import('./views/Forbered.svelte') : import('./App.svelte');
</script>

{#await view then m}<m.default />{:catch e}<p style="padding: 20px">Kunde inte ladda sidan: {e.message}</p>{/await}
