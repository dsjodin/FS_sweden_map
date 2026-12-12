// Lägena och deras verktyg, med ikon, namn och kortkommando. Verktygsfältet, kortkommandona och
// hjälpen läser härifrån.
import type { Component } from 'svelte';
import Box from '@lucide/svelte/icons/box';
import Brush from '@lucide/svelte/icons/brush';
import Eraser from '@lucide/svelte/icons/eraser';
import Fence from '@lucide/svelte/icons/fence';
import Flag from '@lucide/svelte/icons/flag';
import House from '@lucide/svelte/icons/house';
import Lasso from '@lucide/svelte/icons/lasso';
import MapPin from '@lucide/svelte/icons/map-pin';
import MousePointer2 from '@lucide/svelte/icons/mouse-pointer-2';
import PaintBucket from '@lucide/svelte/icons/paint-bucket';
import PenTool from '@lucide/svelte/icons/pen-tool';
import Plus from '@lucide/svelte/icons/plus';
import Armchair from '@lucide/svelte/icons/armchair';
import Route from '@lucide/svelte/icons/route';
import Tractor from '@lucide/svelte/icons/tractor';
import TreeDeciduous from '@lucide/svelte/icons/tree-deciduous';
import TreePine from '@lucide/svelte/icons/tree-pine';
import Trees from '@lucide/svelte/icons/trees';
import Waves from '@lucide/svelte/icons/waves';
import Merge from '@lucide/svelte/icons/merge';
import Scissors from '@lucide/svelte/icons/scissors';
import Warehouse from '@lucide/svelte/icons/warehouse';
import Wheat from '@lucide/svelte/icons/wheat';
import Mountain from '@lucide/svelte/icons/mountain';
import Stamp from '@lucide/svelte/icons/stamp';
import CloudSun from '@lucide/svelte/icons/cloud-sun';
import type { Mode } from './state.svelte';

export interface ToolDef { id: string; label: string; key: string; icon: Component<any>; help: string }
export interface ModeDef { id: Mode; label: string; key: string; icon: Component<any>; tools: ToolDef[] }

const select = (help: string): ToolDef => ({ id: 'valj', label: 'Välj', key: 'V', icon: MousePointer2, help });

export const MODES: ModeDef[] = [
  { id: 'bygg', label: 'Byggnader', key: '1', icon: House, tools: [
    select('Klicka på en röd kontur för att välja byggnad till den. Dra en placerad byggnad för att flytta den.'),
    { id: 'lasso', label: 'Fyll område', key: 'L', icon: Lasso,
      help: 'Rita en slinga runt konturerna. Varje kontur utan byggnad får den byggnad i katalogen som passar bäst.' },
    { id: 'fri', label: 'Placera fritt', key: 'P', icon: Plus, help: 'Välj en byggnad i katalogen och klicka i kartan.' },
  ] },
  { id: 'mala', label: 'Mark', key: '2', icon: PaintBucket, tools: [
    select('Klicka på en yta för att välja den. Dra hörnen för att ändra formen.'),
    { id: 'yta', label: 'Rita yta', key: 'A', icon: PenTool,
      help: 'Klicka punkt för punkt. Dubbelklicka eller Enter avslutar, Backspace tar bort senaste punkten, Esc avbryter.' },
    { id: 'pensel', label: 'Pensel', key: 'B', icon: Brush,
      help: 'Måla med musen: draget slås ihop med ytor av samma typ. Håll Shift när du börjar för att sudda.' },
    { id: 'hojdpensel', label: 'Höjdpensel', key: 'H', icon: Mountain,
      help: 'Dra med musen för att höja marken längs draget, håll Shift när du börjar för att sänka. Bredd och höjd ställs in till höger.' },
    { id: 'hojdklon', label: 'Klonpensel', key: 'K', icon: Stamp,
      help: 'Alt+klicka där höjden ska kopieras ifrån, dra sedan där den ska hamna. Källan följer draget på samma avstånd.' },
  ] },
  { id: 'vag', label: 'Vägar och vatten', key: '3', icon: Route, tools: [
    select('Klicka på en väg eller ett vatten. Dra punkterna, dra en liten punkt för att lägga till, högerklicka för att ta bort.'),
    { id: 'väg', label: 'Rita väg', key: 'R', icon: Route,
      help: 'Klicka punkt för punkt, dubbelklicka eller Enter avslutar. Ändarna fäster mot andra vägar inom 3 m.' },
    { id: 'vatten', label: 'Rita vatten', key: 'W', icon: Waves, help: 'Klicka punkt för punkt, dubbelklicka eller Enter avslutar.' },
    { id: 'ihopvag', label: 'Slå ihop', key: 'J', icon: Merge,
      help: 'Klicka på en väg eller ett vattendrag, sedan på den som ska fogas till. Närmaste ändar fogas ihop, ett glapp blir en rak bit.' },
  ] },
  { id: 'trad', label: 'Träd', key: '4', icon: TreePine, tools: [
    select('Klicka på ett träd, en trädrad eller en plantering. Dra ett träd från bygget för att flytta det.'),
    { id: 'träd', label: 'Sätt ut träd', key: 'T', icon: TreeDeciduous, help: 'Klicka i kartan för att sätta ett träd av vald art.' },
    { id: 'trädrad', label: 'Trädrad', key: 'R', icon: Trees, help: 'En linje med träd (en allé har träd på båda sidor). Dubbelklicka avslutar.' },
    { id: 'plantering', label: 'Plantering', key: 'P', icon: Box, help: 'En yta som fylls med träd. Dubbelklicka avslutar.' },
    { id: 'tabort', label: 'Ta bort träd', key: 'X', icon: Eraser, help: 'Klicka på träd från bygget som ska bort.' },
  ] },
  { id: 'start', label: 'Start', key: '5', icon: Flag, tools: [
    select('Dra gårdsplanen för att flytta den, Q/E vrider. Klicka på fält för att välja startfält.'),
    { id: 'gard', label: 'Placera gården', key: 'G', icon: MapPin, help: 'Klicka i kartan där gårdsplanen ska ligga.' },
    { id: 'mottagning', label: 'Spannmålsmottagning', key: 'M', icon: Warehouse,
      help: 'Klicka i kartan där spannmålsmottagningen ska stå. Dra den lila rutan för att flytta den, Q/E vrider.' },
  ] },
  { id: 'fordon', label: 'Maskiner', key: '6', icon: Tractor, tools: [
    select('Dra en maskin för att flytta den med det som hör ihop med den. Shift+klick kopplar ihop eller isär.'),
    { id: 'nyfordon', label: 'Lägg till', key: 'N', icon: Plus, help: 'Välj en maskin i katalogen och klicka i kartan.' },
  ] },
  { id: 'falt', label: 'Fält', key: '7', icon: Wheat, tools: [
    select('Klicka på ett fält för att välja det och byta gröda, eller på en delning eller sammanslagning för att ta bort den.'),
    { id: 'dela', label: 'Dela fält', key: 'D', icon: Scissors,
      help: 'Klicka punkt för punkt tvärs över fältet, dubbelklicka eller Enter avslutar. Längs linjen blir det en ren på 3 m.' },
    { id: 'ihop', label: 'Slå ihop', key: 'H', icon: Merge,
      help: 'Välj ett fält, klicka sedan på grannfältet. De måste ligga intill varandra, utan väg eller dike emellan.' },
  ] },
  { id: 'detalj', label: 'Detaljer', key: '8', icon: Fence, tools: [
    select('Klicka på ett staket eller en dekoration. Dra en dekoration för att flytta den, dra staketets punkter för att ändra linjen.'),
    { id: 'staket', label: 'Staket', key: 'S', icon: Fence,
      help: 'Välj sektionen i katalogen och klicka punkt för punkt längs staketet. Dubbelklicka eller Enter avslutar.' },
    { id: 'dekoration', label: 'Dekoration', key: 'D', icon: Armchair,
      help: 'Välj modellen i katalogen och klicka i kartan, en gång för varje. Esc slutar.' },
  ] },
  { id: 'klimat', label: 'Klimat', key: '9', icon: CloudSun, tools: [] },
];

export const modeDef = (m: Mode) => MODES.find(x => x.id === m)!;
export const toolDef = (m: Mode, t: string) => modeDef(m).tools.find(x => x.id === t);

