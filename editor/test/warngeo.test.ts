// Varningsgeometrin (src/lib/warngeo.ts): vägar, vatten, kartans kant och byggnader ovanpå varandra.
import { describe, expect, it } from 'vitest';
import { bboxOf, corners } from '../src/lib/geo';
import type { Pt } from '../src/lib/types';
import { area, crosses, polysMeet, problems, segmentsOf, shrunk, type Other, type Rect } from '../src/lib/warngeo';

const road = segmentsOf([[-100, 0], [100, 0]], 2.5, 'på väg (småväg)');
const lake = [area([[-20, 50], [20, 50], [20, 90], [-20, 90]])];
const barn = (x: number, y: number, rot = 0): Rect => ({ x, y, w: 12, l: 24, rot });

describe('varningar', () => {
  it('korsande sträckor', () => {
    expect(crosses([0, 0], [10, 10], [0, 10], [10, 0])).toBe(true);
    expect(crosses([0, 0], [10, 0], [0, 5], [10, 5])).toBe(false);
  });
  it('byggnad på vägen, bredvid vägen och strax utanför vägkanten', () => {
    expect(problems(barn(0, 0), 500, road, [])).toEqual(['på väg (småväg)']);
    expect(problems(barn(0, 40), 500, road, [])).toEqual([]);
    // 24 m lång, vriden 0: kortsidan 12 m i x, långsidan 24 m i y. Mitten 15 m norr om vägen: 3 m kvar till vägkanten (2,5 m).
    expect(problems(barn(0, 15), 500, road, [])).toEqual([]);
    expect(problems(barn(0, 14), 500, road, [])).toEqual(['på väg (småväg)']);
  });
  it('sudda vägar tar bort vägen där ytan ligger', () => {
    const cleared = segmentsOf([[-100, 0], [-10, 0], [10, 0], [100, 0]], 2.5, 'väg', [[[-15, -15], [15, -15], [15, 15], [-15, 15]]]);
    expect(problems(barn(0, 0), 500, cleared, [])).toEqual([]);
  });
  it('i vatten och utanför kartan', () => {
    expect(problems(barn(0, 70), 500, [], lake)).toEqual(['i vatten']);
    expect(problems(barn(495, 200), 500, [], [])).toEqual(['utanför kartan']);
  });
  it('ovanpå en annan byggnad, men inte vägg i vägg', () => {
    const other = (r: Rect, name: string): Other => { const poly = shrunk(r); return { name, poly, box: bboxOf(poly), key: name }; };
    const a = barn(0, 40), b = barn(5, 45), c = barn(12, 40);     // c står vägg i vägg med a (12 m bred)
    expect(problems(a, 500, [], [], [other(b, 'B')])).toEqual(['ovanpå B']);
    expect(problems(a, 500, [], [], [other(c, 'C')])).toEqual([]);
    expect(problems(a, 500, [], [], [other(a, 'A')], 'A')).toEqual([]);   // inte mot sig själv
  });
  it('polygoner som möts', () => {
    const sq = (x: number): Pt[] => corners({ x, y: 0, w: 10, l: 10, rot: 0 });
    expect(polysMeet(sq(0), sq(5))).toBe(true);
    expect(polysMeet(sq(0), sq(20))).toBe(false);
  });
});
