// Pure functions, tested by ../test.mjs. No page or network access here.
import * as Sun from "./vendor/suncalc.js";

const RAD = Math.PI / 180;
// Beach line of Rio Grande do Sul, north to south.
const COAST = [[-29.33, -49.72], [-29.98, -50.12], [-30.60, -50.42], [-31.17, -50.80], [-31.70, -51.40], [-32.17, -52.08],
  [-32.60, -52.42], [-33.20, -52.72], [-33.74, -53.37]];

export function km(a, b) {
  const h = Math.sin((b.lat - a.lat) * RAD / 2) ** 2
    + Math.cos(a.lat * RAD) * Math.cos(b.lat * RAD) * Math.sin((b.lng - a.lng) * RAD / 2) ** 2;
  return 12742 * Math.asin(Math.sqrt(h));
}

export function coastKm(p) {
  const kx = 111.3 * Math.cos(p.lat * RAD), xy = ([lat, lng]) => [(lng - p.lng) * kx, (lat - p.lat) * 111.2];
  let best = Infinity;
  for (let i = 1; i < COAST.length; i++) {
    const [ax, ay] = xy(COAST[i - 1]), [bx, by] = xy(COAST[i]), dx = bx - ax, dy = by - ay;
    const t = Math.max(0, Math.min(1, -(ax * dx + ay * dy) / (dx * dx + dy * dy)));
    best = Math.min(best, Math.hypot(ax + t * dx, ay + t * dy));
  }
  return best;
}

export const nearest = (spots, p, n = 1) =>
  spots.map(s => ({...s, km: km(p, s)})).sort((a, b) => a.km - b.km).slice(0, n);

/** Rule areas around a point. More than one means the point is near a divide and the river decides. */
export const areasAt = (spots, p) => [...new Set(nearest(spots, p, 3).map(s => s.rules))];

/** {year, month, day, key "MM-DD"} in Rio Grande do Sul, wherever the phone thinks it is. */
export function localDay(date) {
  const [year, month, day] = new Intl.DateTimeFormat("en-CA", {timeZone: "America/Sao_Paulo"}).format(date).split("-").map(Number);
  return {year, month, day, key: `${String(month).padStart(2, "0")}-${String(day).padStart(2, "0")}`};
}

const within = (v, from, to) => from <= to ? v >= from && v <= to : v >= from || v <= to;
export const inSeason = (months, month) => within(month, months[0], months[1]);

export const activeRules = (rules, areas, date) => rules.filter(r =>
  (!r.areas || r.areas.some(a => areas.includes(a))) && (!r.from || within(localDay(date).key, r.from, r.to)));

export const daysSince = (iso, now) => Math.floor((now - new Date(iso + "T12:00:00-03:00")) / 864e5);

const PHASES = ["Lua nova", "Crescente", "Quarto crescente", "Crescente gibosa", "Lua cheia", "Minguante gibosa", "Quarto minguante", "Minguante"];

function nextPhase(date, target) {
  const away = t => (Sun.getMoonIllumination(new Date(t)).phase - target + 1.5) % 1 - 0.5;   // -0.5..0.5, 0 at the phase
  const H = 36e5;
  for (let t = +date; ; t += 6 * H) {
    if (away(t) <= 0 && away(t + 6 * H) > 0 && away(t) > -0.25) {
      let lo = t, hi = t + 6 * H;
      while (hi - lo > 6e4) { const m = (lo + hi) / 2; away(m) <= 0 ? lo = m : hi = m; }
      return new Date(hi);
    }
  }
}

export function sky(date, p) {
  const sun = Sun.getTimes(date, p.lat, p.lng, 0, -180), m = Sun.getMoonTimes(date, p.lat, p.lng, -180);
  const i = Sun.getMoonIllumination(date);
  return {dawn: sun.dawn, sunrise: sun.sunrise, sunset: sun.sunset, dusk: sun.dusk, moonrise: m.rise, moonset: m.set,
    phase: i.phase, lit: Math.round(i.fraction * 100), name: PHASES[Math.round(i.phase * 8) % 8],
    full: nextPhase(date, 0.5), fresh: nextPhase(date, 0)};
}

/** Highs and lows of an hourly series: [{t, high, v}]. Swings smaller than `min` are ripples and do not count. */
export function turns(t, v, min = 0.1) {
  const out = [];
  let lo = null, hi = null, up = null;   // up: the direction of the current swing
  v.forEach((x, i) => {
    if (x == null) return;
    if (hi === null || x > v[hi]) hi = i;
    if (lo === null || x < v[lo]) lo = i;
    if (up !== false && v[hi] - x >= min) {
      if (up) out.push({t: t[hi], high: true, v: v[hi]});
      up = false; lo = i;
    } else if (up !== true && x - v[lo] >= min) {
      if (up === false) out.push({t: t[lo], high: false, v: v[lo]});
      up = true; hi = i;
    }
  });
  return out;
}

/** Index of the hour that contains `now`, or -1 when the forecast does not cover it. Times are Unix seconds. */
export const hourIndex = (t, now) => t.findIndex(x => x * 1000 <= now && now < (x + 3600) * 1000);

/** Places of one type inside the radius, nearest first; always at least the `least` nearest. */
export function around(list, p, radius, least = 3) {
  const all = nearest(list, p, list.length);
  return all.slice(0, Math.max(least, all.filter(x => x.km <= radius).length));
}

const WORDS = /[^a-z0-9]+/g, COMMON = /^(pesque|pague|pesqueiro|pesk|camping|centro|lazer|de|do|da|dos|das|e|o)$/;
const words = s => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().split(WORDS).filter(w => w && !COMMON.test(w));
/** Same pond under slightly different names, such as "Pesque Pague Wiest" and "Pesqueiro Wiest". */
export function samePond(a, b) {
  const x = words(a), y = words(b), [few, many] = x.length < y.length ? [x, y] : [y, x];
  return few.length > 0 && few.every(w => many.includes(w));
}
