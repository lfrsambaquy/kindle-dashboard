import {activeRules, areasAt, around, coastKm, daysSince, hourIndex, inSeason, km, localDay, nearest, samePond, sky, turns} from "./lib.js";
import {openMap} from "./map.js";

const $ = id => document.getElementById(id), DAY = 864e5, RECHECK_DAYS = 120;
const saved = {
  get(k, maxAge = Infinity) {
    try { const x = JSON.parse(localStorage.getItem("pesca:" + k)); return x && Date.now() - x.at < maxAge ? x.v : null; } catch { return null; }
  },
  set(k, v) { try { localStorage.setItem("pesca:" + k, JSON.stringify({at: Date.now(), v})); return true; } catch { return false; } }
};
const state = {pos: null, radius: saved.get("radius") || 50, filter: "all", places: [], extra: [], found: null, force: []};
let ponds, spots, species, rules, weather, map, run = 0;

/** el("p.note", "text", child, ...): text is always inserted as text, never as HTML. */
function el(tag, ...kids) {
  const [name, ...cls] = tag.split("."), n = document.createElement(name);
  n.className = cls.join(" ");
  n.append(...kids.filter(k => k != null && k !== "" && k !== false));
  return n;
}
const link = (text, href, cls = "") => Object.assign(el("a" + cls, text), {href, target: "_blank", rel: "noopener"});
const show = (id, ...kids) => $(id).replaceChildren(...kids);
const fmt = opts => { const f = new Intl.DateTimeFormat("pt-BR", {timeZone: "America/Sao_Paulo", ...opts}); return d => d ? f.format(d) : "não há"; };
const hhmm = fmt({hour: "2-digit", minute: "2-digit"}), dayName = fmt({weekday: "short", day: "numeric", month: "short"});
const num = (v, digits = 0) => v.toLocaleString("pt-BR", {minimumFractionDigits: digits, maximumFractionDigits: digits});
const COMPASS = ["N", "NE", "L", "SE", "S", "SO", "O", "NO"], compass = d => COMPASS[Math.round(d / 45) % 8];
const about = p => ({lat: +p.lat.toFixed(2), lng: +p.lng.toFixed(2)});   // about 1 km: what other services see
const byId = id => species.find(s => s.id === id);
const google = q => "https://www.google.com/maps/search/?api=1&query=" + encodeURIComponent(q);
const route = q => "https://www.google.com/maps/dir/?api=1&destination=" + encodeURIComponent(q);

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
  const from = s && {w: weather.spots[s.town], where: s.km < 3 ? s.town : `${s.town}, a ${num(s.km)} km`,
    source: ["WeatherAPI.com", "https://www.weatherapi.com/"], built: weather.built};
  const covers = from && hourIndex(from.w.t, Date.now()) >= 0;
  if (covers && s.km <= 40 && Date.now() / 1000 - weather.built < 12 * 3600) return from;
  const a = about(p);
  try {
    const x = await cached(`tempo:${a.lat},${a.lng}`, 1 / 24, async () => ({w: await openMeteo(a), built: Date.now() / 1000}));
    if (hourIndex(x.w.t, Date.now()) < 0) throw new Error("old forecast");
    return {...x, where: "este ponto", source: ["Open-Meteo", "https://open-meteo.com/"]};
  } catch (e) { if (covers && s.km <= 90) return from; throw e; }
}

const tile = (label, value, note) => el("div.tile", el("span", label), el("b", value), el("small", note || ""));

function showWeather({w, where, source, built}) {
  const i = hourIndex(w.t, Date.now()), sum = a => a.reduce((x, y) => x + (y || 0), 0);
  if (i < 0) throw new Error("no current hour");
  const rain = sum(w.rain.slice(i, i + 6)), past = Math.max(0, i - 3), change = w.hpa[i] - w.hpa[past];
  const trend = i === past ? "" : Math.abs(change) < 1 ? "Estável" : `${change > 0 ? "Subiu" : "Caiu"} ${num(Math.abs(change))} em ${i - past} h`;
  const rows = [];
  for (let k = i; k < Math.min(i + 24, w.t.length); k += 3)
    rows.push(el("tr", el("th", hhmm(w.t[k] * 1000)), el("td", Math.round(w.temp[k]) + "°"), el("td", `${w.pop[k] ?? 0}%`),
      el("td", `${Math.round(w.wind[k])} ${compass(w.dir[k])}`), el("td", Math.round(w.hpa[k]))));
  const sample = weather.sample && source[0] === "WeatherAPI.com" ? "TEMPO DE EXEMPLO, não é real. " : "";
  show("now", `${sample}${Math.round(w.temp[i])}°C, vento ${Math.round(w.wind[i])} km/h ${compass(w.dir[i])}, `
    + (rain < .1 ? "sem chuva nas próximas 6 h" : `${num(rain, 1)} mm de chuva nas próximas 6 h`));
  show("weather",
    el("div.tiles", tile("Ar", Math.round(w.temp[i]) + "°C", `Nuvens ${w.cloud[i]}%`),
      tile("Vento", `${Math.round(w.wind[i])} km/h`, `${compass(w.dir[i])}, rajadas ${Math.round(w.gust[i])}`),
      tile("Chuva em 6 h", num(rain, 1) + " mm", `Chance ${Math.max(...w.pop.slice(i, i + 6).map(x => x || 0))}%`),
      tile("Pressão", Math.round(w.hpa[i]) + " hPa", trend)),
    el("table", el("thead", el("tr", ...["Hora", "Ar", "Chuva", "Vento km/h", "hPa"].map(x => el("th", x)))), el("tbody", ...rows)),
    el("p.note", sample, `Previsão para ${where}, atualizada ${dayName(built * 1000)} às ${hhmm(built * 1000)}. `, link(...source)));
}

// ---------- moon and sun

function moonPicture(phase) {
  // Drawn as seen from the southern hemisphere: a waxing moon is lit on the left.
  const r = 30, x = r * Math.cos(2 * Math.PI * phase), waxing = phase < .5;
  const lit = `M32 2A${r} ${r} 0 0 ${waxing ? 0 : 1} 32 62A${Math.abs(x)} ${r} 0 0 ${(x > 0) === waxing ? 1 : 0} 32 2`;
  const box = el("div.moon");
  box.innerHTML = `<svg viewBox="0 0 64 64" aria-hidden="true"><circle cx="32" cy="32" r="30" class="dark"/><path d="${lit}" class="lit"/></svg>`;
  return box;
}

function showSky(p) {
  const s = sky(new Date(), p);
  show("sky", el("div.moonrow", moonPicture(s.phase), el("div", el("b", s.name), el("span", `${s.lit}% iluminada`),
      el("span", `Lua cheia: ${dayName(s.full)}`), el("span", `Lua nova: ${dayName(s.fresh)}`))),
    el("div.tiles", tile("Clareia", hhmm(s.dawn), `Sol nasce ${hhmm(s.sunrise)}`), tile("Escurece", hhmm(s.dusk), `Sol se põe ${hhmm(s.sunset)}`),
      tile("Lua nasce", hhmm(s.moonrise)), tile("Lua se põe", hhmm(s.moonset))),
    el("p.note", "A lua pesa pouco: um estudo com 341.959 capturas de muskie achou cerca de 5% a mais perto da lua cheia e da nova. ",
      link("Estudo", "https://www.ncbi.nlm.nih.gov/pmc/articles/PMC4037224/")));
}

// ---------- water: sea near the coast, river flow inland

async function showWater(p, mine) {
  const a = about(p), at = `latitude=${a.lat}&longitude=${a.lng}`, credit = link("Open-Meteo", "https://open-meteo.com/");
  if (coastKm(p) <= 15) {
    const h = (await getJSON(`https://marine-api.open-meteo.com/v1/marine?${at}&hourly=sea_level_height_msl,sea_surface_temperature,wave_height&timeformat=unixtime&forecast_days=3`)).hourly;
    const i = hourIndex(h.time, Date.now());
    if (mine !== run) return;
    if (i < 0 || h.wave_height[i] == null) return show("water", el("p.note", "Sem dados do mar para este ponto."));
    const next = turns(h.time, h.sea_level_height_msl).filter(x => x.t * 1000 > Date.now()).slice(0, 2), sea = h.sea_surface_temperature[i];
    return show("water", el("div.tiles", tile("Mar", sea == null ? "?" : `${num(sea)}°C`), tile("Ondas", `${num(h.wave_height[i], 1)} m`),
        ...next.map(x => tile(x.high ? "Maré alta" : "Maré baixa", hhmm(x.t * 1000), `${dayName(x.t * 1000)}, cerca de ${num(x.v, 1)} m`))),
      el("p.note", "A maré é pequena nesta costa e o vento pode pesar mais. Os níveis vêm de um modelo e erram perto das lagoas. Nunca use para navegar. ", credit));
  }
  const q = (await getJSON(`https://flood-api.open-meteo.com/v1/flood?${at}&daily=river_discharge&past_days=7&forecast_days=3`)).daily.river_discharge;
  if (mine !== run) return;
  const now = q[7], before = q[0], size = v => num(v, v < 10 ? 1 : 0) + " m³/s";
  if (now == null || before == null) return show("water", el("p.note", "Sem dados de rio para este ponto."));
  const pct = Math.round((now / before - 1) * 100);
  show("water", el("div.tiles", tile("Vazão do rio", size(now), "Maior rio em 5 km"),
      tile("Em uma semana", before < .05 ? "?" : Math.abs(pct) < 10 ? "Estável" : `${pct > 0 ? "Subiu" : "Baixou"} ${Math.abs(pct)}%`),
      tile("Daqui a 2 dias", q[9] == null ? "?" : size(q[9]))),
    el("p.note", "Estimativa de um modelo, não é medição. Barragens e arroios podem ser bem diferentes. ", credit));
}

// ---------- rules

function ruleCard(r) {
  const d = el("details.rule." + r.level, el("summary", r.title, r.disputed && el("em", "Confirme")), el("p", r.text));
  if (r.sources.length) d.append(el("p.note", "Fonte: ", ...r.sources.flatMap(([n, u], i) => [i ? ", " : "", link(n, u)])));
  return d;
}

async function stateAt(p) {
  const a = about(p);
  try {
    const found = await cached(`uf:${a.lat},${a.lng}`, 365, async () =>
      (await getJSON(`https://api.gbif.org/v1/geocode/reverse?lat=${a.lat}&lng=${a.lng}`, 10)).filter(x => x.type === "GADM1" && x.distance === 0).map(x => x.title));
    if (found.length) return found[0];
  } catch { /* offline: decide by distance */ }
  return nearest(spots, p)[0].km < 90 ? "Rio Grande do Sul" : "outra região";
}

function showRules(p, uf) {
  const chip = $("season");
  if (uf !== "Rio Grande do Sul") {
    chip.className = "banner check"; chip.textContent = `Fora do RS (${uf}): regras não cobertas`;
    return show("rules", el("div.banner.stop", `Este ponto fica em ${uf}. As regras daqui valem só para o Rio Grande do Sul: confira as locais antes de pescar.`));
  }
  const areas = areasAt(spots, p), list = state.force, closed = list.find(r => r.from), special = list.some(r => r.areas && !r.from);
  const age = daysSince(rules.checked, Date.now()), [m, d] = closed ? closed.to.split("-") : [];
  chip.className = "banner " + (closed ? "stop" : special ? "check" : "ok");
  chip.textContent = closed ? `Rios em defeso até ${d}/${m}. Pesque e pague em geral funciona.`
    : special ? "Lagoas com regras próprias, e rios perto podem estar em defeso. Confirme antes." : "Sem defeso de rios registrado aqui hoje.";
  show("rules", el("p", areas.length > 1 ? `Você está perto da divisa entre áreas (${areas.map(a => rules.areas[a]).join("; ")}). Vale a regra do rio em que você pescar.` : rules.areas[areas[0]]),
    ...list.map(ruleCard),
    el(age > RECHECK_DAYS ? "p.note.old" : "p.note", `Conferido ${age <= 0 ? "hoje" : `há ${age} dias`}${age > RECHECK_DAYS ? ": antigo demais para confiar. " : ". "}`
      + "Vem mais de notícias e guias do que do texto da lei. Confirme com a Patram, da Brigada Militar."));
}

// ---------- places

const key = p => `${p.type}:${p.name}:${p.town || ""}`;
const dist = p => p.km < 1 ? "aqui perto" : `${p.exact ? "" : "cerca de "}${num(p.km)} km`;

function pondCard(p) {
  const today = new Date(new Date().toLocaleString("en-US", {timeZone: "America/Sao_Paulo"})).getDay(), q = `${p.name}, ${p.town}, RS`;
  const status = !p.closed ? null : p.closed.includes(today) ? el("span.bad", "Costuma fechar hoje") : el("span.good", "Costuma abrir hoje");
  const digits = p.phone?.replace(/\D/g, ""), row = (label, value) => el("div.row", el("span", label), value || el("i", "Não encontrado, pergunte ao ligar"));
  const notes = Object.assign(el("textarea"), {value: saved.get("nota:" + key(p)) || "", rows: 2, placeholder: "Preço que me passaram, melhor horário…"});
  const ok = el("small");
  notes.setAttribute("aria-label", `Minhas anotações sobre ${p.name}`);
  notes.oninput = () => { ok.textContent = saved.set("nota:" + key(p), notes.value) ? "Salvo neste aparelho" : "Não foi possível salvar"; };
  return el("details.place.pond", el("summary", el("b", p.name), el("span.sub", `${p.town}, ${dist(p)}`), el("span.tags", status, notes.value && el("span", "Com anotação"))),
    row("Preço", p.price), row("Dias e horário", p.open), row("Regras e dicas", p.rules),
    row("Peixes", p.fish && p.fish.map(id => byId(id).name + (p.sport?.includes(id) ? " (só pesque e solte)" : "")).join(", ")),
    row("Telefone", p.phone), p.addr && row("Endereço", p.addr),
    el("div.actions", p.phone && Object.assign(el("a.btn", "Ligar"), {href: "tel:+55" + digits}), p.wa && link("WhatsApp", "https://wa.me/55" + digits, ".btn"),
      link("Avaliações", google(q), ".btn.alt"), link("Como chegar", route(q), ".btn.alt")),
    el("label", "Minhas anotações", notes, ok),
    el("p.note", p.official ? "Inclui dados do próprio local. " : "Dados de guias, podem estar velhos. ", "Confirme antes de ir. O ponto no mapa é aproximado. Fonte: ",
      ...p.src.flatMap(([n, u], i) => [i ? ", " : "", link(n, u)])));
}

function waterCard(p) {
  const closed = activeRules(rules.rules, [p.rules], new Date()).find(r => r.from);
  return el("details.place." + p.type, el("summary", el("b", p.name), el("span.sub", `${p.town}, ${dist(p)}`),
      el("span.tags", p.type === "mar" ? null : closed ? el("span.bad", "Rios em defeso") : null)),
    el("p", "Ponto de referência na cidade, não um acesso conferido. Veja no mapa onde dá para chegar e pergunte se a pesca é permitida."),
    el("div.actions", link("Ver no Google Maps", google(`${p.name}, ${p.town}, RS`), ".btn.alt"), link("Como chegar", route(`${p.town}, RS`), ".btn.alt")));
}

const extraCard = p => el("details.place." + p.type, el("summary", el("b", p.name), el("span.sub", `${p.sub}, ${dist(p)}`)),
  el("p", "Mapeado por voluntários do OpenStreetMap. Estar no mapa não quer dizer que a pesca é permitida."),
  el("div.actions", link("Ver no Google Maps", google(`${p.lat},${p.lng}`), ".btn.alt"), link("Como chegar", route(`${p.lat},${p.lng}`), ".btn.alt")));

function showPlaces() {
  const p = state.pos, f = state.filter, want = t => f === "all" || f === t, r = state.radius;
  const water = t => around(spots.filter(s => s.kinds.includes(t)).map(s => ({...s, type: t, name: s.water})), p, r, f === t ? 3 : 0)
    .filter(s => f !== "all" || t === "mar" || !s.kinds.includes("mar"));   // a place with sea and river shows once in "Tudo"
  const mapped = state.extra.map(x => ({...x, km: km(p, x)})).filter(x => want(x.type) || (f === "all" && x.type === "other"));
  state.places = [...(want("pond") ? around(ponds.map(x => ({...x, type: "pond"})), p, r) : []), ...(want("rio") ? water("rio") : []),
    ...(want("mar") ? water("mar") : []), ...mapped].sort((a, b) => a.km - b.km);
  show("list", ...state.places.map(x => { const c = x.exact ? extraCard(x) : x.type === "pond" ? pondCard(x) : waterCard(x); c.id = "p:" + key(x); return c; }));
  const inside = state.places.filter(x => x.km <= r).length;
  $("count").textContent = inside ? `${inside} ${inside > 1 ? "lugares" : "lugar"} em até ${r} km` + (state.places.length > inside ? ", e os mais próximos fora do raio" : "")
    : `Nada em até ${r} km. Estes são os mais próximos.`;
  const town = nearest(spots, p)[0].town;
  show("search", el("span", "Procurar no Google Maps:"), ...[["Pesque e pague", "pesque e pague"], ["Loja de pesca", "loja de pesca"], ["Rampa de barco", "rampa para barco"]]
    .map(([t, q]) => link(t, google(`${q} perto de ${town}, RS`), ".btn.alt")));
  map.draw(state);
}

function openPlace(p) {
  const c = $("p:" + key(p));
  if (!c) return;
  c.open = true;
  c.scrollIntoView({block: "start", behavior: "smooth"});
}

const KINDS = [[t => /pesque|pesqueiro/i.test(t.name || ""), "Pesque e pague", "pond"], [t => t.leisure === "fishing", "Local de pesca", "other"],
  [t => t.shop, "Loja de pesca", "other"], [t => t.man_made === "pier", "Trapiche ou píer", "other"], [t => t.leisure === "slipway", "Rampa de barco", "other"],
  [t => t.waterway, "Rio", "rio"], [() => true, "Lago ou barragem", "rio"]];

async function findMore() {
  const p = state.pos, mine = run, r = Math.min(state.radius, 30), a = about(p), here = `(around:${r * 1000},${a.lat},${a.lng})`;
  const btn = $("find"), say = $("found");
  btn.disabled = true; say.textContent = "Procurando no OpenStreetMap…";
  try {
    const list = await cached(`osm:${a.lat},${a.lng},${r}`, 30, async () => {
      const q = `[out:json][timeout:25];(nwr[name~"pesque|pesqueiro",i]${here};nwr[leisure=fishing]${here};nwr[shop=fishing]${here};way[natural=water][name]${here};`
        + `relation[natural=water][name]${here};way[waterway=river][name]${here};nwr[man_made=pier]${here};nwr[leisure=slipway]${here};);out tags center 400;`;
      const best = {};
      for (const e of (await getJSON("https://overpass-api.de/api/interpreter?data=" + encodeURIComponent(q), 30)).elements) {
        const c = e.center || e, [, sub, type] = KINDS.find(([is]) => is(e.tags)), name = e.tags.name || sub;
        if (c.lat == null) continue;
        const x = {lat: c.lat, lng: c.lon, name, sub, type, exact: true, town: "", km: km(a, {lat: c.lat, lng: c.lon})};
        const id = sub + (e.tags.name ? name : e.id);   // a river comes in many pieces: keep the nearest
        if (!best[id] || x.km < best[id].km) best[id] = x;
      }
      return Object.values(best).sort((x, y) => x.km - y.km).slice(0, 60);
    });
    if (mine !== run) return;
    state.extra = list.filter(x => x.type !== "pond" || !ponds.some(k => samePond(k.name, x.name) && km(k, x) < 25));
    showPlaces();
    say.textContent = state.extra.length ? `${state.extra.length} lugares incluídos na lista e no mapa.` : `Nada novo em até ${r} km.`;
  } catch {
    if (mine === run) say.textContent = "O OpenStreetMap não respondeu. Tente em um minuto ou use os botões do Google Maps.";
  } finally { btn.disabled = false; }
}

// ---------- fish

async function records(p, radius) {
  const a = {lat: Math.round(p.lat * 20) / 20, lng: Math.round(p.lng * 20) / 20}, local = species.filter(s => s.native);
  return cached(`peixes:${a.lat.toFixed(2)},${a.lng.toFixed(2)},${radius}`, 30, async () => {
    const base = `https://api.gbif.org/v1/occurrence/search?limit=0&facet=speciesKey&facetLimit=100&geoDistance=${a.lat},${a.lng},${radius}km&`
      + local.map(s => "taxonKey=" + s.key).join("&");
    const [all, recent] = await Promise.all([base, `${base}&year=2010,${localDay(new Date()).year}`].map(u => getJSON(u, 30)));
    const count = j => Object.fromEntries((j.facets[0]?.counts || []).map(c => [c.name, c.count]));
    return {all: count(all), recent: count(recent)};
  });
}

const PREFER = {natural: "Isca natural", artificial: "Isca artificial", ambas: "Natural ou artificial"};

function fishCard(s, tags, where) {
  const row = (label, value) => value && el("div.row", el("span", label), value), month = i => new Date(2026, i - 1, 15).toLocaleDateString("pt-BR", {month: "long"});
  return el("details.fish", el("summary", el("b", s.name), el("span.tags", ...tags, s.prefer && el("span.pill", PREFER[s.prefer]))),
    row("Come", s.eats), row("Melhor isca", s.prefer && {natural: "Natural", artificial: "Artificial", ambas: "As duas funcionam"}[s.prefer]),
    row("Naturais", s.natural), row("Artificiais", s.artificial), row("Como pescar", s.how),
    row("Quando", s.when && `${s.months[0] === 1 && s.months[1] === 12 ? "Ano todo" : `De ${month(s.months[0])} a ${month(s.months[1])}`}, melhor: ${s.when}`),
    row("Onde", where), el("p.note", el("i", s.sci), s.native ? "" : ". Não é nativo do RS: não solte em rios", ". ",
      ...(s.src ? ["Fonte: ", link(...s.src)] : ["Orientação geral, sem estudo local."])));
}

function showFish() {
  const p = state.pos, f = state.filter, month = localDay(new Date()).month, closed = state.force.some(r => r.from), out = [];
  const banned = id => rules.rules.find(r => r.fish === id), season = s => inSeason(s.months, month) ? el("span.good", "Boa época") : el("span", "Fora da época");
  if (f === "all" || f === "pond") {
    const near = around(ponds, p, state.radius), at = id => near.filter(x => x.fish?.includes(id));
    const list = species.filter(s => s.where.includes("pp") && at(s.id).length).sort((a, b) => inSeason(b.months, month) - inSeason(a.months, month) || at(b.id).length - at(a.id).length);
    const unknown = near.filter(x => !x.fish).length;
    out.push(el("h3", "Nos pesque e pague perto"),
      ...list.map(s => fishCard(s, [at(s.id).every(x => x.sport?.includes(s.id)) ? el("span.bad", "Só pesque e solte") : season(s)], at(s.id).map(x => `${x.name} (${x.town})`).join(", "))),
      el("p.note", (list.length ? "" : "Não encontramos a lista de peixes dos locais mais próximos. ") + (unknown ? `${unknown} de ${near.length} locais perto não informam os peixes: ligue para saber.` : "")));
  }
  const coast = coastKm(p) <= state.radius;
  for (const [t, title] of [["rio", "Em rios e lagoas perto"], ["mar", "No mar"]]) {
    if (f !== "all" && f !== t) continue;
    if (t === "mar" && !coast) { if (f === "mar") out.push(el("h3", title), el("p", `O mar fica a ${num(coastKm(p))} km, fora do raio de ${state.radius} km.`)); continue; }
    out.push(el("h3", title));
    if (state.found === "loading") { out.push(el("p.note", "Buscando registros…")); continue; }
    const n = (s, k) => state.found?.[k][s.key] || 0, wild = species.filter(s => s.native && s.where.includes(t) && (!state.found || n(s, "all")));
    const line = s => state.found ? `${n(s, "all")} registro${n(s, "all") > 1 ? "s" : ""} em até ${Math.min(state.radius, 50)} km, ${n(s, "recent")} desde 2010` : "Espécie do RS, sem consulta de registros agora";
    const free = wild.filter(s => !banned(s.id)).sort((a, b) => inSeason(b.months, month) - inSeason(a.months, month) || n(b, "recent") - n(a, "recent") || n(b, "all") - n(a, "all"));
    out.push(...free.map(s => fishCard(s, [t === "rio" && closed ? el("span.bad", "Defeso, com limites") : season(s)], line(s))),
      ...wild.filter(s => banned(s.id)).map(s => fishCard({...s, prefer: "", natural: "", artificial: "", how: banned(s.id).text}, [el("span.bad", "Soltar")], line(s))));
    if (!wild.length) out.push(el("p", "Sem registros das espécies da nossa lista neste raio."));
  }
  if (f !== "pond") out.push(el("p.note", "Registros mostram onde cientistas e voluntários acharam a espécie, não a quantidade de peixes. ", link("GBIF.org", "https://www.gbif.org/")));
  show("fish", ...out);
}

// ---------- page

function tab(name) {
  for (const b of document.querySelectorAll("nav button")) b.dataset.tab === name ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current");
  for (const s of document.querySelectorAll("[data-page]")) s.hidden = s.dataset.page !== name;
  $("filters").hidden = !["where", "fish"].includes(name);
  window.scrollTo(0, 0);
  if (name === "where") map.resize();
}

function filter(f) {
  state.filter = f;
  for (const b of $("filters").children) b.setAttribute("aria-pressed", b.dataset.filter === f);
  if (state.pos) { showPlaces(); showFish(); }
}

function load() {
  const p = state.pos, mine = ++run;
  const safe = (ids, what, job) => job.catch(e => { console.warn(what, e); if (mine === run) for (const id of ids) show(id, el("p.note", `${what}: indisponível agora.`)); });
  $("empty").hidden = true; $("sheet").hidden = false; $("tabs").hidden = false; $("found").textContent = "";
  const s = nearest(spots, p)[0];
  $("where").textContent = p.town || (s.km < 3 ? `Perto de ${s.town}` : s.km < 90 ? `A ${num(s.km)} km de ${s.town}` : `${num(p.lat, 2)}; ${num(p.lng, 2)}`);
  Object.assign(state, {extra: [], found: "loading", force: activeRules(rules.rules, areasAt(spots, p), new Date())});
  for (const id of ["now", "weather", "water"]) show(id, el("span.note", "Carregando…"));
  showPlaces(); map.fit(state); showFish(); showSky(p); showRules(p, "Rio Grande do Sul");
  stateAt(p).then(uf => { if (mine === run && uf !== "Rio Grande do Sul") { state.force = []; showRules(p, uf); showFish(); } });
  safe(["now", "weather"], "Tempo", findWeather(p).then(x => mine === run && showWeather(x)));
  safe(["water"], "Dados da água", showWater(p, mine));
  records(p, Math.min(state.radius, 50)).catch(() => null).then(x => { if (mine === run) { state.found = x; showFish(); } });
}

function go(pos) { state.pos = pos; saved.set("pos", pos); load(); }

function locate() {
  const say = t => { $("status").textContent = t; };
  if (!navigator.geolocation) return say("Este navegador não informa a localização. Escolha uma cidade ou toque no mapa.");
  say("Procurando você…");
  navigator.geolocation.getCurrentPosition(
    g => { say(""); $("town").value = ""; go({lat: g.coords.latitude, lng: g.coords.longitude}); },
    e => say(e.code === 1 ? "A localização está desligada para esta página. Escolha uma cidade ou toque no mapa." : "Não consegui achar você. Escolha uma cidade ou toque no mapa."),
    {timeout: 15000, maximumAge: 300000, enableHighAccuracy: true});
}

async function start() {
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(e => console.warn("offline copy", e));
  [ponds, spots, species, rules, weather] = await Promise.all([..."ponds spots species rules".split(" ").map(f => getJSON(f + ".json")),
    getJSON("weather.json").catch(() => ({spots: {}, built: 0}))]);
  const towns = {};
  for (const x of [...ponds, ...spots]) towns[x.town] = x;   // open water last: its point is the town itself
  $("town").append(...Object.keys(towns).sort((a, b) => a.localeCompare(b, "pt")).map(t => new Option(t, t)));
  $("radius").value = state.radius;
  map = openMap("map", (lat, lng) => { $("town").value = ""; go({lat, lng}); }, openPlace);
  map.draw({places: ponds.map(x => ({...x, type: "pond"}))});
  $("me").onclick = $("start").onclick = locate;
  $("find").onclick = findMore;
  $("town").onchange = e => { const x = towns[e.target.value]; if (x) go({lat: x.lat, lng: x.lng, town: x.town}); };
  $("radius").onchange = e => { state.radius = +e.target.value; saved.set("radius", state.radius); if (state.pos) load(); };
  for (const b of document.querySelectorAll("nav button")) b.onclick = () => tab(b.dataset.tab);
  for (const b of $("filters").children) b.onclick = () => filter(b.dataset.filter);
  $("season").onclick = () => tab("rules");
  $("now").onclick = () => tab("weather");
  const last = saved.get("pos");
  if (last) { state.pos = last; if (last.town) $("town").value = last.town; load(); }
}

start().catch(e => { console.error(e); $("status").textContent = "A página não carregou. Verifique a conexão e recarregue."; });
