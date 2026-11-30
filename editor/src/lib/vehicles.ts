// Startgårdens maskiner (fordon.xml) och ändringarna (fordon_andringar.json, se scripts/fordon.py).
// Grupper (påkopplade redskap, maskiner lastade på en vagn, egna kopplingar) flyttas och vrids ihop.
import type { Data, Vehicle, VehicleEdits } from './types';

export interface VehInfo { name: string; w: number; l: number; guess: boolean; thumb?: string }

export function vehInfo(data: Data, file: string): VehInfo {
  const c = data.vehicleCatalog.find(v => v.file.toLowerCase() === (file || '').toLowerCase());
  return c ? { name: c.name + (c.brand ? ` (${c.brand})` : ''), w: c.width || 3, l: c.length || 6, guess: !c.width, thumb: c.thumb }
           : { name: (file || '').split('/').pop()!.replace('.xml', ''), w: 3, l: 6, guess: true };
}

export function allVehicles(data: Data, VE: VehicleEdits): Vehicle[] {
  return data.vehicles.filter(v => !VE.bort.includes(v.id))
    .concat(VE.nya.map(n => ({ id: n.id, file: n.file, group: n.id, x: n.x, y: n.y, h: null, rot: n.rot, ny: true })));
}

/** Läget efter flytten: R(a) · gammalt + t. */
export function pose(v: Vehicle, VE: VehicleEdits): { x: number; y: number; rot: number } {
  const e = VE.flytt[v.id];
  if (!e) return { x: v.x, y: v.y, rot: v.rot };
  const a = (e.a * Math.PI) / 180;
  return { x: Math.cos(a) * v.x - Math.sin(a) * v.y + e.tx, y: Math.sin(a) * v.x + Math.cos(a) * v.y + e.ty, rot: v.rot + e.a };
}

export function inRect(px: number, py: number, c: { x: number; y: number; rot: number }, info: { w: number; l: number }): boolean {
  const r = (c.rot * Math.PI) / 180, dx = px - c.x, dy = py - c.y;
  const u = dx * Math.cos(r) + dy * Math.sin(r), w = dx * Math.sin(r) - dy * Math.cos(r);
  return Math.abs(u) <= info.w / 2 && Math.abs(w) <= info.l / 2;
}

/** id -> gruppens id. */
export function vehGroups(data: Data, VE: VehicleEdits): Record<string, string> {
  const vs = allVehicles(data, VE), parent: Record<string, string> = Object.fromEntries(vs.map(v => [v.id, v.id]));
  const find = (i: string): string => { while (parent[i] !== i) i = parent[i] = parent[parent[i]]; return i; };
  const join = (a: string, b: string) => { if (a in parent && b in parent) parent[find(a)] = find(b); };
  for (const v of vs) if (v.group !== v.id) join(v.id, v.group);              // påkopplade i sparfilen
  for (const a of vs) for (const b of vs) {                                   // lastade på en annan maskin
    if (a === b || a.h === null || b.h === null || b.h < a.h + 0.3) continue;
    if (VE.lossa.includes(a.id) || VE.lossa.includes(b.id)) continue;
    if (inRect(b.x, b.y, a, vehInfo(data, a.file))) join(b.id, a.id);
  }
  for (const [a, b] of VE.lankar) join(a, b);                                 // egna kopplingar
  return Object.fromEntries(vs.map(v => [v.id, find(v.id)]));
}

export function members(data: Data, VE: VehicleEdits, id: string): Vehicle[] {
  const g = vehGroups(data, VE);
  return allVehicles(data, VE).filter(v => g[v.id] === g[id]);
}

export function moveGroup(data: Data, VE: VehicleEdits, id: string, dx: number, dy: number): void {
  for (const v of members(data, VE, id)) {
    const e = VE.flytt[v.id] || (VE.flytt[v.id] = { a: 0, tx: 0, ty: 0 });
    e.tx += dx; e.ty += dy;
  }
}

export function rotateGroup(data: Data, VE: VehicleEdits, id: string, deg: number): void {
  const self = allVehicles(data, VE).find(v => v.id === id);
  if (!self) return;
  const P = pose(self, VE), r = (deg * Math.PI) / 180;
  for (const v of members(data, VE, id)) {
    const e = VE.flytt[v.id] || (VE.flytt[v.id] = { a: 0, tx: 0, ty: 0 });
    const tx = e.tx - P.x, ty = e.ty - P.y;
    e.tx = Math.cos(r) * tx - Math.sin(r) * ty + P.x; e.ty = Math.sin(r) * tx + Math.cos(r) * ty + P.y;
    e.a = ((e.a + deg + 540) % 360) - 180;
  }
}

/** Shift+klick: koppla ihop med eller isär från den valda gruppen. Returnerar ett fel som text, eller null. */
export function toggleLink(data: Data, VE: VehicleEdits, sel: string, id: string): string | null {
  if (id === sel) return null;
  const g = vehGroups(data, VE);
  if (g[id] === g[sel]) {
    const v = allVehicles(data, VE).find(x => x.id === id)!;
    if (v.group !== v.id || data.vehicles.some(x => x.group === id && x.id !== id))
      return 'Maskinen är påkopplad i sparfilen och kan inte kopplas isär här. Koppla isär den i spelet och importera igen.';
    VE.lankar = VE.lankar.filter(p => !p.includes(id));
    if (!VE.lossa.includes(id)) VE.lossa.push(id);
  } else {
    VE.lossa = VE.lossa.filter(x => x !== id && x !== sel);
    VE.lankar.push([sel, id]);
  }
  return null;
}

export function removeGroup(data: Data, VE: VehicleEdits, id: string): void {
  for (const v of members(data, VE, id)) {
    if (v.ny) VE.nya = VE.nya.filter(n => n.id !== v.id); else VE.bort.push(v.id);
    delete VE.flytt[v.id];
  }
}
