// Geometrin i editorn ska räkna exakt som bygget i Python (scripts/drawings.py).
import { execFileSync } from 'node:child_process';
import { describe, expect, it } from 'vitest';
import { corners, curve, fit, inside, mulberry32, startRot, treesOf, treeTurn } from '../src/lib/geo';
import type { Drawing, TreeType } from '../src/lib/types';

const ROOT = new URL('../../', import.meta.url).pathname;
function python(code: string, input: unknown): any {
  const out = execFileSync('python3', ['-c', `import json, sys; sys.path.insert(0, ${JSON.stringify(ROOT + 'scripts')})\n${code}`],
                           { input: JSON.stringify(input) }).toString();
  return JSON.parse(out);
}

describe('samma som Python', () => {
  it('mulberry32', () => {
    const r = mulberry32(42), js = [r(), r(), r(), r()];
    const py = python('import drawings as d\nr = d.mulberry32(42)\nprint(json.dumps([r() for _ in range(4)]))', null);
    js.forEach((v, i) => expect(v).toBeCloseTo(py[i], 12));
  });

  it('treeTurn = fs25_objects.tree_turn', () => {
    const pts: [number, number][] = [[0, 0], [12.3, -45.6], [-1500.2, 987.1], [-0.1, -0.1], [2047.9, -2047.9]];
    const py = python('import fs25_objects as o\nprint(json.dumps([o.tree_turn(x, y) for x, y in json.loads(sys.stdin.read())]))', pts);
    pts.forEach(([x, y], i) => expect(treeTurn(x, y)).toBeCloseTo(py[i], 6));
  });

  it('curve = drawings.spline', () => {
    const pts: [number, number][] = [[0, 0], [40, 10], [60, 60], [20, 90]];
    const js = curve(pts, 0.6);
    const py = python('import drawings as d\na = json.loads(sys.stdin.read())\nprint(json.dumps(d.spline(a, 0.6)))', pts);
    expect(js.length).toBe(py.length);
    js.forEach((p, i) => { expect(p[0]).toBeCloseTo(py[i][0], 9); expect(p[1]).toBeCloseTo(py[i][1], 9); });
  });

  it('treesOf = drawings.planted', () => {
    const types: TreeType[] = python('import drawings as d\nprint(json.dumps(d.tree_types()))', null);
    const rows: Drawing[] = [
      { kind: 'trädrad', type: 'oak_stage04', art: 'oak', avstand: 9, sidor: 2, forskjutning: 4, jitter: 0.3, seed: 7, points: [[0, 0], [80, 20], [150, -10]] },
      { kind: 'plantering', type: 'spruce_var01_stage02', art: 'spruce', avstand: 5, kant: 1, jitter: 0.5, blandad: true, seed: 11,
        points: [[0, 0], [60, 0], [70, 50], [-5, 45]] },
    ];
    const py = python('import drawings as d\nrows = json.loads(sys.stdin.read())\nt = d.tree_types()\nprint(json.dumps([d.planted(r, t) for r in rows]))', rows);
    rows.forEach((r, k) => {
      const js = treesOf(r, types);
      expect(js.length).toBe(py[k].length);
      js.forEach((t, i) => {
        expect(Math.abs(t[0] - py[k][i][0])).toBeLessThan(0.01);
        expect(Math.abs(t[1] - py[k][i][1])).toBeLessThan(0.01);
        expect(t[2]).toBe(py[k][i][2]);
      });
    });
  });
});

describe('editorns geometri', () => {
  it('inside och corners', () => {
    expect(inside([5, 5], [[0, 0], [10, 0], [10, 10], [0, 10]])).toBe(true);
    expect(inside([15, 5], [[0, 0], [10, 0], [10, 10], [0, 10]])).toBe(false);
    const c = corners({ x: 0, y: 0, w: 10, l: 20, rot: 0 });
    expect(c.map(p => p.map(v => Math.round(v)))).toEqual([[5, -10], [5, 10], [-5, 10], [-5, -10]]);
  });

  it('fit och startRot', () => {
    const b = { id: 1, type: '', purpose: '', main: false, area: 200, poly: [], cx: 0, cy: 0, length: 20, width: 10, angle: 30 };
    expect(fit(b, { path: '', mod: '', name: '', file: '', width: 10, length: 20 })).toBe(0);
    expect(startRot(b, { width: 10, length: 20 })).toBe(120);
  });
});
