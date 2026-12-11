// Staketen och dekorationerna ska läggas ut likadant i editorn som i bygget (scripts/detaljer.py).
import { execFileSync } from 'node:child_process';
import { describe, expect, it } from 'vitest';
import { decorationCorners, layout } from '../src/lib/detaljer';
import type { Drawing } from '../src/lib/types';

const ROOT = new URL('../../', import.meta.url).pathname;
function python(code: string, input: unknown): any {
  const out = execFileSync('python3', ['-c', `import json, sys; sys.path.insert(0, ${JSON.stringify(ROOT + 'scripts')})\n${code}`],
                           { input: JSON.stringify(input) }).toString();
  return JSON.parse(out);
}

const SEKTION = { fil: '$moddir$FS25_Staket/staket.xml', nod: '0>1', matt: [3, 1.2, 0.1], mitt: [1.5, 0.6, 0] } as const;
const STOLPE = { fil: '$moddir$FS25_Staket/staket.xml', nod: '0>0', matt: [0.15, 1.4, 0.15], mitt: [0.02, 0.7, -0.01] } as const;
const DRAWINGS: Drawing[] = [
  { kind: 'staket', modell: { ...SEKTION, matt: [...SEKTION.matt], mitt: [...SEKTION.mitt] },
    stolpe: { ...STOLPE, matt: [...STOLPE.matt], mitt: [...STOLPE.mitt] },
    points: [[0, 0], [10, 0], [14.5, 7.25], [-3, 20]], luta: true, vridning: 180, lyft: 0.1 },
  { kind: 'staket', modell: { fil: 'x.i3d', matt: [0.1, 1, 2.4], mitt: [0, 0.5, 1.2] }, points: [[5, 5], [5, -12.6]],
    avstand: 3, strack: false, skala: [1, 1.5, 1.2] },
  { kind: 'staket', modell: { fil: 'utan_matt.xml' }, points: [[0, 0], [7.5, 0]] },
  { kind: 'dekoration', modell: { fil: '$data/placeables/flagga.xml', matt: [1, 8, 1] }, points: [[3, -4]], vridning: 30, skala: [2, 2, 2] },
];

describe('samma som Python', () => {
  it('layout = detaljer.layout', () => {
    const py = python('import detaljer as d\nprint(json.dumps([d.layout(x) for x in json.loads(sys.stdin.read())]))', DRAWINGS);
    DRAWINGS.forEach((d, k) => {
      const js = layout(d);
      expect(js.length).toBe(py[k].length);
      js.forEach((a, i) => {
        const b = py[k][i];
        expect(a.ref).toBe(b.ref);
        for (const key of ['x', 'y', 'rot', 'alfa', 'lyft'] as const) expect(a[key]).toBeCloseTo(b[key], 2);
        a.skala.forEach((v, j) => expect(v).toBeCloseTo(b.skala[j], 3));
        a.mitt.forEach((v, j) => expect(v).toBeCloseTo(b.mitt[j], 3));
        if (b.ends === null) expect(a.ends).toBeNull();
        else a.ends!.flat().forEach((v, j) => expect(v).toBeCloseTo(b.ends.flat()[j], 2));
      });
    });
  });
});

describe('dekorationens fotavtryck', () => {
  it('följer vridning, skala och modellens mitt', () => {
    const c = decorationCorners({ kind: 'dekoration', modell: { fil: 'a', matt: [2, 1, 4], mitt: [1, 0, 0] }, points: [[0, 0]], vridning: 90 })!;
    const cx = c.reduce((s, p) => s + p[0], 0) / 4, cy = c.reduce((s, p) => s + p[1], 0) / 4;
    expect(cx).toBeCloseTo(0, 6); expect(cy).toBeCloseTo(1, 6);             // modellens +x pekar norrut efter 90°
  });
});
