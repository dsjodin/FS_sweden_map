// Färgerna i kartan och förklaringarna till yttyperna (samma som scripts/drawings.py).
export const AREA: Record<string, string> = {
  'gräs': '#7cc46a', 'åker': '#b98a4e', 'gårdsplan': '#cdbb8e', 'asfaltyta': '#4d5358',
  'skog': '#2e7d32', 'tomt': '#a5d66f', 'sudda vägar': '#e53935', 'inga träd': '#ff9800',
};
export const FIELD = '#d9822b', LAND: Record<string, string> = { 'tomt': '#a5d66f', 'gårdsplan': '#cdbb8e' };
export const AREA_HELP: Record<string, string> = {
  'gräs': 'gräs, inga fält eller träd', 'åker': 'nytt fält med eget markområde',
  'gårdsplan': 'grus, inga fält eller träd', 'asfaltyta': 'asfalt, inga fält eller träd',
  'skog': 'skogsmark och träd', 'tomt': 'gräsmatta med grus närmast husen, träden står kvar',
  'sudda vägar': 'tar bort vägar, blir gräs',
  'inga träd': 'tar bort de automatiska träden, marken ändras inte',
};
export const ROAD: Record<string, string> = { 'grusväg': '#e6d3a1', 'asfaltväg': '#30353a' };
export const VERGE: Record<string, string> = { 'grus': '#cbb98a', 'gräs': '#7cc46a' };
export const SEL = '#ffd400', EDIT = '#1d6fd6', WATER = '#3b8fd9', PROP = '#8e44ad';
