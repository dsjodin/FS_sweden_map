<script lang="ts">
  // Guiden för en karta (/k/<namn>/forbered): välj området, lägg in det som behövs för datan och hämta den.
  // Stegen är desamma som i pipeline.py, och servern kör dem ett i taget (scripts/kartor.py).
  //   1. Område: områdesväljaren (omradesval.html) i en ram. "Använd området" sparar rutan i area.json.
  //   2. Data: Lantmäteriets konto, Topografi 10 för länet, fastighetsgränser och ortofoto.
  //   3. Hämta och bygg: stegen med status och logg, sedan kontrollkartan och editorn.
  import ArrowLeft from '@lucide/svelte/icons/arrow-left';
  import Check from '@lucide/svelte/icons/check';
  import CircleAlert from '@lucide/svelte/icons/circle-alert';
  import CircleCheck from '@lucide/svelte/icons/circle-check';
  import CircleDashed from '@lucide/svelte/icons/circle-dashed';
  import CircleMinus from '@lucide/svelte/icons/circle-minus';
  import LoaderCircle from '@lucide/svelte/icons/loader-circle';
  import Upload from '@lucide/svelte/icons/upload';
  import { onMount } from 'svelte';
  import { files } from '../lib/filer.svelte';
  import { guide, km, mapUrl, PHASE_LABEL, rootUrl, route, when } from '../lib/kartor.svelte';
  import type { SourceKey, StepStatus } from '../lib/types';

  const r = route();
  const name = r.view === 'start' ? '' : r.map;
  const st = $derived(guide.status);
  const jobs = $derived(guide.jobs);
  const working = $derived(!!st?.arbetar);
  let step = $state<1 | 2 | 3>(1);
  let picked = false;
  let pending = $state<{ lat: number; lon: number; size: number } | null>(null);
  let message = $state<{ text: string; kind: 'ok' | 'fel' } | null>(null);
  // Ett jobb som startades i steg 2: Topografi 10 packas upp, eller fastigheterna hämtas från kommunernas kartor
  let task = $state<'topo' | 'fastigheter' | null>(null);
  const topoZips = $derived(st?.topografi_zip ?? []);
  const topoPending = $derived(topoZips.filter(z => !z.uppackad));
  const size = (b: number) => b >= 1e9 ? `${(b / 1e9).toLocaleString('sv-SE', { maximumFractionDigits: 1 })} GB`
                                   : `${Math.max(1, Math.round(b / 1e6))} MB`;
  let lmUser = $state('');
  let lmPassword = $state('');
  let lmEdit = $state(false);
  let ortho = $state(false);
  let topoInput: HTMLInputElement | undefined = $state();
  let parcelInput: HTMLInputElement | undefined = $state();
  let frameKey = $state(0);
  let showLog = $state(false);

  const DATA_SOURCES: [SourceKey, string, string][] = [
    ['osm', 'OpenStreetMap', 'vägar, vatten och byggnader där Topografi 10 saknas'],
    ['falt', 'Jordbruksverkets fält', 'skiftena och blocken'],
    ['hojd', 'Höjdmodellen', 'Lantmäteriet, krävs för att bygga kartan'],
    ['marktacke', 'Marktäcke', 'Lantmäteriet: skog, åker, bebyggelse'],
    ['trad', 'Träden', 'Lantmäteriets laserdata'],
    ['ortofoto', 'Ortofoto', 'Lantmäteriet, bakgrund i editorn och kontrollkartan'],
    ['fastigheter', 'Fastighetsgränser', 'valfritt, markområdena'],
  ];
  /** Stegen som gör områdesväljaren (kartor.TITLES för osm, analys, valjare). */
  const AREA_TITLES = ['OpenStreetMap', 'Statistik per kartstorlek', 'Områdesväljaren'];
  const ICON: Record<StepStatus, typeof Check> = {
    väntar: CircleDashed, kör: LoaderCircle, klar: CircleCheck, fel: CircleAlert, hoppad: CircleMinus, avbruten: CircleMinus,
  };
  const canOpen = $derived(!!st?.kallor.hojd);
  const buildFailed = $derived(!!jobs?.steg.some(s => s.titel === 'Kartan (build_map.py)' && s.status === 'fel'));
  const stepDone = $derived({
    1: !!st?.kallor.omradesval && !st?.inaktuell.length,
    2: !!st && (st.lm?.finns ?? false) && st.topografi_finns,
    3: !!st?.byggd,
  });

  function note(text: string, kind: 'ok' | 'fel' = 'ok') { message = { text, kind }; }

  /** Områdesväljaren i ramen skickar {typ: 'omradesval', lat, lon, size} med "Använd området". */
  function onMessage(e: MessageEvent) {
    if (e.origin !== location.origin || e.data?.typ !== 'omradesval') return;
    const { lat, lon, size } = e.data as { lat: number; lon: number; size: number };
    pending = { lat: +lat.toFixed(5), lon: +lon.toFixed(5), size };
  }
  async function saveArea() {
    if (!pending) return;
    try {
      await guide.setArea(pending.lat, pending.lon, pending.size);
      note('Området är sparat. Statistiken och områdesväljaren görs om.');
      pending = null;
    } catch (e) { note((e as Error).message, 'fel'); }
  }
  async function saveLm() {
    try { await guide.setLm(lmUser, lmPassword); lmPassword = ''; lmEdit = false; note('Kontot finns nu i serverns minne till nästa omstart.'); }
    catch (e) { note((e as Error).message, 'fel'); }
  }
  async function upload(list: FileList | null | undefined, input?: HTMLInputElement) {
    if (!list?.length) return;
    const chosen = [...list];
    if (input) input.value = '';
    await files.upload(chosen);
    files.open = false;
    const bad = files.uploads.filter(u => u.state === 'fel');
    if (bad.length) note(bad.map(u => u.error).join(' '), 'fel');
    else note(`${chosen.map(f => f.name).join(', ')} är uppladdad${chosen.length > 1 ? 'e' : ''}.`);
    await guide.refresh();
  }
  async function unpackTopo() {
    try { await guide.unpackTopo(); task = 'topo'; }
    catch (e) { note((e as Error).message, 'fel'); }
  }
  async function fetchParcels() {
    try { await guide.fetchParcels(); task = 'fastigheter'; }
    catch (e) { note((e as Error).message, 'fel'); }
  }
  async function fetchData() {
    try { await guide.fetchData(ortho); step = 3; showLog = false; }
    catch (e) { note((e as Error).message, 'fel'); }
  }

  guide.onDone = () => {
    frameKey++;                                          // områdesväljaren kan vara omgjord
    if (task) {
      const why = guide.jobs?.steg.find(s => s.orsak)?.orsak ?? 'se loggen';
      if (task === 'topo') note(guide.jobs?.fel ? `Topografi 10 gick inte att packa upp: ${why}` : 'Topografi 10 är uppackad.',
                                guide.jobs?.fel ? 'fel' : 'ok');
      else note(guide.jobs?.fel ? `Fastighetsgränserna gick inte att hämta: ${why}` : 'Fastighetsgränserna är hämtade.',
                guide.jobs?.fel ? 'fel' : 'ok');
      task = null;
      return;
    }
    if (guide.jobs?.fel) note('Ett steg misslyckades. Se loggen.', 'fel');
  };
  $effect(() => {                                        // första gången: steget som kartan har kommit till
    if (!st || picked) return;
    picked = true;
    const areaRun = !!st.steg?.steg.some(s => AREA_TITLES.includes(s.titel) && (s.status === 'kör' || s.status === 'väntar'));
    step = st.arbetar ? (areaRun ? 1 : 3) : st.fas === 'ny' || st.fas === 'omrade' ? 1 : 3;
    if (st.lm?.kalla !== 'miljo') lmUser = st.lm?.anvandare || '';
    document.title = `${st.titel}: förbered – Byggeditor`;
  });
  $effect(() => { if (jobs?.fel) showLog = true; });

  onMount(() => {
    window.addEventListener('message', onMessage);
    guide.refresh();
    return () => { window.removeEventListener('message', onMessage); guide.stop(); };
  });
</script>

<div class="page">
  <header class="top">
    <a class="btn" href={rootUrl()}><ArrowLeft size={15} />Alla kartor</a>
    <div class="brand">{st?.titel || name}</div>
    {#if st}<span class="muted small">{[km(st.storlek), st.lan_namn, PHASE_LABEL[st.fas]].filter(Boolean).join(' · ')}</span>{/if}
    <span class="grow"></span>
    {#if working}<span class="busy small"><LoaderCircle size={14} class="spin" />Kör stegen …</span>{/if}
    <a class="btn primary" class:disabled={!canOpen || working} href={canOpen && !working ? mapUrl(name) : undefined}
       title={canOpen ? 'Öppna kartan i editorn' : 'Hämta datan först'}>Öppna i editorn</a>
  </header>

  {#if guide.error && !st}
    <div class="center"><p class="err">{guide.error}</p><a class="btn" href={rootUrl()}>Alla kartor</a></div>
  {:else if !st}
    <div class="center muted">Läser kartan …</div>
  {:else}
    <div class="body">
      <nav class="steps" aria-label="Steg">
        {#each [[1, 'Område', 'Mittpunkt och storlek'], [2, 'Data', 'Konto, Topografi 10, fastigheter'], [3, 'Hämta och bygg', 'Stegen och kontrollkartan']] as [n, label, sub] (n)}
          <button class:on={step === n} onclick={() => (step = n as 1 | 2 | 3)}>
            <span class="num" class:done={stepDone[n as 1 | 2 | 3]}>{#if stepDone[n as 1 | 2 | 3]}<Check size={13} />{:else}{n}{/if}</span>
            <span><b>{label}</b><small>{sub}</small></span>
          </button>
        {/each}
        {#if jobs?.steg.length}
          <div class="mini">
            <h3>Senaste körningen</h3>
            {#each jobs.steg as s, i (i)}
              {@const Icon = ICON[s.status]}
              <div class="srow {s.status}" title={s.orsak || s.status}><Icon size={13} class={s.status === 'kör' ? 'spin' : ''} /><span>{s.titel}</span></div>
            {/each}
          </div>
        {/if}
      </nav>

      <main class:wide={step === 1}>
        {#if message}
          <div class="msg {message.kind}" role="status">
            {#if message.kind === 'fel'}<CircleAlert size={15} />{:else}<CircleCheck size={15} />{/if}
            <span>{message.text}</span><button class="link" onclick={() => (message = null)}>Stäng</button>
          </div>
        {/if}

        {#if step === 1}
          <div class="areabar">
            <div>
              <b>Området</b>
              <span class="muted small">mitt {st.mitt.lat.toLocaleString('sv-SE')}, {st.mitt.lon.toLocaleString('sv-SE')} · {km(st.storlek)}</span>
              {#if st.inaktuell.length}<span class="warn small">Datan hämtades för det förra området: hämta den igen i steg 3.</span>{/if}
            </div>
            <span class="grow"></span>
            {#if pending}
              <span class="small">Nytt: {pending.lat.toLocaleString('sv-SE')}, {pending.lon.toLocaleString('sv-SE')} · {km(pending.size)}</span>
              <button class="btn primary" disabled={working} onclick={saveArea}>Spara området</button>
              <button class="btn" onclick={() => (pending = null)}>Avbryt</button>
            {:else}
              <button class="btn primary" disabled={working || !st.kallor.omradesval} onclick={() => (step = 2)}>Nästa: data</button>
            {/if}
          </div>
          {#if st.kallor.omradesval && !(working && !st.kallor.osm)}
            {#key frameKey}<iframe class="picker" src="omradesval.html?v={frameKey}" title="Områdesväljaren"></iframe>{/key}
            <p class="small muted hint">Flytta rutan, jämför storlekarna och tryck <b>Använd området</b> i panelen till höger. Står
              knappen inte där är väljaren gjord före guiden: spara området en gång till så görs den om.</p>
          {:else if working}
            <div class="wait"><LoaderCircle size={22} class="spin" /><p>Hämtar OpenStreetMap och gör områdesväljaren. Det tar en
              till några minuter.</p></div>
          {:else}
            <div class="wait"><p>Områdesväljaren finns inte ännu.</p>
              <button class="btn primary" onclick={() => guide.setArea(st.mitt.lat, st.mitt.lon, st.storlek).catch(e => note(e.message, 'fel'))}>
                Hämta OpenStreetMap</button></div>
          {/if}

        {:else if step === 2}
          <section class="card">
            <h2>Lantmäteriets konto</h2>
            <p class="small muted">Höjdmodellen, marktäcket, träden och ortofotot hämtas från Lantmäteriet med ett Geotorget-konto som har
              behörighet till produkterna (se <code>docs/geotorget_ansokningar.md</code>).</p>
            {#if st.lm?.kalla === 'miljo'}
              <p class="ok"><CircleCheck size={15} /><span>Från serverns miljö (<code>LM_USER</code>), användare <b>{st.lm.anvandare}</b>.</span></p>
            {:else if st.lm?.finns && !lmEdit}
              <p class="ok"><CircleCheck size={15} /><span>Användare <b>{st.lm.anvandare}</b>, i serverns minne till nästa omstart.
                <button class="link" onclick={() => (lmEdit = true)}>Ändra</button></span></p>
            {:else}
              <form class="lm" onsubmit={e => { e.preventDefault(); saveLm(); }}>
                <label>Användarnamn<input type="text" bind:value={lmUser} autocomplete="username" spellcheck="false" /></label>
                <label>Lösenord<input type="password" bind:value={lmPassword} autocomplete="current-password" /></label>
                <button class="btn primary" type="submit" disabled={!lmUser.trim() || !lmPassword}>Spara</button>
              </form>
              <p class="small muted">Lösenordet hålls bara i serverns minne och skrivs aldrig till disk. Efter en omstart behöver det
                skrivas in igen, om det inte står som <code>LM_USER</code> och <code>LM_PASSWORD</code> i serverns <code>.env</code>.</p>
            {/if}
          </section>

          <section class="card">
            <h2>Topografi 10 {#if st.lan_namn}<span class="muted">för {st.lan_namn}</span>{/if}</h2>
            <p class="small muted">Lantmäteriets vägar, vattendrag och byggnader. Byggeditorns konturer att sätta byggnader på kommer
              härifrån. Ladda ner <i>Topografi 10 Nedladdning, vektor</i> från Geotorget (GeoPackage) och ladda upp zip-filen här.
              En stor fil kan i stället kopieras till <code>data/topografi10/</code> på servern och packas upp därifrån. Den är
              gemensam för alla kartor i länet.</p>
            {#if st.topografi_finns}
              <p class="ok"><CircleCheck size={15} /><span>Finns på servern{#if st.lan}{' '}för län {st.lan}{/if}.</span></p>
            {:else}
              <p class="warn"><CircleAlert size={15} /><span>Saknas{#if st.topografi.length}{' '}(finns för län {st.topografi.join(', ')}){/if}.
                Utan den används OSM för vägar och vatten, och editorn har inga konturer.</span></p>
            {/if}
            {#each topoZips as z (z.fil)}
              <p class="small" class:muted={z.uppackad}><code>data/topografi10/{z.fil}</code> ({size(z.storlek)})
                {z.uppackad ? 'är uppackad.' : 'är inte uppackad än.'}</p>
            {/each}
            <div class="row">
              {#if topoPending.length}
                <button class="btn primary" disabled={working} onclick={unpackTopo}>
                  {#if task === 'topo' && working}<LoaderCircle size={15} class="spin" />Packar upp …{:else}Packa upp{/if}</button>
              {/if}
              <button class="btn" disabled={files.busy} onclick={() => topoInput?.click()}>
                {#if files.busy}<LoaderCircle size={15} class="spin" />{:else}<Upload size={15} />{/if}Ladda upp Topografi 10 …</button>
              {#if files.busy}<span class="small muted">{Math.round(files.progress * 100)} %</span>{/if}
            </div>
            <input bind:this={topoInput} type="file" accept=".zip,.gpkg" multiple hidden onchange={() => upload(topoInput?.files, topoInput)} />
          </section>

          <section class="card">
            <h2>Fastighetsgränser <span class="muted">(valfritt)</span></h2>
            <p class="small muted">Fastigheterna som polygoner. Då blir varje fält ett eget köpbart markområde med resten av
              fastigheten. Utan dem används Jordbruksverkets block. De hämtas ur kommunernas webbkartor (Örebro och Lekeberg, hela
              kommunens lager som klipps till kartan), eller laddas upp som GeoJSON.</p>
            {#if st.kallor.fastigheter}<p class="ok"><CircleCheck size={15} /><span>Finns, från {when(st.kallor.fastigheter)}.</span></p>{/if}
            <div class="row">
              <button class="btn primary" disabled={working} onclick={fetchParcels}>
                {#if task === 'fastigheter' && working}<LoaderCircle size={15} class="spin" />Hämtar …{:else}Hämta från kommunernas kartor{/if}</button>
              <button class="btn" disabled={files.busy} onclick={() => parcelInput?.click()}><Upload size={15} />Ladda upp GeoJSON …</button>
            </div>
            <input bind:this={parcelInput} type="file" accept=".geojson,.json" hidden onchange={() => upload(parcelInput?.files, parcelInput)} />
          </section>

          <section class="card">
            <h2>Ortofoto</h2>
            <label class="check"><input type="checkbox" bind:checked={ortho} /> Hämta ortofotot (bakgrund i editorn och kontrollkartan,
              aldrig i modden). Det är stort och tar en stund.</label>
          </section>

          <div class="row end"><button class="btn primary" onclick={() => (step = 3)}>Nästa: hämta och bygg</button></div>

        {:else}
          <section class="card">
            <h2>Källor</h2>
            <table>
              <tbody>
                {#each DATA_SOURCES as [key, label, what] (key)}
                  <tr>
                    <td><b>{label}</b><div class="small muted">{what}</div></td>
                    <td class="state">
                      {#if st.kallor[key]}
                        {#if st.inaktuell.includes(key)}<span class="warn"><CircleAlert size={14} /> för det förra området</span>
                        {:else}<span class="ok"><CircleCheck size={14} /> {when(st.kallor[key])}</span>{/if}
                      {:else}<span class="muted">saknas</span>{/if}
                    </td>
                  </tr>
                {/each}
              </tbody>
            </table>
          </section>

          <section class="card">
            <div class="row">
              <h2 class="grow">Hämta och bygg</h2>
              <label class="check"><input type="checkbox" bind:checked={ortho} /> med ortofoto</label>
              <button class="btn primary" disabled={working || st.bygger} onclick={fetchData}>
                {#if working}<LoaderCircle size={15} class="spin" />Kör …{:else}{st.kallor.hojd ? 'Hämta igen och bygg' : 'Hämta datan och bygg'}{/if}</button>
            </div>
            {#if !st.lm?.finns}<p class="warn small"><CircleAlert size={14} /><span>Utan Lantmäteriets konto hoppas höjdmodellen, marktäcket och
              träden över, och kartan kan inte byggas förrän höjdmodellen finns. Lägg in kontot i steg 2.</span></p>{/if}
            {#if st.bygger}<p class="warn small">Kartan byggs i editorn just nu.</p>{/if}
            <p class="small muted">Fälten, höjdmodellen, marktäcket, träden{ortho ? ', ortofotot' : ''}, sedan kartan och kontrollkartan, ett
              steg i taget. Det tar från några minuter till en timme beroende på storleken. Sidan kan stängas under tiden.</p>
            {#if jobs?.steg.length}
              <ul class="run">
                {#each jobs.steg as s, i (i)}
                  {@const Icon = ICON[s.status]}
                  <li class={s.status}><Icon size={15} class={s.status === 'kör' ? 'spin' : ''} /><span>{s.titel}</span>
                    <span class="muted small">{s.status === 'hoppad' && s.orsak ? `hoppas över: ${s.orsak}` : s.status === 'avbruten' ? 'körs inte' : s.status}</span>
                    {#if s.status === 'fel' && s.orsak}<span class="why small">{s.orsak}</span>{/if}</li>
                {/each}
              </ul>
              {#if buildFailed && canOpen && !working}
                <div class="msg fel help">
                  <span>Kartan gick inte att bygga, men höjdmodellen finns, så den går att öppna i editorn. Hittade bygget ingen plats för
                    startgården: välj den i <b>Start-läget</b> och bygg med <b>Bygg kartan</b> där. Annars står felet i loggen.</span>
                  <a class="btn primary" href={mapUrl(name)}>Öppna i editorn</a>
                </div>
              {/if}
              <button class="link small" onclick={() => (showLog = !showLog)}>{showLog ? 'Dölj loggen' : 'Visa loggen'}</button>
              {#if showLog}<pre class="log">{jobs.logg}</pre>{/if}
            {/if}
          </section>

          {#if st.kontrollkarta || canOpen}
            <section class="card">
              <h2>Klart att titta på</h2>
              <div class="row">
                {#if st.kontrollkarta}<a class="btn" href="kontrollkarta/index.html" target="_blank" rel="noopener">Kontrollkartan</a>{/if}
                {#if canOpen}<a class="btn primary" class:disabled={working} href={working ? undefined : mapUrl(name)}>Öppna i editorn</a>{/if}
              </div>
              {#if st.byggd}<p class="small muted">Kartan byggdes senast {when(st.byggd)}.</p>{/if}
            </section>
          {/if}
        {/if}
      </main>
    </div>
  {/if}
</div>

<style>
  .page { height: 100%; display: flex; flex-direction: column; }
  .top { display: flex; align-items: center; gap: 12px; height: 54px; padding: 0 16px; flex: none;
         background: var(--panel); border-bottom: 1px solid var(--line); }
  .brand { font-weight: 700; font-size: 15px; }
  a.btn { text-decoration: none; }
  a.btn.disabled { opacity: .5; pointer-events: none; }
  .busy { display: inline-flex; align-items: center; gap: 5px; color: var(--accent); }
  .center { display: grid; place-items: center; align-content: center; gap: 10px; flex: 1; }
  .body { flex: 1; display: flex; min-height: 0; }
  .steps { width: 250px; flex: none; padding: 14px 10px; border-right: 1px solid var(--line); background: var(--panel); overflow-y: auto; }
  .steps > button { display: flex; gap: 10px; align-items: flex-start; width: 100%; padding: 9px 10px; margin-bottom: 4px;
                    border: 1px solid transparent; border-radius: 8px; background: none; cursor: pointer; text-align: left; }
  .steps > button:hover { background: var(--panel-2); }
  .steps > button.on { background: var(--accent-soft); border-color: var(--accent); }
  .steps b { display: block; }
  .steps small { color: var(--muted); font-size: 11.5px; }
  .num { flex: none; display: grid; place-items: center; width: 22px; height: 22px; border-radius: 50%; font-size: 12px; font-weight: 700;
         background: var(--panel-2); border: 1px solid var(--line); }
  .num.done { background: var(--ok); border-color: var(--ok); color: #fff; }
  .mini { margin-top: 18px; padding: 0 6px; }
  .srow { display: flex; align-items: center; gap: 6px; font-size: 12px; padding: 2px 0; }
  .srow span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  main { flex: 1; min-width: 0; overflow-y: auto; padding: 16px 20px; }
  main:not(.wide) > * { max-width: 760px; }
  main.wide { display: flex; flex-direction: column; padding: 10px 12px; }
  .areabar { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; padding: 4px 4px 10px; }
  .areabar > div { display: flex; flex-direction: column; }
  .picker { flex: 1; min-height: 420px; width: 100%; border: 1px solid var(--line); border-radius: 8px; background: var(--panel); }
  .hint { margin: 6px 4px 0; }
  .wait { flex: 1; display: grid; place-items: center; align-content: center; gap: 8px; text-align: center; color: var(--muted); }
  .card { padding: 14px 16px; margin-bottom: 12px; background: var(--panel); border: 1px solid var(--line); border-radius: 10px; }
  h2 { font-size: 15px; margin: 0 0 6px; }
  h2 .muted { font-weight: 400; }
  code { font-size: 12px; background: var(--panel-2); padding: 0 3px; border-radius: 3px; }
  .ok, .warn, .err { display: flex; align-items: center; gap: 5px; }
  p.ok, p.warn, p.err { align-items: flex-start; }
  p.ok > :global(svg), p.warn > :global(svg), p.err > :global(svg) { flex: none; margin-top: 2px; }
  .ok { color: var(--ok); }
  .warn { color: var(--warn); }
  .err { color: var(--danger); }
  .ok b, .ok code { color: var(--text); }
  .link { border: 0; background: none; padding: 0; color: var(--accent); cursor: pointer; text-decoration: underline; }
  .lm { display: flex; gap: 8px; align-items: flex-end; flex-wrap: wrap; }
  .lm label { display: flex; flex-direction: column; gap: 3px; font-size: 12px; color: var(--muted); }
  .lm input { color: var(--text); width: 200px; }
  .end { justify-content: flex-end; }
  table { width: 100%; border-collapse: collapse; }
  td { padding: 6px 0; border-bottom: 1px solid var(--line); vertical-align: top; }
  tr:last-child td { border-bottom: 0; }
  td.state { text-align: right; white-space: nowrap; font-size: 12.5px; }
  td.state span { justify-content: flex-end; }
  .run { list-style: none; margin: 8px 0; padding: 0; }
  .run li { display: flex; align-items: center; gap: 8px; padding: 4px 0; }
  .run li > span:nth-child(2) { flex: 1; }
  .run li { flex-wrap: wrap; }
  .run .why { flex-basis: 100%; padding-left: 23px; color: var(--danger); overflow-wrap: anywhere; }
  .msg.fel.help { align-items: flex-start; margin-top: 10px; color: var(--text); }
  .msg.help a { text-decoration: none; flex: none; }
  .run .klar, .srow.klar { color: var(--ok); }
  .run .fel, .srow.fel { color: var(--danger); }
  .run .kör, .srow.kör { color: var(--accent); }
  .run .hoppad, .run .avbruten, .srow.hoppad, .srow.avbruten, .srow.väntar { color: var(--muted); }
  .msg { display: flex; align-items: center; gap: 8px; padding: 8px 12px; margin-bottom: 10px; border-radius: 8px; }
  .msg span { flex: 1; }
  .msg.ok { background: color-mix(in srgb, var(--ok) 12%, transparent); }
  .msg.fel { background: color-mix(in srgb, var(--danger) 12%, transparent); color: var(--danger); }
  main.wide .msg { max-width: none; }
  @media (max-width: 800px) {
    .body { flex-direction: column; }
    .steps { width: auto; display: flex; gap: 4px; border-right: 0; border-bottom: 1px solid var(--line); padding: 6px; }
    .steps > button { margin: 0; }
    .steps small, .mini { display: none; }
  }
</style>
