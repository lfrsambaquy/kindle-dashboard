import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {activeRules, areasAt, around, coastKm, daysSince, hourIndex, inSeason, km, localDay, samePond, sky, turns} from "./app/lib.js";

const read = f => JSON.parse(readFileSync(new URL(`./app/${f}.json`, import.meta.url)));
const ponds = read("ponds"), spots = read("spots"), species = read("species"), {rules, areas} = read("rules");
const at = town => spots.find(s => s.town === town);
const titles = (town, day) => activeRules(rules, areasAt([at(town)], at(town)), new Date(day)).map(r => r.title);

// Distances
assert.ok(Math.abs(km(at("Porto Alegre"), at("Caxias do Sul")) - 107.6) < 1);
assert.ok(coastKm(at("Tramandaí")) < 3 && coastKm(at("Torres")) < 3 && coastKm(at("Rio Grande")) < 12);
assert.ok(coastKm(at("Caxias do Sul")) > 100 && coastKm(at("Porto Alegre")) > 60);

// Closed seasons: first and last day, in Brazilian time, and across New Year
const U = "Defeso na bacia do Uruguai", L = "Defeso nos demais rios do RS";
for (const [town, day, title, on] of [
  ["Uruguaiana", "2026-09-30T23:30:00-03:00", U, false], ["Uruguaiana", "2026-10-01T00:30:00-03:00", U, true],
  ["Uruguaiana", "2027-01-31T23:30:00-03:00", U, true], ["Uruguaiana", "2027-02-01T00:30:00-03:00", U, false],
  ["Caxias do Sul", "2026-10-31T23:30:00-03:00", L, false], ["Caxias do Sul", "2026-12-29T12:00:00-03:00", L, true],
  ["Caxias do Sul", "2026-12-29T12:00:00-03:00", U, false], ["Tramandaí", "2026-12-29T12:00:00-03:00", L, false]])
  assert.equal(titles(town, day).includes(title), on, `${title} in ${town} on ${day}`);
assert.ok(titles("Uruguaiana", "2026-06-01").includes("Dourado: não pescar"), "species rules hold all year");
assert.ok(areasAt(spots, {lat: -28.45, lng: -51.6}).length > 1, "near a divide both rule areas show");

// Seasons, dates, series
assert.ok(inSeason([9, 4], 1) && inSeason([9, 4], 9) && !inSeason([9, 4], 6) && inSeason([5, 8], 6) && !inSeason([5, 8], 1));
assert.equal(localDay(new Date("2027-01-01T01:00:00Z")).key, "12-31");
assert.equal(daysSince("2026-12-29", new Date("2027-01-02T12:00:00-03:00")), 4);
assert.deepEqual(turns([0, 1, 2, 3, 4], [1, 3, 2, 0, 1]).map(x => [x.t, x.high]), [[1, true], [3, false]]);
assert.deepEqual(turns([0, 1, 2], [null, 1, null]), []);
// Real sea levels at Tramandaí on 2026-12-29: small ripples must not count as tides
const sea = [-0.25, -0.22, -0.12, -0.1, -0.16, -0.22, -0.21, -0.16, -0.1, -0.06, -0.03, -0.02, -0.02, 0.0, 0.07, 0.12, 0.07, -0.04, -0.12, -0.15,
  -0.16, -0.17, -0.17, -0.16, -0.17, -0.17, -0.11, -0.02, 0.0, -0.06, -0.11, -0.1, -0.07, -0.03, 0.03, 0.1, 0.14, 0.14, 0.18, 0.25, 0.29, 0.22, 0.09];
assert.deepEqual(turns([...sea.keys()], sea).map(x => [x.t, x.high]),
  [[3, true], [5, false], [15, true], [21, false], [28, true], [30, false], [40, true]]);
assert.equal(hourIndex([0, 3600, 7200], 3600e3), 1);
assert.equal(hourIndex([0, 3600], 9e6), -1);

// Moon: compared with astronomy-engine for Caxias do Sul
const s = sky(new Date("2026-12-29T15:00:00Z"), at("Caxias do Sul")), near = (d, iso, min) => Math.abs(d - new Date(iso)) < min * 6e4;
assert.ok(near(s.moonset, "2026-12-29T14:22:10Z", 5) && near(s.moonrise, "2026-12-30T02:39:48Z", 5), "moonrise and moonset");
for (const d of ["2026-12-29", "2027-01-07", "2027-01-22", "2027-06-30"]) {
  const x = sky(new Date(d), at("Caxias do Sul"));
  assert.ok(sky(x.full, at("Caxias do Sul")).lit >= 99 && sky(x.fresh, at("Caxias do Sul")).lit <= 1, d);
  assert.ok([x.full, x.fresh].every(n => n - new Date(d) > 0 && n - new Date(d) < 29.9 * 864e5), d);
}

// Places
const caxias = at("Caxias do Sul");
assert.equal(around(ponds, caxias, 1).length, 3, "always the three nearest");
assert.ok(around(ponds, caxias, 50).length >= 8 && around(ponds, caxias, 50).every((x, i, a) => !i || a[i - 1].km <= x.km));
assert.equal(around(ponds, caxias, 1, 0).length, 0);
assert.ok(samePond("Pesque Pague Wiest", "Pesqueiro Wiest") && samePond("Pesque e Pague Mützenberg", "Pague e Pesque Mutzenberg"));
assert.ok(!samePond("Pesque Pague Wiest", "Pesque e Pague") && !samePond("Pesque Pague Stein", "Haupt Pesque Pague"));

// Data files
const ids = new Set(species.map(f => f.id)), banned = new Set(rules.map(r => r.fish).filter(Boolean));
assert.ok(spots.every(p => areas[p.rules] && p.kinds.length) && [...banned].every(id => ids.has(id)));
assert.ok(rules.every(r => (r.areas || []).every(a => areas[a])));
assert.equal(new Set(ponds.map(p => p.name + p.town)).size, ponds.length);
for (const p of ponds) {
  assert.ok(p.src.length && p.src.every(([, u]) => /^https?:\/\//.test(u)), p.name);
  assert.ok((p.fish || []).every(id => species.find(f => f.id === id)?.where.includes("pp")), p.name);
  assert.ok((p.fish || []).filter(id => banned.has(id)).every(id => p.sport?.includes(id)), `${p.name}: a protected fish must be catch and release`);
  assert.ok(!p.phone || /^\(5[1345]\) (9\d{4}|3\d{3})-\d{4}$/.test(p.phone), p.name);
  assert.ok(!p.closed || (p.open && p.closed.every(d => d >= 0 && d < 7)), p.name);
}
for (const f of species) {
  assert.ok(f.key && f.eats && f.where.length && (f.native || f.where.join() === "pp"), f.id);
  assert.ok(banned.has(f.id) || (["natural", "artificial", "ambas"].includes(f.prefer) && f.natural && f.artificial && f.how), f.id);
}
console.log("ok");
