// Två vägar eller vattendrag som slås ihop (src/lib/geo.ts joinLines).
import { describe, expect, it } from 'vitest';
import { joinLines } from '../src/lib/geo';

describe('joinLines', () => {
  it('fogar ihop i rätt ordning och tar bort den dubbla punkten', () => {
    const r = joinLines([[0, 0], [10, 0]], [[10, 0], [20, 0]]);
    expect(r.pts).toEqual([[0, 0], [10, 0], [20, 0]]);
    expect(r.gap).toBe(0);
  });
  it('vänder den andra linjen', () => {
    expect(joinLines([[0, 0], [10, 0]], [[20, 0], [10, 0]]).pts).toEqual([[0, 0], [10, 0], [20, 0]]);
  });
  it('lägger den andra linjen först när den slutar vid den förstas början', () => {
    expect(joinLines([[10, 0], [20, 0]], [[0, 0], [10, 0]]).pts).toEqual([[0, 0], [10, 0], [20, 0]]);
  });
  it('vänder den första när båda börjar på samma ställe', () => {
    expect(joinLines([[10, 0], [0, 0]], [[10, 0], [20, 0]]).pts).toEqual([[0, 0], [10, 0], [20, 0]]);
  });
  it('fyller ett glapp med en rak bit', () => {
    const r = joinLines([[0, 0], [10, 0]], [[13, 4], [20, 4]]);
    expect(r.pts).toEqual([[0, 0], [10, 0], [13, 4], [20, 4]]);
    expect(r.gap).toBe(5);
  });
});
