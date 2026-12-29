/* Finds the real stops close to each destination that the game's main-stop list leaves out, and writes them into ../cttv.html.
     node near.js                 download the newest Muni schedule feed, then update the page
     node near.js --cached        use the feed already in data/
   Run it after changing STOPS, LINES or GOALS in the page. Needs node, curl and unzip. */
const fs = require('fs'), path = require('path'), {execFileSync} = require('child_process'), rl = require('readline'), {spawn} = require('child_process');
const page = path.join(__dirname, '../cttv.html'), data = path.join(__dirname, 'data'), zip = path.join(data, 'gtfs.zip');
const RANGE = 16;      // minutes on foot, the same limit the game uses
const SAVES = 3;       // only add a stop that is at least this many minutes closer than the line's best main stop
const SAME = 130;      // metres: stops this close together are one stop
const PAIR = 320;      // metres: how far apart the stops for the two directions can be, enough for 3rd and 4th St

/* names the feed spells oddly or at length */
const RENAME = {'Tea Garden Dr/DeYoung Museum': 'de Young Museum', 'Lake Merced Blvd/SFSU': 'Lake Merced Blvd & SF State', 'Diamond St (south)/Diamond Hts': 'Diamond & Diamond Heights', 'Sunnyvale Ave & W.Access RD': 'Sunnydale & West Access Rd', 'Mason St - Sports Basement': 'Mason St, Sports Basement', 'Mason St - Yacht/Girard': 'Mason St & Yacht Rd',
  'Market St Between 4th & 3rd St': 'Market & 4th St', 'Mission St & Power St': 'Mission & Powers', 'Zoo Rd & Amory Rd (Janet Pomeroy Center)': 'Zoo Rd & Armory Rd', '925 Corbett Ave': 'Corbett Ave', '126 Miraloma Dr': 'Miraloma Dr', 'Mission Bay North & 4th St': '4th St & Mission Bay North', 'Brotherhood Way & Grace Community Church': 'Brotherhood Way'};
for (const b of ['14', '27', 'B', 'C', 'D', 'E']) RENAME['Transit Center Bay ' + b] = 'Salesforce Transit Center';

const game = (html => { const m = {exports: {}}; new Function('module', html.match(/<script>([\s\S]*?)<\/script>/)[1])(m); return m.exports; })(fs.readFileSync(page, 'utf8'));
const {STOPS, LINES, GOALS} = game, main = Object.keys(STOPS).filter(s => /^[A-Z]/.test(s));
const metres = (a, b) => Math.hypot((a[0] - b[0]) * 111000, (a[1] - b[1]) * 87800), walk = (a, b) => Math.round(metres(a, b) * 1.25 / 80), pos = s => [STOPS[s][1], STOPS[s][2]];
const tidy = n => RENAME[n] || n.replace(/\s*\/.*$/, '').replace(/^Mission st/, 'Mission St').replace('Mcallister', 'McAllister').replace('Third Street', '3rd St').split(/\s*&\s*/).map(p => /^\d/.test(p) ? p : p.replace(/ (St|Ave|Av|Blvd|Dr|Rd|Way|Street)$/, '')).join(' & ').trim();

function cells(line) { const o = []; let q = false, c = ''; for (const ch of line.replace(/\r$/, '')) if (ch === '"') q = !q; else if (ch === ',' && !q) { o.push(c); c = ''; } else c += ch; o.push(c); return o; }
async function table(name, row) {
  const p = spawn('unzip', ['-p', zip, name + '.txt']); let head;
  for await (const l of rl.createInterface({input: p.stdout})) { if (!head) { head = cells(l.replace(/^\uFEFF/, '')); continue; } const c = cells(l); row(Object.fromEntries(head.map((h, i) => [h, c[i]]))); }
}

/* lines up a game line's main stops with the stops of a real trip, keeping both in order */
function align(mains, trip) {
  const n = mains.length, m = trip.length, cost = mains.map(s => trip.map(q => metres(pos(s), q.p))); if (m < n) return null;
  const best = [cost[0].slice()], from = [[]];
  for (let i = 1; i < n; i++) { let b = Infinity, k = -1; best.push([]); from.push([]); for (let j = 0; j < m; j++) { best[i][j] = b + cost[i][j]; from[i][j] = k; if (best[i - 1][j] < b) { b = best[i - 1][j]; k = j; } } }
  let j = best[n - 1].indexOf(Math.min(...best[n - 1])); const total = best[n - 1][j], at = []; for (let i = n - 1; i >= 0; i--) { at[i] = j; j = from[i][j]; }
  return {at, total};
}

/* is p beyond the end of the line, rather than between its last two stops? */
const past = (p, end, prev) => { const e = pos(end), q = pos(prev); return (p[0] - e[0]) * (q[0] - e[0]) * 1.6 + (p[1] - e[1]) * (q[1] - e[1]) < 0; };

(async () => {
  fs.mkdirSync(data, {recursive: true});
  if (!process.argv.includes('--cached') || !fs.existsSync(zip)) execFileSync('curl', ['-fsSL', '-m', '300', '-o', zip, 'https://muni-gtfs.apps.sfmta.com/data/muni_gtfs-current.zip']);
  const weekday = new Set(), trips = {}, stops = {}, dates = [];
  await table('calendar', r => { dates.push(r.start_date, r.end_date); if (r.tuesday === '1') weekday.add(r.service_id); });
  await table('trips', r => { if (weekday.has(r.service_id)) trips[r.trip_id] = {line: r.route_id === 'CA' ? 'C' : r.route_id, dir: r.direction_id, seq: []}; });
  await table('stops', r => { stops[r.stop_id] = {name: r.stop_name.replace(/`/g, "'").replace(/\s+/g, ' ').trim(), p: [+r.stop_lat, +r.stop_lon]}; });
  await table('stop_times', r => { const t = trips[r.trip_id]; if (!t) return; if (r.stop_sequence === '1' || !t.seq.length) t.start = r.departure_time; t.seq.push([+r.stop_sequence, r.stop_id]); });

  /* every line: its midday stops, and which main stop each one comes after. Real ends of a line past the game's last stop count too. */
  const real = {};
  for (const [id, L] of Object.entries(LINES)) {
    const mains = L[6].split(' ').filter(s => STOPS[s]), dirs = {}, midday = new Set();
    for (const t of Object.values(trips)) if (t.line === id) {
      const mid = t.start >= '10:00:00' && t.start < '15:00:00', ids = t.seq.sort((a, b) => a[0] - b[0]).map(q => q[1]), d = dirs[t.dir] ||= {}, q = d[ids.join(' ')] ||= [0, 0];
      q[mid ? 0 : 1]++; if (mid) ids.forEach(s => midday.add(s));
    }
    real[id] = {mains, ways: []};
    for (const pats of Object.values(dirs)) {
      let pick = null; const far = 650, sum = k => Object.values(pats).reduce((a, b) => a + b[k], 0), all = [sum(0), sum(1)];
      for (const k of [0, 1]) {              // midday trips, or if none of them covers the whole line, trips at other times
        if (pick && mains.every((s, i) => metres(pos(s), pick.trip[pick.at[i]].p) <= far)) break;
        for (const [ids, n] of Object.entries(pats)) if (n[k] / (all[k] || 1) >= .08) for (const back of [false, true]) {
          let trip = ids.split(' ').map(s => ({...stops[s], mid: midday.has(s)})); if (back) trip.reverse();
          const a = align(mains, trip); if (a && (!pick || a.total < pick.total - 1 || a.total < pick.total + 1 && n[k] > pick.n && k === pick.k)) pick = {...a, trip, n: n[k], k};
        }
      }
      if (!pick) { console.log(`! ${id}: no trip fits`); continue; }
      const {at, trip} = pick, ok = mains.map((s, i) => metres(pos(s), trip[at[i]].p) <= 650), last = mains.length - 1; if (ok.includes(false)) console.log(`! ${id}: the real line doesn't pass ${mains.filter((s, i) => !ok[i]).join(' ')}`);
      real[id].ways.push(trip.flatMap((q, k) => {        // slot n = after main stop n; -1 = before the first
        let i = -1; while (i < last && at[i + 1] <= k) i++;
        if (i >= 0 && !ok[i] || i < last && !ok[i + 1]) return [];
        if (at[0] === k && past(q.p, mains[0], mains[1])) i = -1; if (at[last] === k && !past(q.p, mains[last], mains[last - 1])) i = last - 1;
        if (i > 0 && i < last && ok[i - 1]) {      // just before or just after a main stop? whichever is less of a detour
          const d = (a, b) => metres(pos(mains[a]), q.p) + metres(q.p, pos(mains[b])) - metres(pos(mains[a]), pos(mains[b])); if (k - at[i] <= 1 && d(i - 1, i) + 400 < d(i, i + 1)) i--;
        }
        return (i < 0 || i === last) && !q.mid ? [] : [{...q, slot: i, after: i < 0 ? '^' : mains[i]}]; }));
    }
    if (real[id].ways.length !== 2) console.log(`! ${id}: ${real[id].ways.length} directions`);
  }
  /* the line's stop nearest to a point, if vehicles going both ways stop there */
  const slotAt = (id, p, within) => {
    const [a, b] = real[id].ways; if (!a || !b) return null;
    const near = w => w.filter(q => metres(q.p, p) <= within).sort((x, y) => metres(x.p, p) - metres(y.p, p))[0], x = near(a), y = near(b); return x && y ? [x, y] : null;
  };

  const out = [];
  GOALS.forEach(g => {
    const p = [+g[4], +g[5]], want = [];
    for (const id in LINES) {
      const R = real[id]; if (R.ways.length !== 2) continue;
      const now = Math.min(...R.mains.map(s => walk(pos(s), p)));
      const c = R.ways.flat().filter(q => walk(q.p, p) <= RANGE && now - walk(q.p, p) >= SAVES).sort((a, b) => metres(a.p, p) - metres(b.p, p)).find(q => slotAt(id, q.p, PAIR));
      if (c) want.push({id, ...c});
    }
    want.sort((a, b) => metres(a.p, p) - metres(b.p, p)); const picked = [];
    for (const w of want) if (!picked.some(q => metres(q.p, w.p) <= SAME && q.lines.some(l => l.startsWith(w.id + '>')))) {
      const old = main.filter(s => metres(pos(s), w.p) <= SAME).sort((a, b) => metres(pos(a), w.p) - metres(pos(b), w.p))[0];      // the game already has this corner, for other lines
      const e = {name: old || tidy(w.name), p: old ? pos(old) : w.p, old, lines: []}, corner = n => n.split(' & ').sort().join(), twin = picked.find(q => corner(q.name) === corner(e.name)); if (twin) { twin.lines.push(`${w.id}>${w.after}`); continue; }
      for (const id in LINES) {
        const R = real[id]; if (R.mains.some(s => metres(pos(s), e.p) <= SAME + 20)) continue; const s = slotAt(id, w.p, id === w.id ? PAIR : SAME); if (!s) continue;
        if (id !== w.id && picked.some(q => metres(q.p, e.p) <= 200 && q.lines.some(l => l.startsWith(id + '>')))) continue;
        if (id !== w.id && walk(e.p, p) >= Math.min(...[...R.mains.map(pos), ...picked.filter(q => q.lines.some(l => l.startsWith(id + '>'))).map(q => q.p)].map(q => walk(q, p)))) continue;      // no help to that line
        const best = id === w.id ? w : s[0];
        e.lines.push(`${id}>${best.after}`);
        if (process.argv.includes('--list') && (best.slot < 0 || best.slot === R.mains.length - 1)) console.log(`  past the end: ${g[1]}: ${id} at ${w.name}`);
      }
      if (e.lines.length) picked.push(e);
    }
    for (const e of picked) out.push([g[1], e.name, e.old ? '' : e.p[0].toFixed(4), e.old ? '' : e.p[1].toFixed(4), e.lines.join(' ')].join('|'));
  });
  const html = fs.readFileSync(page, 'utf8'), block = /(const NEAR = `)[^`]*(`)/; if (!block.test(html)) { console.log(out.join('\n')); console.log(out.length, 'stops; no NEAR block in the page, so nothing written'); return; }
  fs.writeFileSync(page, html.replace(block, (_, a, b) => a + out.join('\n') + b)); console.log(`${out.length} nearby stops for ${new Set(out.map(l => l.split('|')[0])).size} destinations, from the schedule for ${dates.sort()[0]} to ${dates[dates.length - 1]}`);
})();
