import { describe, expect, it } from 'vitest';
import { rootUrl, route, suggestName } from '../src/lib/kartor.svelte';

describe('kartornas adresser', () => {
  it('väljer vy efter adressen', () => {
    expect(route('/')).toEqual({ view: 'start' });
    expect(route('/k/tysslinge/')).toEqual({ view: 'editor', map: 'tysslinge' });
    expect(route('/k/tysslinge')).toEqual({ view: 'editor', map: 'tysslinge' });
    expect(route('/k/vreta_2/forbered')).toEqual({ view: 'forbered', map: 'vreta_2' });
    expect(route('/proxy/k/x/forbered/')).toEqual({ view: 'forbered', map: 'x' });
    expect(route('/k/Ogiltig/')).toEqual({ view: 'start' });
  });
  it('hittar serverns rot', () => {
    expect(rootUrl('/k/tysslinge/')).toBe('/');
    expect(rootUrl('/k/tysslinge/forbered')).toBe('/');
    expect(rootUrl('/fs/k/x/')).toBe('/fs/');
    expect(rootUrl('/')).toBe('/');
    expect(rootUrl('/fs/index.html')).toBe('/fs/');
  });
  it('föreslår namn som servern', () => {
    expect(suggestName('Vreta kloster')).toBe('vreta_kloster');
    expect(suggestName('Åsbro – Östra Ål')).toBe('asbro_ostra_al');
    expect(suggestName('  ')).toBe('');
  });
});
