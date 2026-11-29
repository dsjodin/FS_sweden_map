// Anropen till byggeditor.py. Servern är densamma som för den gamla editorn.
import type { BridgeSettings, ClaudeStatus, Data, Drawing, Kanter, Placed, PreviewMeta, Start, TextureInfo, VehicleEdits } from './types';

async function json<T>(r: Response): Promise<T> {
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error((body as { error?: string }).error || `${r.status} ${r.statusText}`);
  return body as T;
}
const post = (path: string, body: unknown) => fetch(path, { method: 'POST', body: JSON.stringify(body) });

export const api = {
  data: () => fetch('api/data').then(r => json<Data>(r)),
  savePlaced: (p: Placed[]) => post('api/save', p),
  saveDrawings: (d: Drawing[]) => post('api/drawings', d),
  saveStart: (s: Start) => post('api/start', s),
  saveVehicles: (v: VehicleEdits) => post('api/vehicles', v),
  saveDoors: (d: Record<string, number>) => post('api/doors', d),
  saveKanter: (k: Kanter) => post('api/kanter', k),
  saveBroar: (b: BridgeSettings[]) => post('api/broar', b),
  geomStroke: (body: { points: number[][]; radius: number; erase: boolean; with: number[][][]; simplify: number }) =>
    post('api/geom', { op: 'stroke', ...body }).then(r => json<{ polygons: [number, number][][] }>(r)),
  preview: (drawings: Drawing[], kanter: Kanter, broar: BridgeSettings[]) =>
    post('api/preview', { drawings, kanter, broar }).then(r => json<PreviewMeta>(r)),
  textures: () => fetch('api/texturer').then(r => json<TextureInfo>(r)),
  buildStart: () => post('api/build', {}),
  buildStatus: () => fetch('api/build').then(r => json<{ running: boolean; log: string }>(r)),
  claudeStatus: () => fetch('api/claude').then(r => json<ClaudeStatus>(r)),
  claude: (path: string, body: unknown) => post(path, body).then(r => json<any>(r)),
};
