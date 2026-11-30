// Claude i editorn (scripts/claude_editor.py): kommandoraden och byggnadsförslagen. Förslagen ritas
// lila och streckade, och inget ändras förrän du godkänner dem. Ett godkännande blir ett steg att ångra.
import { api } from './api';
import { editor } from './state.svelte';
import type { ClaudeStatus, Proposal, Pt } from './types';

class Claude {
  available = $state(false);
  why = $state('');
  status = $state<ClaudeStatus | null>(null);
  selected = $state(new Set<number>());
  text = $state('');
  /** Kartans synliga del [väst, syd, öst, nord], sätts av vyn. */
  view: () => [number, number, number, number] = () => [0, 0, 0, 0];
  /** Visa ett förslag (vyn zoomar dit). */
  show: (pts: Pt[]) => void = () => {};
  private seen = new Set<number>();
  private timer: ReturnType<typeof setTimeout> | undefined;

  get running() { return !!this.status?.running; }
  get proposals(): Proposal[] { return this.status?.proposals || []; }

  async init() {
    try {
      const s = await api.claudeStatus();
      this.available = !!s.available; this.why = s.why || '';
      if (s.proposals?.length || s.log?.length) { this.status = s; this.markNew(); }
      if (s.running) this.follow();
    } catch { this.available = false; this.why = 'servern svarar inte'; }
  }

  private state() {
    const s = editor.sel;
    const selection = s?.kind === 'drawing' ? `ritning ${editor.drawings.indexOf(s.d)} (${s.d.kind} ${s.d.type || ''})`
      : s?.kind === 'foot' ? `byggnad ${s.b.id}` : s?.kind === 'placed' ? `placerad ${s.p.name}` : '';
    const snap = <T>(v: T): T => $state.snapshot(v) as T;
    return { drawings: snap(editor.drawings), placed: snap(editor.placed), start: snap(editor.start),
             view: this.view().map(Math.round), selection };
  }

  private markNew() {
    const sel = new Set(this.selected);
    for (const p of this.proposals) if (!this.seen.has(p.id)) { this.seen.add(p.id); sel.add(p.id); }   // nya förslag är valda
    this.selected = sel;
  }

  async send() {
    const text = this.text.trim();
    if (!text || this.running) return;
    try { await api.claude('api/claude', { text, state: this.state() }); }
    catch (e) { editor.note('Claude: ' + (e as Error).message, 'fel'); return; }
    this.text = '';
    this.follow();
  }

  async reset() {
    await api.claude('api/claude/ny', {}).catch(() => {});
    this.status = null; this.selected = new Set();
  }

  /** Uppskatta först kostnaden och fråga, kör sedan. */
  async buildings(mod: string) {
    let est: { konturer: number; omgangar: number; usd: number };
    try { est = await api.claude('api/claude/byggnader', { uppskatta: true, state: this.state(), mod }); }
    catch (e) { editor.note('Claude: ' + (e as Error).message, 'fel'); return; }
    if (!est.konturer) { editor.note('Alla konturer har redan en byggnad.'); return; }
    if (!confirm(`Claude väljer byggnad till ${est.konturer} konturer utan byggnad${mod ? ' (bara ' + mod + ')' : ''}, i ${est.omgangar} `
                 + `omgångar. Det kostar ungefär ${est.usd} USD. Köra?`)) return;
    try { await api.claude('api/claude/byggnader', { state: this.state(), mod }); }
    catch (e) { editor.note('Claude: ' + (e as Error).message, 'fel'); return; }
    this.follow();
  }

  /** Läs läget tills Claude är klar. */
  follow() {
    clearTimeout(this.timer);
    this.status = { ...(this.status || { log: [], proposals: [] }), running: true } as ClaudeStatus;
    const tick = async () => {
      try { this.status = await api.claudeStatus(); } catch { this.timer = setTimeout(tick, 3000); return; }
      this.markNew();
      if (this.status.running) this.timer = setTimeout(tick, 1500);
    };
    tick();
  }

  toggle(id: number) {
    const s = new Set(this.selected);
    if (s.has(id)) s.delete(id); else s.add(id);
    this.selected = s;
  }

  async accept() {
    const props = this.proposals.filter(p => this.selected.has(p.id));
    if (!props.length) return;
    for (const p of props) {
      const d = JSON.parse(JSON.stringify(p.data));
      if (p.typ === 'ritning') editor.drawings.push(d);
      else if (p.typ === 'byggnad') {
        if (typeof d.ref === 'number') editor.placed = editor.placed.filter(x => x.ref !== d.ref);
        editor.placed.push(d);
      } else if (p.typ === 'bort') {
        const w = JSON.stringify(d.was);
        editor.drawings = editor.drawings.filter(x => JSON.stringify(x) !== w);
      } else if (p.typ === 'start') Object.assign(editor.start, d);
      else if (p.typ === 'startfalt') editor.start.falt = d.falt;
    }
    editor.commit('placed', 'drawings', 'start');                       // hela godkännandet blir ett steg att ångra
    editor.note(`${props.length} förslag godkända.`);
    await this.drop(props.map(p => p.id));                              // de som inte var valda ligger kvar
  }

  async drop(ids: number[]) {
    await api.claude('api/claude/rensa', { ids }).catch(() => {});
    if (this.status) this.status = { ...this.status, proposals: this.proposals.filter(p => !ids.includes(p.id)) };
    const s = new Set(this.selected); ids.forEach(id => s.delete(id)); this.selected = s;
  }

  /** Punkterna i ett förslag, för att zooma dit. */
  points(p: Proposal): Pt[] {
    const d = p.data;
    if (p.typ === 'ritning') return d.points || [];
    if (p.typ === 'byggnad') return [[d.x, d.y]];
    if (p.typ === 'bort') return d.was?.points || [];
    if (p.typ === 'start') return d.gard ? [d.gard] : [];
    if (p.typ === 'startfalt') return d.falt || [];
    return [];
  }
}

export const claude = new Claude();
