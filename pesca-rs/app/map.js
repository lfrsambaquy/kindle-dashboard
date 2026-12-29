// Leaflet with OpenStreetMap. Free, no key.
const COLOR = {pond: "#b85c00", rio: "#1668a8", mar: "#0c7f8c", other: "#6b5b95"};
const RS = [-29.9, -53.3];

export function openMap(id, onTap, onOpen) {
  const L = window.L, m = L.map(id).setView(RS, 6);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png",
    {maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'}).addTo(m);
  const pins = L.layerGroup().addTo(m), me = L.layerGroup().addTo(m);
  m.on("click", e => onTap(e.latlng.lat, e.latlng.lng));

  function popup(place) {
    const d = document.createElement("div"), b = document.createElement("b"), more = document.createElement("button");
    d.className = "info";
    b.textContent = place.name;
    more.textContent = "Ver detalhes";
    more.onclick = () => { m.closePopup(); onOpen(place); };
    d.append(b, place.town || place.sub || "", more);
    return d;
  }
  return {
    draw({pos, radius, places}) {
      pins.clearLayers(); me.clearLayers();
      for (const p of places)
        L.circleMarker([p.lat, p.lng], {radius: 9, color: "#fff", weight: 2, fillColor: COLOR[p.type], fillOpacity: 1}).bindPopup(() => popup(p)).addTo(pins);
      if (!pos) return;
      L.circle([pos.lat, pos.lng], {radius: radius * 1000, color: "#0b5d57", weight: 2, fillOpacity: .04, interactive: false}).addTo(me);
      L.circleMarker([pos.lat, pos.lng], {radius: 7, color: "#fff", weight: 3, fillColor: "#c22f21", fillOpacity: 1, interactive: false}).addTo(me);
    },
    fit({pos, radius}) { m.invalidateSize(); m.fitBounds(L.latLng(pos.lat, pos.lng).toBounds(radius * 2000)); },
    resize() { m.invalidateSize(); }
  };
}
