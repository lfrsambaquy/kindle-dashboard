import {activeRules, areasAt, coastKm, daysSince, hourIndex, inSeason, km, localDay, nearest, sky, turns} from "./lib.js";
import {openMap} from "./map.js";

const $ = id => document.getElementById(id), DAY = 864e5, RECHECK_DAYS = 120;
const saved = {
  get(k, maxAge = Infinity) {
    try { const x = JSON.parse(localStorage.getItem("fish:" + k)); return x && Date.now() - x.at < maxAge ? x.v : null; } catch { return null; }
  },
  set(k, v) { try { localStorage.setItem("fish:" + k, JSON.stringify({at: Date.now(), v})); } catch { /* storage full or blocked */ } }
};
const state = {pos: null, radius: saved.get("radius") || 25, pins: []};
let spots, species, rules, weather, map, run = 0;

/** el("p.note", "text", child, ...): text is always inserted as text, never as HTML. */
function el(tag, ...kids) {
  const [name, ...cls] = tag.split("."), n = document.createElement(name);
  n.className = cls.join(" ");
  n.append(...kids.filter(k => k != null && k !== ""));
  return n;
}
const link = (text, href) => Object.assign(el("a", text), {href, target: "_blank", rel: "noopener"});
const show = (id, ...kids) => $(id).replaceChildren(...kids);
const fmt = opts => { const f = new Intl.DateTimeFormat("en-GB", {timeZone: "America/Sao_Paulo", ...opts}); return d => d ? f.format(d) : "none"; };
const hhmm = fmt({hour: "2-digit", minute: "2-digit"}), dayName = fmt({weekday: "short", day: "numeric", month: "short"});
const COMPASS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"], compass = d => COMPASS[Math.round(d / 45) % 8];
const about = p => ({lat: +p.lat.toFixed(2), lng: +p.lng.toFixed(2)});   // about 1 km: what other services see

async function getJSON(url, seconds = 20) {
  const r = await fetch(url, {signal: AbortSignal.timeout(seconds * 1000)});
  if (!r.ok) throw new Error(r.status);
  return r.json();
}

/** Saved copy when fresh, else the network, else an old saved copy. */
async function cached(key, days, load) {
  const hit = saved.get(key, days * DAY);
  if (hit) return hit;
  try { const v = await load(); saved.set(key, v); return v; }
  catch (e) { const old = saved.get(key); if (old) return old; throw e; }
}

// ---------- weather

async function openMeteo(p) {
  const q = new URLSearchParams({latitude: p.lat, longitude: p.lng, timeformat: "unixtime", timezone: "America/Sao_Paulo", forecast_days: 3,
    hourly: "temperature_2m,precipitation,precipitation_probability,wind_speed_10m,wind_gusts_10m,wind_direction_10m,pressure_msl,cloud_cover"});
  const h = (await getJSON("https://api.open-meteo.com/v1/forecast?" + q)).hourly;
  return {t: h.time, temp: h.temperature_2m, rain: h.precipitation, pop: h.precipitation_probability, wind: h.wind_speed_10m,
    gust: h.wind_gusts_10m, dir: h.wind_direction_10m, hpa: h.pressure_msl, cloud: h.cloud_cover};
}

async function findWeather(p) {
  const s = nearest(spots.filter(x => weather.spots[x.town]), p)[0];
  const from = s && {w: weather.spots[s.town], where: `${s.town}, ${Math.round(s.km)} km away`,
    source: ["WeatherAPI.com", "https://www.weatherapi.com/"], built: weather.built};
  const covers = from && hourIndex(from.w.t, Date.now()) >= 0;
  if (covers && s.km <= 40 && Date.now() / 1000 - weather.built < 12 * 3600) return from;
  try { return {w: await openMeteo(about(p)), where: "this point", source: ["Open-Meteo", "https://open-meteo.com/"], built: Date.now() / 1000}; }
  catch (e) { if (covers && s.km <= 90) return from; throw e; }
}

const tile = (label, value, note) => el("div.tile", el("span", label), el("b", value), el("small", note || ""));

function showWeather({w, where, source, built}) {
  const i = hourIndex(w.t, Date.now()), sum = a => a.reduce((x, y) => x + (y || 0), 0);
  if (i < 0) throw new Error("no current hour");
  const past = Math.max(0, i - 3), change = w.hpa[i] - w.hpa[past];
  const trend = i === past ? "" : Math.abs(change) < 1 ? "Steady" : `${change > 0 ? "Rising" : "Falling"} ${Math.abs(change).toFixed(0)} in ${i - past} h`;
  const rows = [];
  for (let k = i; k < Math.min(i + 24, w.t.length); k += 3)
    rows.push(el("tr", el("th", hhmm(w.t[k] * 1000)), el("td", Math.round(w.temp[k]) + "°"), el("td", `${w.pop[k] ?? 0}%`),
      el("td", `${Math.round(w.wind[k])} ${compass(w.dir[k])}`), el("td", Math.round(w.hpa[k]))));
  show("weather",
    el("div.tiles", tile("Air", Math.round(w.temp[i]) + "°C", `Cloud ${w.cloud[i]}%`),
      tile("Wind", `${Math.round(w.wind[i])} km/h`, `${compass(w.dir[i])}, gusts ${Math.round(w.gust[i])}`),
      tile("Rain, next 6 h", sum(w.rain.slice(i, i + 6)).toFixed(1) + " mm", `Chance ${Math.max(...w.pop.slice(i, i + 6))}%`),
      tile("Pressure", Math.round(w.hpa[i]) + " hPa", trend)),
    el("table", el("thead", el("tr", ...["Time", "Air", "Rain", "Wind km/h", "hPa"].map(x => el("th", x)))), el("tbody", ...rows)),
    el("p.note", weather.sample && source[0] === "WeatherAPI.com" ? "SAMPLE WEATHER, not real. " : "",
      `Forecast for ${where}, updated ${dayName(built * 1000)} ${hhmm(built * 1000)}. `, link(source[0], source[1])));
}

// ---------- moon and sun

function moonPicture(phase) {
  // Drawn as seen from the southern hemisphere: a waxing moon is lit on the left.
  const r = 30, x = r * Math.cos(2 * Math.PI * phase), waxing = phase < .5;
  const lit = `M32 2A${r} ${r} 0 0 ${waxing ? 0 : 1} 32 62A${Math.abs(x)} ${r} 0 0 ${(x > 0) === waxing ? 1 : 0} 32 2`;
  const box = document.createElement("div");
  box.className = "moon";
  box.innerHTML = `<svg viewBox="0 0 64 64" aria-hidden="true"><circle cx="32" cy="32" r="30" class="dark"/><path d="${lit}" class="lit"/></svg>`;
  return box;
}

function showSky(p) {
  const s = sky(new Date(), p);
  show("sky", el("div.moonrow", moonPicture(s.phase), el("div", el("b", s.name), el("span", `${s.lit}% lit`),
      el("span", `Full moon ${dayName(s.full)}`), el("span", `New moon ${dayName(s.fresh)}`))),
    el("div.tiles", tile("First light", hhmm(s.dawn), `Sunrise ${hhmm(s.sunrise)}`), tile("Last light", hhmm(s.dusk), `Sunset ${hhmm(s.sunset)}`),
      tile("Moonrise", hhmm(s.moonrise)), tile("Moonset", hhmm(s.moonset))),
    el("p.note", "Moon phase is a small factor: a large muskie study found about 5% more catches near full and new moon."));
}

// ---------- water: sea near the coast, river flow inland

async function showWater(p, mine) {
  const a = about(p), at = `latitude=${a.lat}&longitude=${a.lng}`;
  if (coastKm(p) <= 15) {
    const h = (await getJSON(`https://marine-api.open-meteo.com/v1/marine?${at}&hourly=sea_level_height_msl,sea_surface_temperature,wave_height&timeformat=unixtime&forecast_days=3`)).hourly;
    const i = hourIndex(h.time, Date.now());
    if (mine !== run) return;
    if (i < 0 || h.wave_height[i] == null) return show("water", el("p.note", "No sea data for this point."));
    const next = turns(h.time, h.sea_level_height_msl).filter(x => x.t * 1000 > Date.now()).slice(0, 4);
    return show("water", el("div.tiles", tile("Sea", `${h.sea_surface_temperature[i]?.toFixed(0) ?? "?"}°C`), tile("Waves", `${h.wave_height[i].toFixed(1)} m`),
        ...next.slice(0, 2).map(x => tile(x.high ? "High water" : "Low water", hhmm(x.t * 1000), `${dayName(x.t * 1000)}, about ${x.v.toFixed(1)} m`))),
      el("p.note", "Tides are small on this coast and wind can matter more. Sea levels come from a model and can be wrong near lagoons. Never use them for navigation. ", link("Open-Meteo", "https://open-meteo.com/")));
  }
  const d = (await getJSON(`https://flood-api.open-meteo.com/v1/flood?${at}&daily=river_discharge&past_days=7&forecast_days=3`)).daily;
  if (mine !== run) return;
  const q = d.river_discharge, now = q[7], before = q[0];
  if (now == null || before == null) return show("water", el("p.note", "No river data for this point."));
  const pct = Math.round((now / before - 1) * 100), size = v => v < 10 ? v.toFixed(1) : Math.round(v).toLocaleString("en-GB");
  show("water", el("div.tiles", tile("River flow", `${size(now)} m³/s`, "Largest river within 5 km"),
      tile("Since last week", before < .05 ? "?" : Math.abs(pct) < 10 ? "Steady" : `${pct > 0 ? "Up" : "Down"} ${Math.abs(pct)}%`),
      tile("In 2 days", q[9] == null ? "?" : `${size(q[9])} m³/s`)),
    el("p.note", "Estimated by a model, not measured. Dams and small streams can differ a lot. ", link("Open-Meteo", "https://open-meteo.com/")));
}

// ---------- rules

function ruleCard(r) {
  const d = el("details." + r.level, el("summary", r.title, r.disputed ? el("em", "Confirm") : ""), el("p", r.text));
  if (r.sources.length) d.append(el("p.note", "Source: ", ...r.sources.flatMap(([n, u], i) => [i ? ", " : "", link(n, u)])));
  return d;
}

async function stateAt(p) {
  const a = about(p);
  try {
    const found = await cached(`state:${a.lat},${a.lng}`, 365, async () => {
      const j = await getJSON(`https://api.gbif.org/v1/geocode/reverse?lat=${a.lat}&lng=${a.lng}`, 10);
      return j.filter(x => x.type === "GADM1" && x.distance === 0).map(x => x.title);
    });
    if (found.length) return found[0];
  } catch { /* offline: decide by distance */ }
  return nearest(spots, p)[0].km < 90 ? "Rio Grande do Sul" : "another area";
}

/** Rules in force at a point today, or null outside Rio Grande do Sul. */
const rulesAt = async p => await stateAt(p) === "Rio Grande do Sul" ? activeRules(rules.rules, areasAt(spots, p), new Date()) : null;

async function showRules(p, mine) {
  const state = await stateAt(p);
  if (mine !== run) return;
  if (state !== "Rio Grande do Sul")
    return show("rules", el("div.banner.stop", `This point is in ${state}. The rules here cover only Rio Grande do Sul: check the local ones before fishing.`));
  const areas = areasAt(spots, p), list = activeRules(rules.rules, areas, new Date());
  const closed = list.some(r => r.from), special = list.some(r => r.areas && !r.from), age = daysSince(rules.checked, Date.now());
  show("rules",
    el(closed ? "div.banner.stop" : special ? "div.banner.check" : "div.banner.ok",
      closed ? "Closed season is on for rivers here. Only limited fishing is allowed."
        : special ? "These lagoons have their own rules, and rivers nearby may be closed. Ask locally first." : "No river closed season is listed here today."),
    areas.length > 1 ? el("p", `You are near a divide between rule areas (${areas.map(a => rules.areas[a]).join("; ")}). The river you fish decides which applies.`)
      : el("p", rules.areas[areas[0]]),
    ...list.filter(r => !r.species).map(ruleCard), ...list.filter(r => r.species).map(ruleCard),
    el(age > RECHECK_DAYS ? "p.note.old" : "p.note", `Checked ${age <= 0 ? "today" : `${age} days ago`}${age > RECHECK_DAYS ? ": too old to trust. " : ". "}`
      + "Mostly from news and guides, not the legal texts. Confirm with the Brigada Militar environmental police (Patram)."));
}

// ---------- fish

async function records(p, radius) {
  const a = {lat: Math.round(p.lat * 20) / 20, lng: Math.round(p.lng * 20) / 20};
  return cached(`fish:${a.lat.toFixed(2)},${a.lng.toFixed(2)},${radius}`, 30, async () => {
    const base = `https://api.gbif.org/v1/occurrence/search?limit=0&facet=speciesKey&facetLimit=100&geoDistance=${a.lat},${a.lng},${radius}km&`
      + species.map(s => "taxonKey=" + s.key).join("&");
    const [all, recent] = await Promise.all([base, `${base}&year=2010,${localDay(new Date()).year}`].map(u => getJSON(u, 30)));
    const count = j => Object.fromEntries((j.facets[0]?.counts || []).map(c => [c.name, c.count]));
    return {all: count(all), recent: count(recent)};
  });
}

function showFish(p, found, inForce) {
  const month = localDay(new Date()).month, noTake = new Set(rules.rules.map(r => r.species).filter(Boolean));
  const here = species.filter(s => found.all[s.key] && (s.water === "fresh" || coastKm(p) <= state.radius))
    .map(s => ({...s, n: found.all[s.key], recent: found.recent[s.key] || 0, now: s.months && inSeason(s.months, month)}));
  const closed = !!inForce?.some(r => r.from);
  const card = s => el("li", el("div", el("b", s.name), el("i", s.sci), s.note ? el("em", s.note) : ""),
    el("div.tags", noTake.has(s.sci) ? el("span.bad", "Do not keep") : closed && s.water === "fresh" ? el("span.bad", "Closed season, limits apply") : s.now ? el("span.good", "Usual season") : el("span", "Off season"),
      el("span", `${s.n} record${s.n > 1 ? "s" : ""}, ${s.recent} since 2010`)),
    s.bait ? el("p", `Best: ${s.when}. ${s.bait}.`) : "");
  const free = here.filter(s => !noTake.has(s.sci)).sort((a, b) => b.now - a.now || b.recent - a.recent || b.n - a.n);
  const banned = here.filter(s => noTake.has(s.sci));
  show("fish", ...(here.length ? [] : [el("p", `No records of the species on our list within ${state.radius} km. Try a wider radius.`)]),
    el("ul", ...free.map(card)), ...(banned.length ? [el("h3", "Release if caught"), el("ul", ...banned.map(card))] : []),
    el("p.note", "Records show where a species was found by scientists and volunteers, not how many there are. Seasons and baits are general guidance. ",
      link("GBIF.org", "https://www.gbif.org/")));
}

// ---------- places

function showPlaces(p) {
  const near = nearest(spots, p, 5), search = q => `https://www.google.com/maps/search/${encodeURIComponent(q)}/@${p.lat.toFixed(3)},${p.lng.toFixed(3)},11z`;
  show("places", el("p.links", ...[["Fish ponds", "pesqueiro pesque e pague"], ["Tackle shops", "loja de pesca"], ["Boat ramps", "rampa de barco"]]
      .map(([t, q]) => link(t, search(q)))),
    el("ul", ...near.map(s => el("li", el("b", s.town), ` ${s.water}, ${Math.round(s.km)} km`))));
}

const KIND = t => t.leisure === "fishing" ? "Fishing spot" : t.shop ? "Tackle shop" : t.man_made === "pier" ? "Pier" : t.leisure === "slipway" ? "Boat ramp"
  : t.waterway ? "River" : "Lake or dam";

async function findPlaces() {
  const p = state.pos, mine = run, r = Math.min(state.radius, 25), a = about(p), here = `(around:${r * 1000},${a.lat},${a.lng})`;
  const btn = $("find"), say = $("found");
  btn.disabled = true; say.textContent = "Searching OpenStreetMap…";
  try {
    const list = await cached(`osm:${a.lat},${a.lng},${r}`, 30, async () => {
      const q = `[out:json][timeout:25];(nwr[leisure=fishing]${here};nwr[shop=fishing]${here};way[natural=water][name]${here};relation[natural=water][name]${here};`
        + `way[waterway=river][name]${here};nwr[man_made=pier]${here};nwr[leisure=slipway]${here};);out tags center 400;`;
      const best = {};
      for (const e of (await getJSON("https://overpass-api.de/api/interpreter?data=" + encodeURIComponent(q), 30)).elements) {
        const c = e.center || e, kind = KIND(e.tags), title = e.tags.name || kind;
        if (c.lat == null) continue;
        const pin = {lat: c.lat, lng: c.lon, title, text: kind, km: km(a, {lat: c.lat, lng: c.lon})};
        const id = e.tags.name ? kind + title : kind + e.id;   // a river comes in many pieces: keep the nearest
        if (!best[id] || pin.km < best[id].km) best[id] = pin;
      }
      return Object.values(best).sort((x, y) => x.km - y.km).slice(0, 60);
    });
    if (mine !== run) return;
    state.pins = [...spotPins(), ...list.map(x => ({...x, kind: "place"}))];
    map.draw(state);
    say.textContent = list.length ? `${list.length} places added to the map in orange. Being on the map does not mean fishing is allowed.` : `Nothing mapped within ${r} km.`;
  } catch {
    if (mine === run) say.textContent = "OpenStreetMap did not answer. Try again in a minute, or use the Google Maps links.";
  } finally { btn.disabled = false; }
}

// ---------- page

const spotPins = () => spots.map(s => ({lat: s.lat, lng: s.lng, title: s.town, text: s.water, kind: "water"}));
const failed = (id, what) => () => show(id, el("p.note", `${what} is not available right now.`));

function load() {
  const p = state.pos, mine = ++run, safe = (id, what, job) => job.catch(e => { console.warn(what, e); if (mine === run) failed(id, what)(); });
  $("empty").hidden = true; $("sheet").hidden = false; $("found").textContent = "";
  const s = nearest(spots, p)[0];
  $("where").textContent = p.town || (s.km < 3 ? `Near ${s.town}` : s.km < 90 ? `${Math.round(s.km)} km from ${s.town}` : `${p.lat.toFixed(2)}, ${p.lng.toFixed(2)}`);
  state.pins = spotPins(); map.draw(state); map.fit(state);
  for (const id of ["rules", "weather", "water", "fish"]) show(id, el("p.note", "Loading…"));
  showSky(p); showPlaces(p);
  safe("rules", "Rules", showRules(p, mine));
  safe("weather", "Weather", findWeather(p).then(x => mine === run && showWeather(x)));
  safe("water", "Water data", showWater(p, mine));
  safe("fish", "Fish data", Promise.all([records(p, state.radius), rulesAt(p)]).then(x => mine === run && showFish(p, ...x)));
}

function go(pos) { state.pos = pos; saved.set("pos", pos); load(); }

function locate() {
  const say = t => { $("status").textContent = t; };
  if (!navigator.geolocation) return say("This browser cannot share its location. Choose a town or tap the map.");
  say("Finding you…");
  navigator.geolocation.getCurrentPosition(
    g => { say(""); $("town").value = ""; go({lat: g.coords.latitude, lng: g.coords.longitude}); },
    e => say(e.code === 1 ? "Location is off for this page. Choose a town or tap the map." : "Could not find you. Choose a town or tap the map."),
    {timeout: 15000, maximumAge: 300000, enableHighAccuracy: true});
}

async function start() {
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(e => console.warn("offline copy", e));
  [spots, species, rules, weather] = await Promise.all([getJSON("spots.json"), getJSON("species.json"), getJSON("rules.json"),
    getJSON("weather.json").catch(() => ({spots: {}, built: 0}))]);
  $("town").append(...[...spots].sort((a, b) => a.town.localeCompare(b.town, "pt")).map(s => new Option(s.town, s.town)));
  $("radius").value = state.radius;
  map = await openMap("map", window.CONFIG?.mapsKey, (lat, lng) => { $("town").value = ""; go({lat, lng}); }, m => { map = m; map.draw(state); if (state.pos) map.fit(state); });
  state.pins = spotPins(); map.draw(state);
  $("me").onclick = $("start").onclick = locate;
  $("find").onclick = findPlaces;
  $("town").onchange = e => { const s = spots.find(x => x.town === e.target.value); if (s) go({lat: s.lat, lng: s.lng, town: s.town}); };
  $("radius").onchange = e => { state.radius = +e.target.value; saved.set("radius", state.radius); if (state.pos) load(); };
  const last = saved.get("pos");
  if (last) { state.pos = last; if (last.town) $("town").value = last.town; load(); }
}

start().catch(e => { console.error(e); $("status").textContent = "The page could not load. Check your connection and reload."; });
