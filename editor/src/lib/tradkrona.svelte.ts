// Fri höjd under trädkronan (scripts/tradkrona.py): ett träd, en trädrad eller en plantering med "fri_hojd" blir
// prydnadsträd med lyft krona och bara stammen som kollision. Höjden till lägsta gren per trädstorlek mäts av servern
// (/api/tradkrona) och visas i trädpanelen och i varningarna.
import { editor } from './state.svelte';
import type { Drawing } from './types';

export const ALLE = 4.5;                        // m, vanlig fri höjd i en allé (tradkrona.ALLE)
export const MIN_FRI = 2, MAX_FRI = 8, STEG = 0.5;

/** Den fria höjden avrundad som bygget gör det (tradkrona.round_free), eller null (spelets eget träd). */
export function roundFree(v: number | null | undefined): number | null {
  if (v === null || v === undefined || !Number.isFinite(+v) || +v <= 0) return null;
  return Math.min(Math.max(Math.round(+v / STEG) * STEG, MIN_FRI), MAX_FRI);
}

export const freeOf = (d: Drawing) => roundFree(d.fri_hojd);

/** 3D-vyns nyckel för trädets modell: storleken, och med fri höjd "@4.5" (scene3d.ts gör frågan av den). */
export const treeKey = (stage: string, fri: number | null) => (fri ? `${stage}@${fri}` : stage);

const measured = $state<Record<string, number | null>>({});   // null: går inte att mäta (spelets filer saknas)
const asked = new Set<string>();

async function ask(stage: string) {
  try {
    const r = await (await fetch('api/tradkrona?stage=' + encodeURIComponent(stage))).json();
    measured[stage] = r.ok ? r.gren : null;
  } catch {
    measured[stage] = null;
  }
}

/** Höjden till lägsta gren för en trädstorlek: ett tal, null om den inte går att mäta, undefined medan servern
 *  mäter (frågan skickas första gången). */
export function branchHeight(stage: string): number | null | undefined {
  const known = editor.data?.treeTypes.find(t => t.stage === stage)?.gren;
  if (known !== undefined) return known;
  if (stage in measured) return measured[stage];
  if (!asked.has(stage)) { asked.add(stage); setTimeout(() => ask(stage)); }    // inte mitt i en uträkning
  return undefined;
}

/** Ändras när en ny mätning har kommit (för varningarnas cache). */
export const measuredKey = () => JSON.stringify(measured);
