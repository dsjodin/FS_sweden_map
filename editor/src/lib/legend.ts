// Färgerna i kartan och förklaringarna till yttyperna (samma som scripts/drawings.py).
export const AREA: Record<string, string> = {
  'gräs': '#7cc46a', 'åker': '#b98a4e', 'gårdsplan': '#cdbb8e', 'asfaltyta': '#4d5358',
  'skog': '#2e7d32', 'tomt': '#a5d66f', 'gräshöjd': '#d4e157', 'höjd': '#8d6e63', 'åkerholme': '#9ccc65', 'sudda vägar': '#e53935', 'inga träd': '#ff9800',
};
/** Gräsets höjder i spelet (build_map.GRASS_KINDS) med ungefärlig höjd. */
export const GRASS: [string, string][] = [['klippt', 'Klippt, 4 cm (bara marken)'], ['kort', 'Kort, 10–15 cm'],
  ['mellan', 'Mellan, 30 cm'], ['högt', 'Högt, 60 cm'], ['örter', 'Högt med hundkex, vallmo och tistel']];
export const GRASS_TYPES = new Set(['gräs', 'tomt', 'gräshöjd', 'åkerholme']);   // ytor som kan ha en gräshöjd
/** Formerna för höjden inom en yta, och vad en ny yta av typen höjd eller åkerholme får. */
export const TERRAIN: [string, string][] = [['kulle', 'Kulle, högst i mitten'], ['lyft', 'Höj eller sänk hela ytan'],
  ['plan', 'Plana till medelhöjden']];
export const TERRAIN_NEW = { form: 'kulle' as const, meter: 2, kant: 4 };
export const FIELD = '#d9822b', LAND: Record<string, string> = { 'tomt': '#a5d66f', 'gårdsplan': '#cdbb8e' };
export const AREA_HELP: Record<string, string> = {
  'gräs': 'gräs, inga fält eller träd', 'åker': 'nytt fält med eget markområde',
  'gårdsplan': 'grus, inga fält eller träd', 'asfaltyta': 'asfalt, inga fält eller träd',
  'skog': 'skogsmark och träd', 'tomt': 'gräsmatta med grus närmast husen, träden står kvar',
  'gräshöjd': 'bara gräsets höjd i spelet, marken och fälten ändras inte',
  'höjd': 'bara terrängens höjd, marken och fälten ändras inte',
  'åkerholme': 'gräs med en kulle, tar bort fältet under sig (ingen gröda på holmen), träden står kvar',
  'sudda vägar': 'tar bort vägar, blir gräs',
  'inga träd': 'tar bort de automatiska träden, marken ändras inte',
};
/** Vägarnas ytskikt (drawings.ROAD_LAYER) med färgen i kartan. */
export const ROAD: Record<string, string> = {
  'asfaltväg': '#30353a', 'sprucken asfalt': '#5a5f66', 'dammig asfalt': '#7d7a74', 'mörk asfalt': '#1f2224',
  'grusväg': '#e6d3a1', 'fint grus': '#d9b77a', 'jordgrus': '#b9966a', 'grus med gräs': '#bfc48c', 'grus med mossa': '#a3a877',
};
export const VERGE: Record<string, string> = { 'grus': '#cbb98a', 'gräs': '#7cc46a' };
export const SEL = '#ffd400', EDIT = '#1d6fd6', WATER = '#3b8fd9', PROP = '#8e44ad';
export const DRY_DITCH = '#9a8a4e';   // torra diken: ränna med gräs, utan vatten
