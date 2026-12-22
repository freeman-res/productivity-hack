import { useEffect, useRef, useState } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import type { Feature, FeatureCollection, Geometry } from "geojson";
import type { DistrictRow, Scope } from "../data/selectors";
import type { MapMetric } from "../utils/mapScale";
import { shortName } from "../utils/regional";
import { signedMetric, differenceColors, groupCoordinates, intervalIndex, mapDomain, mapValue, sequentialColors } from "../utils/mapScale";
import { matchesSearch } from "../utils/search";
import { formatNumber } from "../utils/formatters";
import { categoryLabels, cropLabels } from "../data/types";

type RegionProperties = { shapeName: string; shapeISO?: string };
type Municipalities = FeatureCollection<Geometry, { id: string | null; district: string }>;
type Regions = FeatureCollection<Geometry, RegionProperties>;
const tulaView: L.LatLngBoundsExpression = [[53.08, 35.75], [54.88, 38.97]];

export default function GeoMap({ region, fixed, rows, metric, scope, selected, query, onSelect, onGroup }: {
  region:string; fixed?: [number,number]; rows: DistrictRow[]; metric: MapMetric; scope: Scope; selected: string | null;
  query: string; onSelect: (id: string) => void; onGroup: (id: string) => void;
}) {
  const container = useRef<HTMLDivElement>(null);
  const view = useRef<L.LatLngBoundsExpression>(tulaView);
  const mapRef = useRef<L.Map | null>(null);
  const layerRef = useRef<L.LayerGroup | null>(null);
  const [areas, setAreas] = useState<Municipalities>();
  const [showLabels, setShowLabels] = useState(true);
  const [expanded, setExpanded] = useState(false);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!container.current) return;
    const map = L.map(container.current, { zoomControl: false, minZoom: 2, maxZoom: 12, zoomSnap: 0.1, worldCopyJump: false });
    L.control.zoom({ position: "bottomright", zoomInTitle: "Приблизить", zoomOutTitle: "Отдалить" }).addTo(map);
    map.fitBounds(view.current, { padding: [20, 20] });
    map.attributionControl.setPrefix(false);
    map.attributionControl.addAttribution('© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap</a> · geoBoundaries (2017)');
    const markerLayer = L.layerGroup().addTo(map);
    mapRef.current = map;
    layerRef.current = markerLayer;
    const observer = new ResizeObserver(() => {
      map.invalidateSize();
      if (map.getSize().x > 0) map.fitBounds(view.current, {padding:[18,18],animate:false});
    });
    observer.observe(container.current);
    setReady(true);
    const controller = new AbortController();
    fetch(region==="TUL" ? `${import.meta.env.BASE_URL}maps/tula.geojson` : "/data/regions/"+region+".geojson", {signal: controller.signal})
      .then(async response => {
        if (!response.ok) throw Error();
        const polygons: Municipalities = await response.json();
        if (!polygons.features?.length) throw Error();
        if (!controller.signal.aborted) {
          view.current = L.geoJSON(polygons).getBounds();
          map.fitBounds(view.current,{padding:[22,22],animate:false});
          setAreas(polygons);
        }
      })
      .catch(() => { if (!controller.signal.aborted) setError("Нет границ районов, показаны точки"); });
    if(region==="TUL") fetch(`${import.meta.env.BASE_URL}maps/russia-regions.geojson`, { signal: controller.signal })
      .then((response) => { if (!response.ok) throw new Error("Карта регионов недоступна"); return response.json() as Promise<Regions>; })
      .then((data) => {
        if (controller.signal.aborted) return;
        if (data.type !== "FeatureCollection" || !data.features.some((f) => f.properties?.shapeISO === "RU-TUL")) throw new Error("Не найдена Тульская область");
        L.geoJSON(data, {
          style: (feature?: Feature<Geometry, RegionProperties>) => feature?.properties?.shapeISO === "RU-TUL"
            ? { color: "#518366", weight: 2, fillColor: "#b9cf9b", fillOpacity: 0.55 }
            : { color: "#b7c9ba", weight: 1, fillColor: "#dce8d8", fillOpacity: 0.65 },
          onEachFeature(feature, layer) {
            const label = document.createElement("span");
            label.textContent = feature.properties.shapeISO === "RU-TUL" ? "Тульская область" : feature.properties.shapeName;
            layer.bindTooltip(label, { sticky: true });
          },
        }).addTo(map).bringToBack();

      })
      .catch((reason: unknown) => {
        if (!controller.signal.aborted) setError(reason instanceof Error ? reason.message : "Ошибка загрузки карты");
      });
    return () => { observer.disconnect(); controller.abort(); map.remove(); mapRef.current = null; layerRef.current = null; };
  }, [region]);

  useEffect(() => {
    const markers = layerRef.current;
    if (!ready || !markers) return;
    markers.clearLayers();
    const domain = fixed ?? mapDomain(rows, metric);
    const palette = signedMetric(metric) ? differenceColors : sequentialColors;
    const map = mapRef.current!;
    const captions: { center:L.LatLng; name:string; number:string; priority:boolean }[] = [];
    const mapped = new Set<string>();
    if (areas && rows.some(r => !r.place.id.startsWith("demo-"))) {
      const byId = new Map(rows.map(row => [row.place.id, row]));
      for (const feature of areas.features) {
        const row = byId.get(feature.properties.id ?? "");
        const value = row ? mapValue(row, metric) : null;
        const name = row?.place.name ?? feature.properties.district;
        const active = row && row.place.id === selected;
        const match = !query.trim() || matchesSearch(name, query);
        const fillColor = value === null || !domain ? "#fff" :
          signedMetric(metric) && value === 0 ? "#ecefe9" : palette[intervalIndex(value, domain)];
        const label = name + " · " + (value === null ? "Нет данных" : formatNumber(value) + " т/га");
        const tooltip = document.createElement("span");
        tooltip.textContent = label;
        const polygon = L.geoJSON(feature, {style: {
          fillColor, color: active ? "#102d25" : "#617368", weight: active ? 3 : 1,
          fillOpacity: match ? 0.95 : 0.28,
        }}).bindTooltip(tooltip, {sticky:true}).addTo(markers);
        if (!row) continue;
        mapped.add(row.place.id);
        if (showLabels && match) {
          const layer = polygon.getLayers()[0];
          if (layer instanceof L.Polygon) captions.push({ center:layer.getCenter(),
            name:shortName(name), number:formatNumber(value), priority:!!active });
        }
        const choose = () => { setExpanded(false); onSelect(row.place.id); };
        polygon.on("click", choose);
        polygon.eachLayer(layer => {
          if (!(layer instanceof L.Path)) return;
          const el = layer.getElement();
          el?.setAttribute("tabindex", "0");
          el?.setAttribute("role", "button");
          el?.setAttribute("aria-label", label);
          el?.addEventListener("keydown", e => {
            if (e instanceof KeyboardEvent && ["Enter", " "].includes(e.key)) { e.preventDefault(); choose(); }
          });
        });
      }
    }
    for (const group of groupCoordinates(rows.filter(row => !mapped.has(row.place.id)))) {
      const first = group[0], value = mapValue(first, metric);
      const isSelected = group.some((row) => row.place.id === selected);
      const match = group.some((row) => !query.trim() || matchesSearch(row.place.name, query));
      const color = group.length > 1 ? "#617368" : value === null || !domain ? "#ffffff" :
        signedMetric(metric) && value === 0 ? "#ecefe9" : palette[intervalIndex(value, domain)];
      const label = group.length > 1
        ? `${group.length} муниципалитетов в одной точке: ${group.map((r) => r.place.name).join(", ")}`
        : `${first.place.name}, ${cropLabels[scope.crop]}, ${categoryLabels[scope.category]}: ${value === null ? "Нет данных" : `${formatNumber(value)} т/га`}`;
      const marker = L.circleMarker([first.place.lat!, first.place.lon!], {
        radius: isSelected ? 11 : group.length > 1 ? 10 : 8,
        color: isSelected ? "#102d25" : "#ffffff", weight: isSelected ? 4 : 2,
        fillColor: color, fillOpacity: match ? 0.95 : 0.35,
      }).addTo(markers);
      if (group.length > 1) {
        L.marker([first.place.lat!, first.place.lon!], {
          interactive: false,
          keyboard: false,
          icon: L.divIcon({ className: "map-cluster-count", html: String(group.length), iconSize: [20, 20], iconAnchor: [10, 10] }),
        }).addTo(markers);
      }
      const tooltip = document.createElement("span");
      tooltip.textContent = label;
      marker.bindTooltip(tooltip, { direction: "top", offset: [0, -8] });
      if (group.length === 1) {
        const popup = document.createElement("div");
        popup.className = "district-popup";
        const title = document.createElement("strong");
        title.textContent = first.place.name;
        const info = document.createElement("p");
        info.textContent = metric === "actual" ? `Факт · ${formatNumber(first.actual)} т/га` : `История: ${formatNumber(first.forecast?.history)} · Прогноз: ${formatNumber(first.forecast?.prediction)} т/га`;
        const button = document.createElement("button");
        button.type = "button";
        button.className = "button";
        button.textContent = "Открыть карточку";
        button.addEventListener("click", () => { marker.closePopup(); onSelect(first.place.id); });
        popup.append(title, info, button);
        marker.bindPopup(popup);
      }
      const activate = () => group.length > 1 ? onGroup(first.place.id) : marker.openPopup();
      if (group.length > 1) marker.on("click", activate);
      const element = marker.getElement();
      if (element) {
        element.setAttribute("tabindex", "0");
        element.setAttribute("role", "button");
        element.setAttribute("aria-label", label);
        element.addEventListener("keydown", (event) => {
          if (event instanceof KeyboardEvent && (event.key === "Enter" || event.key === " ")) { event.preventDefault(); activate(); }
        });
      }
    }
    const labels = L.layerGroup().addTo(markers);
    function drawLabels() {
      labels.clearLayers();
      const bounds: L.Bounds[] = [];
      for (const item of captions.sort((a,b) => Number(b.priority)-Number(a.priority))) {
        const point = map.latLngToContainerPoint(item.center);
        const w = Math.max(30, item.name.length*3.4);
        const box = L.bounds(point.subtract([w,16]), point.add([w,16]));
        if (bounds.some(b => b.intersects(box))) continue;
        bounds.push(box);
        const html = document.createElement("span");
        const number = document.createElement("b");
        number.textContent = item.number;
        html.append(item.name, number);
        L.marker(item.center,{interactive:false,keyboard:false,
          icon:L.divIcon({className:"area-caption",html,iconSize:[2*w,30]})}).addTo(labels);
      }
    }
    drawLabels();
    map.on("zoomend resize",drawLabels);
    return () => { map.off("zoomend resize",drawLabels); };
  }, [fixed, areas, ready, rows, metric, scope, selected, query, onSelect, onGroup, showLabels]);

  useEffect(() => {
    if (!expanded) return;
    const close = (e:KeyboardEvent) => { if (e.key === "Escape") setExpanded(false); };
    window.addEventListener("keydown",close);
    return () => window.removeEventListener("keydown",close);
  },[expanded]);

  return <div className={expanded ? "geo-map-shell expanded" : "geo-map-shell"}>
    <div className="map-tools">
      <button aria-pressed={showLabels} onClick={()=>setShowLabels(!showLabels)}>Подписи</button>
      <button onClick={()=>setExpanded(!expanded)}>{expanded ? "Свернуть" : "На весь экран"}</button>
    </div>
    <div ref={container} className="geo-map" aria-label="Интерактивная карта регионов России и муниципалитетов" />
    <button type="button" className="map-reset" onClick={() => mapRef.current?.fitBounds(view.current, { padding: [20, 20] })}>⌖ <span>Весь регион</span></button>
    {error && <p className="map-error" role="alert">{error}. Список муниципалитетов доступен рядом.</p>}
  </div>;
}
