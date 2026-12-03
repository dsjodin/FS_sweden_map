// Tangentbordet. Fält som tar text får sina tangenter själva.
import { claude } from './claude.svelte';
import { files } from './filer.svelte';
import { deleteSelected, finishCurrent, nudge, rotateSelected } from './actions';
import { MODES, modeDef } from './modes';
import { editor } from './state.svelte';
import { ui } from './ui.svelte';

const typing = (t: EventTarget | null) => t instanceof HTMLElement && (['INPUT', 'SELECT', 'TEXTAREA'].includes(t.tagName) || t.isContentEditable);

/** 3D-vyn kan ta egna tangenter först (till exempel WASD). Returnera true om den tog tangenten. */
export let keys3d: (e: KeyboardEvent) => boolean = () => false;
export function setKeys3d(f: (e: KeyboardEvent) => boolean) { keys3d = f; }

export function onKey(e: KeyboardEvent) {
  if (typing(e.target)) return;
  const k = e.key, big = e.shiftKey, ctrl = e.ctrlKey || e.metaKey;
  const done = () => e.preventDefault();

  if (k === 'Escape') {
    if (ui.catalogOpen || ui.shortcutsOpen || ui.logOpen || ui.downloadOpen || files.open) {
      ui.catalogOpen = ui.shortcutsOpen = ui.logOpen = ui.downloadOpen = files.open = false; return done();
    }
    if (ui.claudeOpen) { ui.claudeOpen = false; return done(); }
    editor.current = null; editor.stroke = null; editor.opts.freeItem = null; editor.opts.newVehicle = null;
    if (editor.tool !== 'valj') editor.tool = 'valj'; else editor.deselect();
    return done();
  }
  if (ui.catalogOpen || ui.shortcutsOpen || ui.downloadOpen || files.open) return;

  if (ctrl && (k === 'z' || k === 'Z' || k === 'y' || k === 'Y')) {
    if (editor.current?.points?.length && (k === 'z' || k === 'Z') && !big) editor.current.points.pop();
    else if (k === 'y' || k === 'Y' || big) editor.redo();
    else editor.undo();
    return done();
  }
  if (ctrl && (k === 'b' || k === 'B')) { ui.build(); return done(); }
  if (ctrl || e.altKey) return;

  if (editor.current) {
    if (k === 'Enter') { finishCurrent(); return done(); }
    if (k === 'Backspace') { editor.current.points?.pop(); return done(); }
  }
  if (k === 'Tab') { editor.view = editor.view === '2d' ? '3d' : '2d'; return done(); }
  if (editor.view === '3d' && keys3d(e)) return;
  if (k === '?') { ui.shortcutsOpen = true; return done(); }

  const m = MODES.find(x => x.key === k);
  if (m) { editor.setMode(m.id); return done(); }
  const t = modeDef(editor.mode).tools.find(x => x.key.toLowerCase() === k.toLowerCase());
  const s = editor.sel;
  // Q/E/F vrider det valda; bokstäverna är annars verktyg.
  if ((k === 'q' || k === 'Q') && (s || editor.mode === 'start')) { rotateSelected(big ? -15 : -1); return done(); }
  if ((k === 'e' || k === 'E') && (s || editor.mode === 'start')) { rotateSelected(big ? 15 : 1); return done(); }
  if ((k === 'f' || k === 'F') && s?.kind === 'placed') { rotateSelected(180); return done(); }
  if (t) {
    if (t.id === 'fri' || t.id === 'nyfordon') ui.catalogOpen = true; else editor.setTool(t.id);
    return done();
  }
  if (k === 'c' || k === 'C') { ui.claudeOpen = !ui.claudeOpen; if (ui.claudeOpen && !claude.status) claude.init(); return done(); }

  const step = big ? 2 : 0.5;
  if (k === 'ArrowLeft') nudge(-step, 0);
  else if (k === 'ArrowRight') nudge(step, 0);
  else if (k === 'ArrowUp') nudge(0, step);
  else if (k === 'ArrowDown') nudge(0, -step);
  else if (k === 'Delete') deleteSelected();          // inte Backspace: den är för lätt att trycka på av misstag
  else return;
  done();
}
