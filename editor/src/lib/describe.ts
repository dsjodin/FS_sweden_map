// Korta texter om objekt, för statusraden och egenskapspanelen.
import type { Hit } from './hittest';
import { editor } from './state.svelte';
import { vehInfo } from './vehicles';
import { fruitOf, fruitSv, money } from './falt';
import { isRemoved, sgInfo } from './sparfil';

const TREE = (stage: string) => editor.data?.treeTypes.find(t => t.stage === stage)?.label || stage;

export function describeHit(h: Hit | null): string | null {
  if (!h) return null;
  switch (h.kind) {
    case 'handle': return `Punkt ${h.i + 1}: dra för att flytta, högerklicka för att ta bort`;
    case 'mid': case 'genmid': return 'Dra för att lägga till en punkt här';
    case 'genhandle': return `Punkt ${h.i + 1}: dra för att flytta (tar över det från datan)`;
    case 'placed': return `${h.p.name} (${h.p.mod || 'spelet'})`;
    case 'foot': return `${h.b.type || 'Byggnad'}, ${h.b.length} × ${h.b.width} m, ${h.b.area} m²`;
    case 'drawing': {
      const d = h.d;
      if (d.kind === 'träd') return TREE(d.type || '');
      if (d.kind === 'trädrad' || d.kind === 'plantering') return `${d.kind === 'trädrad' ? 'Trädrad' : 'Plantering'}, ${TREE(d.type || '')}`;
      if (d.kind === 'väg') return `${d.profil || d.type}, ${d.width} m`;
      if (d.kind === 'höjdklon') return `Klon: höjden från ${Math.round(Math.hypot(d.kalla![0], d.kalla![1]))} m bort, ${d.bredd} m brett, ${Math.round((d.styrka ?? 1) * 100)} %`;
      if (d.kind === 'staket') return `Staket: ${d.modell?.namn || 'sektion'}${d.stolpe ? ' med ' + (d.stolpe.namn || 'stolpar') : ''}`;
      if (d.kind === 'dekoration') return `${d.modell?.namn || 'Dekoration'}: dra för att flytta, Q/E vrider`;
      if (d.kind === 'höjddrag') return `Höjddrag: ${(d.meter || 0) > 0 ? 'höjer' : 'sänker'} ${Math.abs(d.meter || 0)} m, ${d.bredd} m brett`;
      return `${d.type || d.kind}`;
    }
    case 'gentree': return `${TREE(h.stage)} från bygget: dra för att flytta, klicka för att byta art`;
    case 'gen': return `${h.what === 'väg' ? 'Väg' : 'Vatten'} från datan: ${h.f.klass}`;
    case 'vehicle': {
      const v = editor.data?.vehicles.find(x => x.id === h.id) || editor.VE.nya.find(x => x.id === h.id);
      return v ? vehInfo(editor.data!, v.file).name : 'Maskin';
    }
    case 'genfield': return `Fält från bygget: ${h.f.groda}, ${h.f.ha} ha. Klicka för att ta över och ändra konturen`;
    case 'genland': return `${h.a.klass === 'tomt' ? 'Tomt' : 'Gårdsplan'} från datan. Klicka för att ta över och ändra`;
    case 'bridge': return `${h.b.typ === 'bro' ? 'Bro' : h.b.typ === 'trumma' ? 'Trumma' : 'Vägbank'} över ${h.b.water}: dra för att flytta längs vägen`;
    case 'farm': return 'Gårdsplanen: dra för att flytta';
    case 'field': return `Fält ${h.f.nr}: ${fruitSv(editor.mode === 'falt' ? fruitOf(h.f) : h.f.fruit)}, ${h.f.ha} ha`
      + (editor.mode === 'falt' && h.f.pris != null ? `, markområdet ${h.f.mark_ha} ha för ${money(h.f.pris)}` : '');
    case 'mill': return 'Spannmålsmottagningen: dra för att flytta, Q/E vrider';
    case 'millbuilding': return `${editor.start.mottagning_byggnader?.[h.i]?.name || 'Byggnad'} vid mottagningen: dra för att flytta, Q/E vrider`;
    case 'savegame': return `${sgInfo(h.p).name} från sparfilen${isRemoved(h.p) ? ' (tas bort vid nästa bygge)' : ''}`;
    case 'fieldedit': return h.what === 'dela' ? 'Delning: fältet delas här vid nästa bygge' : 'Sammanslagning: fälten blir ett vid nästa bygge';
  }
}
