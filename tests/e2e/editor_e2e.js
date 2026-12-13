// Webbläsartest av byggeditorn mot testservern (tests/e2e/mockserver.py). Kör:
//   python tests/e2e/mockserver.py 8790 &
//   node tests/e2e/editor_e2e.js [http://127.0.0.1:8790] [mapp för skärmbilder]
// Playwright behövs (npm i -g playwright eller i editor/). Testet ritar, väljer, drar, ändrar
// egenskaper, ångrar, och gör samma sak i 3D-vyn, och kontrollerar det som sparas. Sist startsidan, Ny karta,
// guiden, kartväljaren och borttagningen.
const { chromium } = require('playwright');
const URL = process.argv[2] || 'http://127.0.0.1:8790';
const OUT = process.argv[3] || '.';
let failed = 0;
const ok = (cond, what) => { console.log((cond ? 'ok   ' : 'FEL  ') + what); if (!cond) failed++; };
const sleep = ms => new Promise(r => setTimeout(r, ms));

(async () => {
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 1440, height: 900 } });
  const errs = [];
  p.on('pageerror', e => errs.push(e.message));
  p.on('console', m => { if (m.type() === 'error' && !/Failed to load resource/.test(m.text())) errs.push(m.text()); });
  await p.goto(URL + '/k/test/');
  await p.waitForSelector('.bar');
  await p.waitForFunction(() => window.byggeditor?.ui.preview);              // förhandsvisningen är klar
  const E = (f, a) => p.evaluate(f, a);
  const saved = async () => (await (await p.request.get(URL + '/k/test/api/saved')).json());
  // Vänta tills det som sparats uppfyller villkoret (sparandet sker 350 ms efter ändringen, och med
  // 3D-vyn i en mjukvarurenderad webbläsare kan det dröja flera sekunder).
  const until = async (cond, ms = 10000) => {
    for (const t0 = Date.now(); Date.now() - t0 < ms; await sleep(200)) { const s = await saved(); try { if (cond(s)) return true; } catch { } }
    return false;
  };
  const at = async pt => E(pt => window.byggeditor.toScreen(pt), pt);
  const click = async pt => { const [x, y] = await at(pt); await p.mouse.click(x, y); await p.waitForTimeout(90); };
  const drag = async (a, z) => {
    const [x0, y0] = await at(a), [x1, y1] = await at(z);
    await p.mouse.move(x0, y0); await p.mouse.down();
    for (let i = 1; i <= 8; i++) await p.mouse.move(x0 + (x1 - x0) * i / 8, y0 + (y1 - y0) * i / 8);
    await p.mouse.up(); await p.waitForTimeout(150);
  };
  const shot = name => p.screenshot({ path: `${OUT}/${name}.png` });
  await p.request.post(URL + '/api/reset');
  await E(() => window.byggeditor.setView([20, 20], 1));

  // --- Mark: rita en yta, ångra och gör om
  const D = s => s['/api/drawings'], P = s => s['/api/save'];
  await p.keyboard.press('2'); await p.keyboard.press('a');
  for (const q of [[-60, 60], [-20, 60], [-20, 100], [-60, 100]]) await click(q);
  await p.keyboard.press('Enter');
  ok(await until(s => D(s).length === 1 && D(s)[0].kind === 'yta'), 'Mark: ytan sparas');
  await p.keyboard.press('Control+z');
  ok(await until(s => D(s).length === 0), 'Mark: ångra tar bort ytan');
  await p.keyboard.press('Control+y');
  ok(await until(s => D(s).length === 1), 'Mark: gör om lägger tillbaka den');
  await click([-40, 80]);
  const hojd = p.locator('aside .row', { hasText: 'Höjden' }).locator('select');
  await hojd.selectOption('kulle');
  ok(await until(s => D(s)[0].terrang?.form === 'kulle' && D(s)[0].terrang.meter === 2), 'Mark: ytan får höjd (kulle)');
  const meter = p.locator('aside >> text=Höjd i mitten').locator('..').locator('input');
  await meter.fill('3.5'); await meter.press('Enter');
  ok(await until(s => D(s)[0].terrang?.meter === 3.5), 'Mark: kullens höjd sparas');
  await hojd.selectOption('');
  ok(await until(s => !D(s)[0].terrang), 'Mark: höjden tas bort');
  await p.keyboard.press('Escape');
  await shot('2d-mark');

  // --- Mark: ta över ett fält från bygget och dra ett hörn, ändra en kant
  await click([-150, -150]);
  ok(await p.isVisible('text=Fält från bygget'), 'Fält: fältet från bygget väljs');
  await p.click('text=Ta över och ändra konturen');
  ok(await until(s => D(s).some(d => d.ersatter === 'skifte:a' && d.type === 'åker' && d.grodkod === 4 && d.block === 'A1')),
     'Fält: övertaget med gröda och block');
  await drag([-100, -100], [-80, -90]);
  ok(await until(s => D(s).some(d => d.ersatter === 'skifte:a' && d.points.some(q => Math.abs(q[0] + 80) < 1.5 && Math.abs(q[1] + 90) < 1.5))),
     'Fält: hörnet går att dra');
  await click([60, 40]);
  ok(await p.isVisible('text=Tomt från datan'), 'Tomt: tomten från datan väljs');
  await p.click('text=Ta över och ändra');
  ok(await until(s => D(s).some(d => d.ersatter === 'tomt1' && d.type === 'tomt')), 'Tomt: övertagen');
  await E(() => window.byggeditor.setView([-250, 0], 2));
  await click([-250, 0]);                                                   // ett annat fält: dra hörnet direkt
  await drag([-300, -30], [-310, -40]);
  ok(await until(s => D(s).some(d => d.ersatter === 'skifte:b' && d.points.some(q => Math.abs(q[0] + 310) < 1.5 && Math.abs(q[1] + 40) < 1.5))),
     'Fält: hörnet dras direkt, utan att ta över först');
  await drag([-200, 10], [-190, 10]);                                       // var som helst på en kant: en ny punkt
  ok(await until(s => D(s).find(d => d.ersatter === 'skifte:b')?.points.length === 5), 'Fält: ny punkt var som helst på kanten');
  await E(() => window.byggeditor.setView([20, 20], 1));
  const k = p.locator('aside >> text=Gräs mellan väg och åker').locator('..').locator('input');
  await k.fill('5'); await k.press('Enter');
  ok(await until(s => s['/api/kanter']?.vagkant === 5), 'Kanter: sparas');
  await shot('2d-falt');
  for (let i = 0; i < 15 && await E(() => { const e = window.byggeditor.editor; return e.drawings.length > 1 || e.kanter.vagkant !== 0; }); i++)
    await p.keyboard.press('Control+z');                                     // ändringar inom en sekund kan vara ett steg
  ok(await until(s => D(s).length === 1 && s['/api/kanter'].vagkant === 0), 'Fält, tomt och kanter: ångra');

  // --- Vägar: rita en väg, ändra bredden i egenskapspanelen, dra en punkt
  await p.keyboard.press('3'); await p.keyboard.press('r');
  for (const q of [[30, 120], [60, 140], [90, 120]]) await click(q);
  await p.keyboard.press('Enter'); await p.waitForTimeout(300);
  ok(await p.isVisible('text=Vald väg'), 'Vägar: den nya vägen är vald');
  const w = p.locator('aside >> text=Bredd').locator('..').locator('input').first();
  await w.fill('6'); await w.press('Enter');
  ok(await until(s => D(s).some(d => d.kind === 'väg' && d.width === 6)), 'Vägar: bredden 6 m sparas');
  await drag([60, 140], [60, 160]);
  ok(await until(s => D(s).some(d => d.kind === 'väg' && Math.abs(d.points[1][1] - 160) < 1.5)), 'Vägar: punkten går att dra');
  await shot('2d-vag');

  // --- Broar: korsningen mellan vägen och bäcken
  const br = await E(() => (window.byggeditor.ui.preview.broar || []).map(b => [b.x, b.y, b.typ]));
  ok(br.length >= 1 && br[0][2] === 'bro', `Broar: korsningen får en bro (${JSON.stringify(br)})`);
  if (br.length) {
    await E(p => window.byggeditor.setView(p, 2), [br[0][0], br[0][1]]);
    await click([br[0][0], br[0][1]]);
    ok(await p.isVisible('text=Korsning med'), 'Broar: bron väljs med klick');
    await p.locator('aside select').first().selectOption('tra');
    ok(await until(s => (s['/api/broar'] || []).some(b => b.variant === 'tra')), 'Broar: varianten trä sparas');
    await p.click('text=Trumma');
    ok(await until(s => s['/api/broar'].some(b => b.typ === 'trumma')), 'Broar: trumma sparas');
    await p.waitForFunction(() => (window.byggeditor.ui.preview.broar || [])[0]?.typ === 'trumma', null, { timeout: 10000 });
    ok(true, 'Broar: förhandsvisningen räknar om med trumman');
    await p.waitForFunction(() => window.byggeditor.ui.preview.broar[0].mesh[0]?.[0] === 'betong', null, { timeout: 10000 });
    ok(true, 'Broar: trumman får ett betongrör');
    await p.locator('aside .grid', { hasText: 'Röret' }).locator('select').selectOption('plat');
    const dia = p.locator('aside >> text=Diameter').locator('..').locator('input');
    await dia.fill('1.4'); await dia.press('Enter');
    ok(await until(s => s['/api/broar'].some(b => b.variant === 'plat' && b.diameter === 1.4)), 'Broar: plåtrör och diameter sparas');
    await p.waitForFunction(() => window.byggeditor.ui.preview.broar[0].mesh[0]?.[0] === 'plat', null, { timeout: 10000 });
    ok(true, 'Broar: förhandsvisningen visar plåtröret');
    await shot('2d-trumma');
    for (let i = 0; i < 8 && await E(() => window.byggeditor.editor.broar.some(b => b.typ || b.variant || b.diameter)); i++)
      await p.keyboard.press('Control+z');                                   // ändringar inom en sekund är ett steg
    ok(await until(s => !s['/api/broar'].some(b => b.typ === 'trumma' || b.variant === 'tra')), 'Broar: ångra');
    await shot('2d-bro');
    await E(() => window.byggeditor.setView([20, 20], 1));
  }

  // --- Torrt dike: ett ritat dike utan vatten, som går att ändra tillbaka
  const Dw = s => D(s).filter(d => d.kind === 'vatten' && d.type === 'dike');
  await p.keyboard.press('3'); await p.keyboard.press('w');
  await p.locator('aside section', { hasText: 'Nytt vatten' }).locator('select').selectOption('dike');
  await p.locator('aside label', { hasText: 'Utan vatten (torrt dike)' }).locator('input').check();
  for (const q of [[150, -20], [190, -20]]) await click(q);
  await p.keyboard.press('Enter'); await p.waitForTimeout(300);
  ok(await until(s => Dw(s).length === 1 && Dw(s)[0].torrt === true), 'Torrt dike: diket sparas utan vatten');
  ok(await p.isVisible('aside >> text=Bara rännan, med gräs i botten'), 'Torrt dike: det valda diket visar att det är torrt');
  await p.locator('aside section', { hasText: 'Valt vattendrag' }).locator('label', { hasText: 'Utan vatten' }).locator('input').uncheck();
  ok(await until(s => Dw(s).length === 1 && !('torrt' in Dw(s)[0])), 'Torrt dike: rutan ur ger vatten igen');
  await p.locator('aside button', { hasText: 'Ta bort' }).last().click();
  ok(await until(s => Dw(s).length === 0), 'Torrt dike: diket tas bort');
  await p.keyboard.press('Escape'); await p.keyboard.press('1');

  // --- Byggnader: välj kontur, ta den som passar bäst, dra och vrid den
  await p.keyboard.press('1'); await click([10, 5]);
  ok(await p.isVisible('text=Passar bäst'), 'Byggnader: konturen visar bästa förslag');
  await p.locator('aside button.item').first().click();
  ok(await until(s => P(s).length === 1 && P(s)[0].name === 'Röd lada'), 'Byggnader: ladan placeras på konturen');
  await drag([10, 5], [30, 5]);
  ok(await until(s => Math.abs(P(s)[0].x - 30) < 1.5), 'Byggnader: ladan går att dra');
  const rot0 = P(await saved())[0].rot;
  await p.keyboard.press('e');
  ok(await until(s => P(s)[0].rot !== rot0), 'Byggnader: E vrider');
  await p.keyboard.press('Escape');

  // --- Katalogen
  await p.keyboard.press('p'); await p.waitForSelector('.dialog');
  ok(await p.locator('.dialog .card').count() === 2, 'Katalogen: två byggnader');
  await p.locator('.dialog .card', { hasText: 'Bostadshus' }).click();
  await click([-100, -100]);
  ok(await until(s => P(s).length === 2), 'Katalogen: fri placering');

  // --- Detaljer: ett staket med stolpar ur samma modell, och en dekoration som vrids
  const Dk = (s, kind) => D(s).filter(d => d.kind === kind);
  await p.keyboard.press('8'); await p.keyboard.press('s'); await p.waitForSelector('.dialog');
  ok(await p.isVisible('.dialog >> text=Staketets sektion'), 'Detaljer: katalogen öppnas för staketets sektion');
  await p.locator('.dialog .card', { hasText: 'Röd lada' }).click();
  for (const q of [[60, -120], [100, -120], [100, -90]]) await click(q);
  await p.keyboard.press('Enter');
  ok(await until(s => Dk(s, 'staket').length === 1 && Dk(s, 'staket')[0].points.length === 3
    && Dk(s, 'staket')[0].modell.fil === 'mods/lada.i3d'), 'Detaljer: staketet sparas med sin sektion');
  await click([80, -120]);
  ok(await p.isVisible('aside >> text=Valt staket'), 'Detaljer: staketet går att välja');
  await p.locator('aside button', { hasText: 'Ur samma' }).click();
  await p.locator('aside label.part').nth(1).locator('select').selectOption('0>0');
  ok(await until(s => Dk(s, 'staket')[0].stolpe?.nod === '0>0'), 'Detaljer: stolpen är en del av samma modell');
  await p.keyboard.press('Escape'); await p.keyboard.press('d'); await p.waitForSelector('.dialog');
  await p.locator('.dialog .card', { hasText: 'Bostadshus' }).click();
  await click([130, -100]); await click([140, -100]);
  ok(await until(s => Dk(s, 'dekoration').length === 2), 'Detaljer: en dekoration för varje klick');
  await p.keyboard.press('Escape'); await p.keyboard.press('Escape');
  await click([140, -100]);
  await p.keyboard.press('Shift+E');
  ok(await until(s => Dk(s, 'dekoration')[1].vridning === 15), 'Detaljer: E vrider dekorationen');
  await shot('detaljer');
  await p.keyboard.press('Escape'); await p.keyboard.press('1');            // 3D-delen nedan drar i byggnaden

  // --- Klimat: tabellen visar fyra årstider, en ändrad ruta sparas i klimat.json och markeras, ångra och ↺ tar bort den
  const K = s => s['/api/klimat'];
  const cell = (season, key) => p.locator(`[data-testid=klimat-${season}-${key}]`);
  await p.keyboard.press('9');
  await p.waitForSelector('[data-testid=klimatvy] table');
  ok(await p.locator('[data-testid=klimatvy] th.season').count() === 4, 'Klimat: tabellen har fyra årstider');
  ok(await cell('vinter', 'tromb').count() === 1 && await cell('var', 'dimma_ofta').count() === 1,
     'Klimat: tromb och hur ofta det är dimma har egna rutor');
  const tmax = cell('vinter', 'tmax');
  const std = +(await tmax.inputValue());
  await tmax.fill('2'); await tmax.press('Enter');
  ok(await until(s => K(s)?.arstider?.vinter?.tmax === 2), 'Klimat: vinterns högsta temperatur sparas');
  ok(await p.locator('td.changed [data-testid=klimat-vinter-tmax]').count() === 1, 'Klimat: ändrad ruta markeras');
  await cell('vinter', 'sno').fill('40'); await cell('vinter', 'sno').press('Enter');
  ok(await until(s => K(s)?.arstider?.vinter?.sno === 40), 'Klimat: snöns andel sparas');
  ok(+(await cell('var', 'dimma').inputValue()) === 0.25 && +(await cell('sommar', 'dimma').inputValue()) === 0.05,
     'Klimat: dimman visas som täthet per årstid');
  await cell('var', 'dimma').fill('0.5'); await cell('var', 'dimma').press('Enter');
  ok(await until(s => K(s)?.arstider?.var?.dimma === 2), 'Klimat: dubbelt så tät dimma sparas som faktor 2');
  await cell('host', 'dimma_ofta').fill('60'); await cell('host', 'dimma_ofta').press('Enter');
  ok(await until(s => Math.abs((K(s)?.arstider?.host?.dimma_ofta ?? 0) - 0.6) < 1e-9), 'Klimat: hur ofta det är dimma sparas som andel');
  await shot('klimat');
  await p.evaluate(() => document.activeElement?.blur());                 // kortkommandon går inte till rutan
  await p.keyboard.press('Control+z');
  ok(await until(s => K(s)?.arstider?.host === undefined && K(s)?.arstider?.vinter?.sno === 40), 'Klimat: ångra tar bort dimman');
  await p.locator('td.changed', { has: cell('vinter', 'sno') }).locator('button').click();
  ok(await until(s => K(s)?.arstider?.vinter?.sno === undefined && K(s)?.arstider?.vinter?.tmax === 2), 'Klimat: ↺ tar tillbaka en ruta');
  await p.locator('[data-testid=klimat-reset-vinter]').click();
  await p.locator('[data-testid=klimat-reset-var]').click();
  ok(await until(s => !K(s)?.arstider), 'Klimat: hela årstiden tillbaka till SMHI');
  ok(Math.abs(+(await tmax.inputValue()) - std) < 1e-9, 'Klimat: SMHI:s värde visas igen');
  await p.keyboard.press('1');

  // --- Träd: en allé av ek längs grusvägen får en varning för låg krona, som försvinner med fri höjd 4,5 m
  await p.keyboard.press('4'); await p.keyboard.press('r');
  for (const q of [[3, 0], [7, 90]]) await click(q);
  await p.keyboard.press('Enter'); await p.waitForTimeout(300);
  ok(await p.isVisible('aside >> text=Vald trädrad'), 'Träd: den nya trädraden är vald');
  await p.locator('aside section', { hasText: 'Vald trädrad' }).locator('select').first().selectOption('oak_stage04');
  ok(await until(s => Dk(s, 'trädrad')[0]?.type === 'oak_stage04'), 'Träd: arten byts till ek');
  await p.waitForSelector('aside >> text=Grenverket börjar på 1,6 m', { timeout: 5000 }).catch(() => {});
  ok(await p.isVisible('aside >> text=Grenverket börjar på 1,6 m'), 'Träd: höjden till lägsta gren visas');
  ok(await p.isVisible('aside >> text=låg krona över väg'), 'Träd: varning för låg krona över vägen');
  await p.locator('aside label', { hasText: 'Lyft kronan' }).locator('input').check();
  ok(await until(s => Dk(s, 'trädrad')[0]?.fri_hojd === 4.5), 'Träd: fri höjd 4,5 m sparas');
  await p.waitForTimeout(300);
  ok(!(await p.isVisible('aside >> text=låg krona över väg')), 'Träd: varningen försvinner med lyft krona');
  await shot('trad-kronlyft');
  await p.locator('aside button', { hasText: 'Ta bort' }).first().click();
  ok(await until(s => Dk(s, 'trädrad').length === 0), 'Träd: trädraden tas bort');
  await p.keyboard.press('Escape'); await p.keyboard.press('1');

  // --- Mörkt läge
  await E(() => { window.byggeditor.ui.theme = 'mörkt'; }); await p.waitForTimeout(200);
  await shot('2d-mork'); await E(() => { window.byggeditor.ui.theme = 'ljust'; });

  // --- 3D: samma verktyg
  await p.keyboard.press('Tab');
  await p.waitForFunction(() => window.byggeditor.ready3d(), null, { timeout: 30000 });
  await p.waitForTimeout(1500);
  await shot('3d');
  const tider = () => E(() => window.byggeditor.ui.tider3d);
  const t0 = await tider();
  ok(t0 && t0['terräng'] >= 0 && t0['texturer'] >= 0, '3D: tiderna för öppningen mäts');
  ok(await p.waitForFunction(() => { const n = window.byggeditor.ui.tider3d; return n && 'tät ruta: hämta' in n && 'tät ruta: objekt' in n; },
    null, { timeout: 20000 }).then(() => true, () => false), '3D: den täta rutans delar mäts');
  ok(/3D \d+ ms/.test(await p.textContent('.status .tider')), '3D: 3D-vyns tid syns i statusraden');
  await p.click('.status .tider');
  const ruta = (await p.textContent('.tiderbox pre')) || '';
  ok(ruta.includes('3D-vyn:') && ruta.includes('terräng'), '3D: ett klick visar alla tider');
  ok(/marklager: 1024 punkter \(1 per meter\)/.test(ruta) && ruta.includes('Bygg om kartan för 2 punkter per meter'),
     'tiderna visar marklagrens upplösning och att kartan ska byggas om');
  ok((await p.locator('.status button.old', { hasText: 'Bygg om' }).count()) === 1
     && ((await p.getAttribute('.status button.old', 'title')) || '').includes('bygga om kartan'), 'statusraden har knappen Bygg om vid ett äldre bygge');
  ok((await p.locator('.tiderbox button', { hasText: 'Bygg kartan' }).count()) === 1, 'tidsrutan har knappen Bygg kartan vid ett äldre bygge');
  ok(ruta.includes('höjdkartan: 1 m mellan punkterna') && ruta.includes('Kartan är inställd på 2 m'),
     'tiderna visar höjdkartans avstånd och att inställningen skiljer sig från underlaget');
  await p.keyboard.press('Escape'); await p.waitForTimeout(100);
  ok(!(await p.isVisible('.tiderbox')), '3D: tidsrutan stängs med Esc');
  await drag([30, 5], [40, 15]);
  ok(await until(s => Math.abs(P(s)[0].x - 40) < 2.5 && Math.abs(P(s)[0].y - 15) < 2.5), '3D: byggnaden går att dra');
  const ytor = D(await saved()).filter(d => d.kind === 'yta').length;
  await p.keyboard.press('2'); await p.keyboard.press('a');
  for (const q of [[60, -20], [90, -20], [90, 10]]) await click(q);
  await p.keyboard.press('Enter');
  ok(await until(s => D(s).filter(d => d.kind === 'yta').length === ytor + 1), '3D: en yta ritas med klick');
  ok(await p.waitForFunction(() => { const n = window.byggeditor.ui.tider3d; return n && 'hämta' in n && !('texturer' in n); },
    null, { timeout: 20000 }).then(() => true, () => false), '3D: uppdateras efter ändringen utan att läsa texturerna igen');
  await p.keyboard.press('3'); await click([60, 160]); await p.waitForTimeout(300);
  ok(await p.isVisible('text=Vald väg'), '3D: vägen väljs med klick');
  await drag([90, 120], [100, 110]);
  ok(await until(s => Math.abs(D(s).find(d => d.kind === 'väg').points[2][0] - 100) < 2.5), '3D: vägens punkt går att dra');
  await shot('3d-vag');
  await p.keyboard.press('Tab'); await p.waitForTimeout(300);
  ok(await p.isVisible('.map'), 'Tab: tillbaka till 2D');

  // --- Claude (låtsad i testservern)
  await p.keyboard.press('c'); await p.fill('.drawer textarea', 'allé av ek till gården');
  await p.keyboard.press('Enter');
  await p.waitForSelector('.prop', { timeout: 15000 });
  await p.waitForFunction(() => !window.byggeditor.claude.running, null, { timeout: 15000 });
  const n0 = D(await saved()).length;
  await p.click('text=Godkänn valda');
  ok(await until(s => D(s).length === n0 + 2), 'Claude: två förslag godkänns');
  await shot('claude');

  // --- Filer: ladda upp en modd, katalogen läses in igen, och modden tas bort
  const zip = require('child_process').execFileSync('python3', ['-c', 'import io, sys, zipfile; b = io.BytesIO(); '
    + 'z = zipfile.ZipFile(b, "w"); z.writestr("modDesc.xml", "<modDesc/>"); z.close(); sys.stdout.buffer.write(b.getvalue())']);
  await p.click('.bar button:has-text("Filer")');
  const panel = p.locator('[aria-label="Filer på servern"]');
  await panel.waitFor();
  ok(await panel.locator('text=FS25_Saknas.zip').isVisible(), 'Filer: moddar som kartan saknar på servern visas');
  await panel.locator('input[accept]').setInputFiles([{ name: 'FS25_Ny (1).zip', mimeType: 'application/zip', buffer: zip },
                                                     { name: 'bild.png', mimeType: 'image/png', buffer: Buffer.from('x') }]);
  await panel.locator('.mods li', { hasText: 'FS25_Ny' }).waitFor({ timeout: 10000 });
  ok(await panel.locator('.ups li', { hasText: 'bild.png' }).locator('.err').isVisible(), 'Filer: en okänd fil vägras med en förklaring');
  ok(await p.waitForFunction(() => window.byggeditor.editor.data.catalog.some(c => c.mod === 'FS25_Ny'), null, { timeout: 10000 })
    .then(() => true, () => false), 'Filer: katalogen läses in igen efter uppladdningen');
  ok(await panel.locator('text=Katalogerna är klara').isVisible(), 'Filer: katalogskripten är klara');
  await shot('filer');
  p.once('dialog', d => d.accept());
  await panel.locator('.mods li', { hasText: 'FS25_Ny' }).locator('button').click();
  ok(await panel.locator('.mods li', { hasText: 'FS25_Ny' }).waitFor({ state: 'detached', timeout: 10000 }).then(() => true, () => false),
     'Filer: modden tas bort');
  await p.keyboard.press('Escape');
  ok(!(await panel.isVisible()), 'Filer: Esc stänger panelen');

  // --- Kartväljaren i verktygsfältet
  await p.click('.bar .brand');
  const menu = p.locator('[role="menu"]');
  ok(await menu.locator('a.on', { hasText: 'test' }).waitFor({ timeout: 5000 }).then(() => true, () => false), 'Kartväljaren: kartorna listas');
  await menu.locator('a', { hasText: 'Alla kartor' }).click();
  await p.waitForSelector('.card[data-karta="test"]');
  ok(new globalThis.URL(p.url()).pathname === '/', 'Kartväljaren: Alla kartor går till startsidan');

  // --- Startsidan och Ny karta
  const card = n => p.locator(`.card[data-karta="${n}"]`);
  ok(await card('test').locator('a:has-text("Öppna")').isVisible(), 'Startsidan: en byggd karta kan öppnas');
  ok(await card('test').locator('text=Örebro län').isVisible(), 'Startsidan: länet visas');
  await p.click('button:has-text("Ny karta")');
  const dlg = p.locator('[role="dialog"][aria-label="Ny karta"]');
  await dlg.locator('input[type="search"]').fill('vreta');
  await dlg.locator('button:has-text("Sök")').click();
  await dlg.locator('.hits button', { hasText: 'Vreta kloster' }).click();
  ok(await dlg.locator('input[placeholder="vreta_kloster"]').inputValue() === 'vreta_kloster', 'Ny karta: namnet föreslås ur orten');
  await dlg.locator('.sizes button', { hasText: '2×2 km' }).click();
  await shot('ny_karta');
  await dlg.locator('button:has-text("Skapa")').click();
  await p.waitForURL(/\/k\/vreta_kloster\/forbered$/);
  ok(true, 'Ny karta: guiden öppnas för den nya kartan');

  // --- Guiden: området ur områdesväljaren, LM-kontot, Topografi 10, hämtning och bygge
  const frame = p.frameLocator('iframe.picker');
  ok(await frame.locator('#use').waitFor({ timeout: 15000 }).then(() => true, () => false), 'Guiden: områdesväljaren visas när OSM är hämtad');
  await frame.locator('#use').click();
  await p.click('button:has-text("Spara området")');
  ok(await p.locator('.msg.ok', { hasText: 'Området är sparat' }).waitFor({ timeout: 5000 }).then(() => true, () => false),
     'Guiden: området sparas');
  const st = await (await p.request.get(URL + '/k/vreta_kloster/api/forbered')).json();
  ok(st.mitt.lon === 15.52 && st.storlek === 2048, 'Guiden: kartan har det nya området');
  await p.click('.steps button:has-text("Data")');
  await p.fill('input[autocomplete="username"]', 'anna');
  await p.fill('input[type="password"]', 'hemligt');
  await p.click('form.lm button:has-text("Spara")');
  ok(await p.locator('text=i serverns minne').waitFor({ timeout: 5000 }).then(() => true, () => false), 'Guiden: LM-kontot sparas i minnet');
  ok(!(await p.content()).includes('hemligt'), 'Guiden: lösenordet syns inte på sidan');
  ok(await p.locator('text=Saknas').first().isVisible(), 'Guiden: Topografi 10 saknas för länet');
  await p.locator('input[accept=".zip,.gpkg"]').setInputFiles({ name: 'byggnadsverk_ln18.gpkg', mimeType: 'application/octet-stream', buffer: Buffer.from('gpkg') });
  ok(await p.locator('text=Finns på servern').waitFor({ timeout: 8000 }).then(() => true, () => false), 'Guiden: Topografi 10 laddas upp för länet');
  ok(await p.locator('text=topografi10_uttag.zip').isVisible(), 'Guiden: zip-filen i data/topografi10/ visas');
  await p.click('button:has-text("Packa upp")');
  ok(await p.locator('text=Topografi 10 är uppackad').waitFor({ timeout: 8000 }).then(() => true, () => false),
     'Guiden: Topografi 10 packas upp från servern');
  ok(await p.locator('p', { hasText: 'topografi10_uttag.zip' }).filter({ hasText: 'är uppackad.' }).isVisible() && !(await p.locator('button:has-text("Packa upp")').count()),
     'Guiden: zip-filen visas som uppackad');
  await p.click('button:has-text("Hämta från kommunernas kartor")');
  ok(await p.locator('text=Fastighetsgränserna är hämtade').waitFor({ timeout: 8000 }).then(() => true, () => false),
     'Guiden: fastighetsgränserna hämtas från kommunernas kartor');
  ok(await p.locator('text=Finns, från').isVisible(), 'Guiden: fastighetsgränserna finns');
  await shot('guide_data');
  await p.click('button:has-text("Nästa: hämta och bygg")');
  await p.click('button:has-text("Hämta datan och bygg")');
  ok(await p.locator('.msg.help a:has-text("Öppna i editorn")').waitFor({ timeout: 20000 }).then(() => true, () => false),
     'Guiden: bygget faller och kartan kan ändå öppnas');
  ok(await p.locator('.run li.fel .why', { hasText: 'Hittade ingen ledig plats' }).isVisible(), 'Guiden: orsaken visas på steget');
  ok(await p.locator('.run li.avbruten').count() === 1, 'Guiden: steget efter körs inte');
  await shot('guide_fel');
  await p.click('button:has-text("Hämta igen och bygg")');
  ok(await p.locator('a:has-text("Kontrollkartan")').waitFor({ timeout: 20000 }).then(() => true, () => false),
     'Guiden: stegen körs och kontrollkartan blir klar');
  ok(await p.locator('.run li.klar').count() === 6 && await p.locator('.run li.fel').count() === 0, 'Guiden: alla steg är klara');
  ok(await p.locator('.top a.btn.primary:not(.disabled)', { hasText: 'Öppna i editorn' }).waitFor({ timeout: 5000 }).then(() => true, () => false),
     'Guiden: kartan kan öppnas i editorn');
  await shot('guide_klar');
  await p.goto(URL + '/');
  await p.waitForSelector('.card[data-karta="vreta_kloster"]');
  ok(await card('vreta_kloster').locator('.phase', { hasText: 'Byggd' }).isVisible(), 'Startsidan: den nya kartan är byggd');

  // --- Ta bort en karta: kräver att namnet skrivs in
  await card('vreta_kloster').locator('button[title="Ta bort kartan"]').click();
  const del = card('vreta_kloster').locator('.confirm button:has-text("Ta bort")');
  ok(await del.isDisabled(), 'Ta bort: knappen är låst tills namnet är inskrivet');
  await card('vreta_kloster').locator('.confirm input').fill('vreta_kloster');
  await del.click();
  ok(await card('vreta_kloster').waitFor({ state: 'detached', timeout: 5000 }).then(() => true, () => false), 'Ta bort: kartan försvinner');

  const sparfel = await (await fetch(URL + '/api/sparfel')).json();
  ok(sparfel.length === 0, 'sparningarna har rätt format (sparfiler.py)' + (sparfel.length ? ': ' + sparfel.join(' | ') : ''));
  ok(errs.length === 0, 'inga fel i sidan' + (errs.length ? ': ' + errs.join(' | ') : ''));
  await b.close();
  process.exit(failed ? 1 : 0);
})();
