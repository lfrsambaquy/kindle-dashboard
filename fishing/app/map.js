// One small interface over Google Maps (when there is a key) and Leaflet with OpenStreetMap (when there is not).
const COLOR = {water: "#1668a8", place: "#a85a00"};
const RS = {lat: -29.9, lng: -53.3};

function info(pin) {
  const d = document.createElement("div"), b = document.createElement("b"), a = document.createElement("a");
  b.textContent = pin.title;
  a.href = `https://www.google.com/maps/dir/?api=1&destination=${pin.lat},${pin.lng}`;
  a.target = "_blank"; a.rel = "noopener"; a.textContent = "Directions";
  d.className = "info";
  d.append(b, pin.text || "", a);
  return d;
}

function leaflet(box, onTap) {
  const L = window.L, m = L.map(box).setView([RS.lat, RS.lng], 6);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png",
    {maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'}).addTo(m);
  const pins = L.layerGroup().addTo(m), me = L.layerGroup().addTo(m);
  m.on("click", e => onTap(e.latlng.lat, e.latlng.lng));
  return {
    draw(s) {
      pins.clearLayers(); me.clearLayers();
      for (const p of s.pins)
        L.circleMarker([p.lat, p.lng], {radius: 8, color: "#fff", weight: 2, fillColor: COLOR[p.kind], fillOpacity: 1})
          .bindPopup(() => info(p)).addTo(pins);
      if (!s.pos) return;
      L.circle([s.pos.lat, s.pos.lng], {radius: s.radius * 1000, color: "#0b5d57", weight: 2, fillOpacity: .05, interactive: false}).addTo(me);
      L.circleMarker([s.pos.lat, s.pos.lng], {radius: 7, color: "#fff", weight: 3, fillColor: "#c22f21", fillOpacity: 1, interactive: false}).addTo(me);
    },
    fit(s) { m.fitBounds(L.latLng(s.pos.lat, s.pos.lng).toBounds(s.radius * 2000)); }
  };
}

function google(box, onTap) {
  const G = window.google.maps, m = new G.Map(box, {center: RS, zoom: 6, mapTypeId: "hybrid", streetViewControl: false,
    fullscreenControl: false, gestureHandling: "greedy", clickableIcons: false});
  const popup = new G.InfoWindow();
  let drawn = [];
  const dot = (scale, fillColor) => ({path: G.SymbolPath.CIRCLE, scale, fillColor, fillOpacity: 1, strokeColor: "#fff", strokeWeight: 2});
  m.addListener("click", e => { popup.close(); onTap(e.latLng.lat(), e.latLng.lng()); });
  return {
    draw(s) {
      drawn.forEach(x => x.setMap(null));
      drawn = s.pins.map(p => {
        const k = new G.Marker({map: m, position: {lat: p.lat, lng: p.lng}, title: p.title, icon: dot(8, COLOR[p.kind])});
        k.addListener("click", () => { popup.setContent(info(p)); popup.open({map: m, anchor: k}); });
        return k;
      });
      if (!s.pos) return;
      drawn.push(new G.Circle({map: m, center: s.pos, radius: s.radius * 1000, strokeColor: "#fff", strokeWeight: 2, fillOpacity: .05, clickable: false}),
        new G.Marker({map: m, position: s.pos, icon: dot(7, "#c22f21"), clickable: false, zIndex: 9}));
    },
    fit(s) { m.fitBounds(new G.Circle({center: s.pos, radius: s.radius * 1000}).getBounds()); }
  };
}

const loadGoogle = key => new Promise((ok, no) => {
  const s = document.createElement("script");
  window.googleReady = ok;
  s.onerror = no;
  setTimeout(no, 8000);
  s.src = `https://maps.googleapis.com/maps/api/js?key=${encodeURIComponent(key)}&v=weekly&loading=async&callback=googleReady`;
  document.head.append(s);
});

/** Returns {draw(state), fit(state)}. onSwap runs when Google refuses the key and Leaflet takes over. */
export async function openMap(id, key, onTap, onSwap) {
  const fresh = () => {
    const old = document.getElementById(id), box = old.cloneNode(false);
    box.removeAttribute("style"); box.className = "";
    old.replaceWith(box);
    return box;
  };
  if (key) {
    let refused = false;
    window.gm_authFailure = () => { refused = true; onSwap(leaflet(fresh(), onTap)); };
    try {
      await loadGoogle(key);
      if (!refused) return google(fresh(), onTap);
    } catch { console.warn("Google Maps did not load; using OpenStreetMap"); }
  }
  return leaflet(fresh(), onTap);
}
