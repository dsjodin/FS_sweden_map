<script lang="ts">
  import Trash2 from '@lucide/svelte/icons/trash-2';
  import { adoptField, adoptLand, deleteSelected, removeField, removeLand } from '../../lib/actions';
  import { AREA, AREA_HELP, GRASS, GRASS_TYPES, TERRAIN, TERRAIN_NEW } from '../../lib/legend';
  import { KANTER, editor } from '../../lib/state.svelte';
  import { ui } from '../../lib/ui.svelte';
  import type { GrassKind, Kanter, TerrainForm, Terrang } from '../../lib/types';
  import Num from '../Num.svelte';
  import Section from '../Section.svelte';
  import Slider from '../Slider.svelte';

  const sel = $derived(editor.sel?.kind === 'drawing' && editor.sel.d.kind === 'yta' ? editor.sel.d : null);
  const stroke = $derived(editor.sel?.kind === 'drawing' && editor.sel.d.kind === 'höjddrag' ? editor.sel.d : null);
  const klon = $derived(editor.sel?.kind === 'drawing' && editor.sel.d.kind === 'höjdklon' ? editor.sel.d : null);
  const cb = editor.opts.cloneBrush;
  const dist = (p: [number, number] | null | undefined) => (p ? Math.round(Math.hypot(p[0], p[1])) : 0);
  const hb = editor.opts.heightBrush;
  const field = $derived.by(() => {
    const s = editor.sel;
    if (s?.kind !== 'genfield') return null;
    const parts = (editor.data?.fieldsBase || []).filter(f => f.id === s.id);
    return parts.length ? { id: s.id, parts, ha: parts.reduce((a, f) => a + f.ha, 0), groda: parts[0].groda } : null;
  });
  const land = $derived(editor.sel?.kind === 'genland' ? editor.sel.a : null);
  const types = Object.keys(AREA);
  const nFields = $derived(new Set((editor.data?.fieldsBase || []).map(f => f.id)).size);
  function setKant<K extends keyof Kanter>(k: K, v: Kanter[K]) { editor.kanter[k] = v; editor.commit('kanter'); }
  const grassDefault = (type?: string) => (type === 'tomt' ? editor.kanter.gras_tomt : editor.kanter.gras_mark);
  function setTerrain(t: Partial<Terrang> | null) {
    if (!sel) return;
    if (t === null) delete sel.terrang;
    else sel.terrang = { ...(sel.terrang || TERRAIN_NEW), ...t };
    editor.commit('drawings');
  }
  const changed = $derived((Object.keys(KANTER) as (keyof Kanter)[]).some(k => editor.kanter[k] !== KANTER[k]));
</script>

{#if field}
  <Section title="Fält från bygget">
    <div><b>{field.groda}</b>, {field.ha.toFixed(1)} ha{field.parts.length > 1 ? `, ${field.parts.length} delar` : ''}</div>
    <div class="row"><button class="btn primary" onclick={() => adoptField(field.id)}>Ta över och ändra konturen</button>
      <button class="btn danger" onclick={() => removeField(field.id)}>Ta bort fältet</button></div>
    <p class="muted small">När du tar över blir fältet en åker med hörn som går att dra, och det behåller sin gröda och sitt block. Bygget
      använder din kontur i stället för skiftets. Tar du bort din åker kommer originalet tillbaka. Ett borttaget fält blir gräs.</p>
  </Section>
{:else if land}
  <Section title="{land.klass === 'tomt' ? 'Tomt' : 'Gårdsplan'} från datan">
    <div class="muted">{land.klass === 'tomt' ? 'Gräsmatta med grus närmast husen.' : 'Grus.'}{land.halen.length ? ` ${land.halen.length} hål.` : ''}</div>
    <div class="row"><button class="btn primary" onclick={() => adoptLand(land)}>Ta över och ändra</button>
      <button class="btn danger" onclick={() => removeLand(land)}>Ta bort</button></div>
    <p class="muted small">När du tar över blir ytan en ritad {land.klass} med hörn som går att dra, och du kan byta typ (till exempel till gräs).
      En borttagen yta blir det som ligger under, oftast gräs.</p>
  </Section>
{/if}

{#if sel}
  <Section title={sel.ersatter?.startsWith('skifte:') ? 'Övertaget fält' : sel.ersatter ? 'Övertagen yta' : 'Vald yta'}>
    <div class="row">
      <select value={sel.type} onchange={e => { sel.type = (e.target as HTMLSelectElement).value;
        if (sel.type === 'åkerholme' && !sel.terrang) sel.terrang = { ...TERRAIN_NEW };      // holmen får en kulle
        editor.commit('drawings'); }}>
        {#each types as t (t)}<option>{t}</option>{/each}
      </select>
      <button class="btn danger" onclick={deleteSelected}><Trash2 size={14} />{sel.ersatter ? 'Ta bort ändringen' : 'Ta bort'}</button>
    </div>
    {#if GRASS_TYPES.has(sel.type || '')}
      <div class="row"><span class="muted">Gräset</span>
        <select class="grow" value={sel.grashojd || ''} onchange={e => { const v = (e.target as HTMLSelectElement).value as GrassKind | '';
          if (v) sel.grashojd = v; else delete sel.grashojd; editor.commit('drawings'); }}>
          {#if sel.type !== 'gräshöjd'}<option value="">som standard ({grassDefault(sel.type)})</option>{/if}
          {#each GRASS as [k, label] (k)}<option value={k}>{label}</option>{/each}
        </select></div>
    {/if}
    <div class="row"><span class="muted">Höjden</span>
      <select class="grow" value={sel.terrang?.form || ''} onchange={e => { const v = (e.target as HTMLSelectElement).value as TerrainForm | '';
        setTerrain(v ? { form: v } : null); }}>
        {#if sel.type !== 'höjd'}<option value="">som terrängen</option>{/if}
        {#each TERRAIN as [k, label] (k)}<option value={k}>{label}</option>{/each}
      </select></div>
    {#if sel.terrang}
      <div class="kant"><Num label={sel.terrang.form === 'kulle' ? 'Höjd i mitten' : sel.terrang.form === 'plan' ? 'Över medelhöjden' : 'Höj (minus sänker)'}
        value={sel.terrang.meter} min={-20} max={20} step={0.25} unit="m" width={58} onchange={v => setTerrain({ meter: v })} /></div>
      {#if sel.terrang.form !== 'kulle'}
        <div class="kant"><Num label="Övergång innanför kanten" value={sel.terrang.kant} min={0} max={30} step={0.5} unit="m" width={58}
          onchange={v => setTerrain({ kant: v })} /></div>
      {/if}
      <p class="muted small">{sel.terrang.form === 'kulle' ? 'Kullen är högst där ytan är som bredast och rundas av mot kanten. Passar för åkerholmar.'
        : sel.terrang.form === 'plan' ? 'Ytan planas till sin medelhöjd. Bra för en plan gräsyta eller uppställningsplats.'
        : 'Hela ytan höjs eller sänks.'} Marken utanför ytan ändras inte. Syns i 3D-vyn när förhandsvisningen är klar.</p>
    {/if}
    {#if sel.ersatter?.startsWith('skifte:')}<p class="small">Behåller grödan och blocket från skiftet.{sel.type !== 'åker' ? ' Som ' + sel.type + ' blir det inget fält.' : ''}</p>{/if}
    <p class="muted small">{sel.points?.length} hörn{sel.halen?.length ? `, ${sel.halen.length} hål` : ''}. Dra de blå hörnen för att ändra formen,
      dra en liten punkt för att lägga till ett hörn, högerklicka för att ta bort ett.{sel.ersatter ? ' Tar du bort ändringen kommer originalet tillbaka.' : ''}</p>
  </Section>
{/if}

{#if stroke}
  <Section title="Höjddrag">
    <div class="row"><Num label="Bredd" value={stroke.bredd} min={2} max={400} step={1} unit="m"
        onchange={v => { stroke.bredd = v; editor.commit('drawings'); }} />
      <Num label="Höjd" value={stroke.meter} min={-30} max={30} step={0.25} unit="m"
        onchange={v => { if (v) { stroke.meter = v; editor.commit('drawings'); } }} /></div>
    <div class="row"><button class="btn danger" onclick={deleteSelected}><Trash2 size={14} />Ta bort</button></div>
    {@render change()}
    <p class="muted small">Positiv höjd höjer marken, negativ sänker. Dra draget för att flytta det, eller flytta med piltangenterna.</p>
  </Section>
{/if}

{#if klon}
  <Section title="Klon">
    <div class="row"><Num label="Bredd" value={klon.bredd} min={2} max={400} step={1} unit="m"
        onchange={v => { klon.bredd = v; editor.commit('drawings'); }} />
      <Num label="Styrka" value={Math.round((klon.styrka ?? 1) * 100)} min={10} max={100} step={5} unit="%"
        onchange={v => { klon.styrka = v / 100; editor.commit('drawings'); }} /></div>
    <label class="check"><input type="checkbox" checked={!!klon.forma}
      onchange={e => { if ((e.target as HTMLInputElement).checked) klon.forma = true; else delete klon.forma; editor.commit('drawings'); }} />
      Bara formen (behåll markens nivå)</label>
    <div class="row"><button class="btn danger" onclick={deleteSelected}><Trash2 size={14} />Ta bort</button></div>
    {@render change()}
    <p class="muted small">Kopierar {klon.forma ? 'formen' : 'höjden'} från {dist(klon.kalla)} m bort (den streckade linjen). Dra klonen för att flytta den: källan
      följer med på samma avstånd.</p>
  </Section>
{/if}

{#if editor.tool === 'hojdklon'}
  <Section title="Klonpensel">
    <Slider label="Bredd" value={cb.bredd} min={2} max={100} format={v => v + ' m'} oninput={v => (cb.bredd = v)} onchange={v => (cb.bredd = v)} />
    <Slider label="Styrka" value={Math.round(cb.styrka * 100)} min={10} max={100} step={5} format={v => v + ' %'}
            oninput={v => (cb.styrka = v / 100)} onchange={v => (cb.styrka = v / 100)} />
    <label class="check"><input type="checkbox" bind:checked={cb.forma} />Bara formen (behåll markens nivå)</label>
    <p class="small">{#if !cb.source}<b>Alt+klicka</b> där höjden ska kopieras ifrån.
      {:else if !cb.offset}Källan är vald. Dra där höjden ska hamna: källan följer draget på samma avstånd.
      {:else}Kopierar från {dist(cb.offset)} m bort (den streckade ringen). <kbd>Alt</kbd>+klicka för att välja en ny källa.{/if}</p>
    {@render change()}
    <p class="muted small">{cb.forma ? 'Målet får källans form (kullar och sänkor) på sin egen nivå, så att draget inte blir en ränna där källan ligger lägre.'
      : 'Målet får källans höjd i meter. Ligger källan lägre än målet blir draget en ränna: välj då Bara formen.'} Fullt mitt på
      draget och mjukt ut mot kanterna, och med lägre styrka blandas källan med den mark som finns. Ringen visar penselns bredd,
      och i Mark-läget visar kartan sänkt mark blå och höjd mark brun när förhandsvisningen är klar.</p>
  </Section>
{/if}

{#if editor.tool === 'hojdpensel'}
  <Section title="Höjdpensel">
    <Slider label="Bredd" value={hb.bredd} min={2} max={100} format={v => v + ' m'} oninput={v => (hb.bredd = v)} onchange={v => (hb.bredd = v)} />
    <Slider label="Höjd" value={hb.meter} min={0.25} max={5} step={0.25} format={v => v.toLocaleString('sv-SE') + ' m'}
            oninput={v => (hb.meter = v)} onchange={v => (hb.meter = v)} />
    <p class="muted small">Dra med musen: marken höjs längs draget, mest i mitten och mjukt ut mot kanterna. Håll <kbd>Shift</kbd> när du
      börjar för att sänka. Flera drag på samma ställe läggs på varandra, och ett klick utan att dra gör en rund kulle eller grop.
      Ringen visar penselns bredd, och i Mark-läget visar kartan sänkt mark blå och höjd mark brun när förhandsvisningen är klar.</p>
    {@render change()}
  </Section>
{/if}

{#snippet change()}
  {@const c = ui.preview?.hojdandring}
  {#if c && (c[0] < -0.05 || c[1] > 0.05)}
    <p class="small">Höjdändringar i kartan: {c[0].toLocaleString('sv-SE')} … +{c[1].toLocaleString('sv-SE')} m{c[0] < -1.5 ? '. Djupa sänkor kan bli raviner i spelet.' : ''}</p>
  {/if}
{/snippet}

<Section title={editor.tool === 'pensel' ? 'Pensel' : editor.tool === 'yta' ? 'Rita yta' : 'Ny yta'}>
  <div class="types">
    {#each types as t (t)}
      <button class="type" class:on={editor.opts.areaType === t} onclick={() => (editor.opts.areaType = t)} title={AREA_HELP[t]}>
        <span class="sw" style:background={AREA[t]}></span>{t}
      </button>
    {/each}
  </div>
  <p class="muted small">{AREA_HELP[editor.opts.areaType]}.</p>
  {#if editor.opts.areaType === 'gräshöjd'}
    <select class="wide" value={editor.opts.grassKind} onchange={e => (editor.opts.grassKind = (e.target as HTMLSelectElement).value as GrassKind)}>
      {#each GRASS as [k, label] (k)}<option value={k}>{label}</option>{/each}
    </select>
  {/if}
  {#if editor.tool === 'pensel'}
    <Slider label="Radie" value={editor.opts.brushRadius} min={2} max={50} format={v => v + ' m'}
            oninput={v => (editor.opts.brushRadius = v)} onchange={v => (editor.opts.brushRadius = v)} />
    <p class="muted small">Måla med musen: draget slås ihop med ytor av samma typ som det rör. Håll <kbd>Shift</kbd> när du börjar
      för att sudda.</p>
  {:else if editor.tool === 'yta'}
    <p class="muted small">Klicka punkt för punkt. Dubbelklicka eller <kbd>Enter</kbd> avslutar, <kbd>Backspace</kbd> tar bort senaste
      punkten, <kbd>Esc</kbd> avbryter.</p>
  {:else}
    <div class="row"><button class="btn" onclick={() => editor.setTool('yta')}>Rita yta (A)</button>
      <button class="btn" onclick={() => editor.setTool('pensel')}>Pensel (B)</button>
      <button class="btn" onclick={() => editor.setTool('hojdpensel')}>Höjdpensel (H)</button>
      <button class="btn" onclick={() => editor.setTool('hojdklon')}>Klonpensel (K)</button></div>
    <p class="muted small">Klicka på ett fält (orange) eller en tomt (ljusgrön, streckad) från bygget för att ta över och ändra det.
      {#if !nFields}<b>Bygg kartan en gång</b> så visas fälten här.{/if}</p>
  {/if}
</Section>

<Section title="Gräset, hela kartan">
  <div class="grid">
    <span class="muted">Öppen mark</span>
    <select value={editor.kanter.gras_mark} onchange={e => setKant('gras_mark', (e.target as HTMLSelectElement).value as GrassKind)}>
      {#each GRASS as [k, label] (k)}<option value={k}>{label}</option>{/each}</select>
    <span class="muted">Tomter</span>
    <select value={editor.kanter.gras_tomt} onchange={e => setKant('gras_tomt', (e.target as HTMLSelectElement).value as GrassKind)}>
      {#each GRASS as [k, label] (k)}<option value={k}>{label}</option>{/each}</select>
  </div>
  <div class="kant"><Num label="Slaget närmast vägen" value={editor.kanter.slaget} min={0} max={10} step={0.5} unit="m" width={58}
    onchange={v => setKant('slaget', v)} /></div>
  <div class="kant"><Num label="Vägren med örter, ut till" value={editor.kanter.vagren} min={0} max={15} step={0.5} unit="m" width={58}
    onchange={v => setKant('vagren', v)} /></div>
  <div class="kant"><Num label="Örter längs åkerkanterna" value={editor.kanter.akerren} min={0} max={15} step={0.5} unit="m" width={58}
    onchange={v => setKant('akerren', v)} /></div>
  <p class="muted small">Från vägkanten: kort gräs (slaget), sedan högt gräs med hundkex, vallmo och tistel ut till vägrenens bredd.
    Längs åkrarna växer samma höga gräs. Ändra gräset på en plats med yttypen <b>gräshöjd</b>, eller på en gräs- eller tomtyta.</p>
</Section>

<Section title="Kanter, hela kartan">
  <div class="kant"><Num label="Gräskant runt åkrarna" value={editor.kanter.akerkant} min={0} max={20} step={0.5} unit="m" width={58}
    onchange={v => setKant('akerkant', v)} /></div>
  <div class="kant"><Num label="Gräs mellan väg och åker" value={editor.kanter.vagkant} min={0} max={30} step={0.5} unit="m" width={58}
    onchange={v => setKant('vagkant', v)} /></div>
  <p class="muted small">Gräskanten ligger innanför varje skiftes gräns, så två skiften får dubbelt så bred ren mellan sig. Vägrenens örter
    syns i 3D-vyn men i spelet först efter bygget. Gräskanten gäller inte åkrar du ritat eller tagit över, där är din kontur gränsen.</p>
  {#if changed}<button class="btn" onclick={() => { Object.assign(editor.kanter, KANTER); editor.commit('kanter'); }}>Som standard</button>{/if}
</Section>

<Section title="Höjdkartan, hela kartan">
  <div class="grid">
    <span class="muted">Mellan punkterna</span>
    <select value={String(editor.kanter.hojd_m_per_punkt ?? 2)}
      onchange={e => setKant('hojd_m_per_punkt', Number((e.target as HTMLSelectElement).value) as 1 | 2)}>
      <option value="2">2 m (som spelets kartor)</option><option value="1">1 m (finare diken och vägkanter)</option></select>
  </div>
  <p class="muted small">Med 1 m följer markens form diken och vägkanter med hälften så stora trianglar, men höjdkartan blir fyra gånger så
    stor och bygget och förhandsvisningen långsammare. Gäller först när kartan byggts om. 1 m är inte provat i spelet: prova med en ny
    sparfil, och välj 2 m igen om kartan inte fungerar.</p>
</Section>

<Section>
  <p class="muted small">Ytor tar över det som fanns där, i den ordning de ritas. Vägar, åar och sjöar ritas under Vägar och vatten.</p>
</Section>

<style>
  .types { display: grid; grid-template-columns: 1fr 1fr; gap: 4px; }
  .type { display: flex; gap: 8px; align-items: center; height: 30px; padding: 0 8px; border: 1px solid var(--line); border-radius: 6px;
          background: var(--panel); cursor: pointer; text-align: left; }
  .type.on { border-color: var(--accent); background: var(--accent-soft); }
  .sw { width: 14px; height: 14px; border-radius: 3px; flex: none; border: 1px solid rgba(0, 0, 0, .2); }
  .kant { margin: 6px 0; }
  .wide { width: 100%; margin-top: 6px; }
  .grid { display: grid; grid-template-columns: 90px 1fr; gap: 6px 8px; align-items: center; margin-bottom: 4px; }
  .kant :global(.num) { display: grid; grid-template-columns: 1fr auto auto; width: 100%; }
</style>
