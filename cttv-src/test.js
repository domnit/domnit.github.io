/* node test.js: checks the nearby stops and that every destination still makes a puzzle */
const fs = require('fs'), path = require('path'), assert = require('assert');
const m = {exports: {}}; new Function('module', fs.readFileSync(path.join(__dirname, '../cttv.html'), 'utf8').match(/<script>([\s\S]*?)<\/script>/)[1])(m);
const G = m.exports, {GOALS, NEAR, STOPS, LINES, goalWalk} = G, rows = NEAR.split('\n').map(l => l.split('|')), snap = () => JSON.stringify([G.net, G.atStop, G.nearby]);
G.openStops(-1); const base = snap(), main = G.net, extra = Object.keys(STOPS).filter(s => s[0] === '+');
for (const r of rows) assert(GOALS.some(g => g[1] === r[0]), 'no such finish: ' + r[0]);
for (const L of Object.values(main)) assert(!L.stops.some(s => s[0] === '+'), 'extra stop in the main list');
GOALS.forEach((g, n) => {
  G.openStops(n); const mine = new Set(rows.flatMap((r, k) => r[0] === g[1] ? [r[2] ? '+' + k : r[1]] : []));
  for (const s of mine) { assert(goalWalk['@' + n][s] <= 16, `${g[1]}: ${STOPS[s][0]} is out of range`); assert(G.atStop[s], `${g[1]}: nothing stops at ${STOPS[s][0]}`); }
  for (const s of extra) assert(mine.has(s) === !!G.atStop[s] && mine.has(s) === !!G.nearby[s], `${g[1]}: wrong extra stops`);
  for (const [id, L] of Object.entries(G.net)) {
    const B = main[id]; assert.deepStrictEqual(L.stops.filter(s => B.stops.includes(s)), B.stops, id + ' order'); assert.equal(new Set(L.stops).size, L.stops.length, id + ' repeats a stop');
    assert.equal(L.shape.length, L.stops.length - 1); assert.equal(L.off.length, L.stops.length); assert.equal(L.end, L.off[L.off.length - 1]);
    L.off.forEach((t, i) => i && assert(t > L.off[i - 1], `${g[1]}: ${id} minutes`));
    L.shape.forEach((p, i) => { for (const [q, s] of [[p[0], L.stops[i]], [p[p.length - 1], L.stops[i + 1]]]) assert(q[0] === STOPS[s][1] && q[1] === STOPS[s][2], id + ' path'); });
  }
  for (const s in G.nearby) for (const [b, w] of G.nearby[s]) assert(G.nearby[b].some(q => q[0] === s && q[1] === w), 'walks differ by direction');
  const got = [2, 3].map(l => G.makePuzzle(1000 + n, l, 5, n)); assert(got.some(Boolean), 'no puzzle for ' + g[1]);
  for (const p of got) if (p) assert(G.play(p, p.best.path).over.win, 'best answer loses');
});
G.openStops(-1); assert.equal(snap(), base, 'main stops changed');
const t = Date.now(); let slow = 0; for (let d = 0; d < 120; d++) { const a = Date.now(), p = G.daily(2027, 1, 1 + d); assert(p); slow = Math.max(slow, Date.now() - a); }
console.log(`ok: ${GOALS.length} finishes, ${rows.length} nearby stops, 120 daily puzzles (slowest ${slow} ms)`);
