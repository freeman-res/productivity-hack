import { useEffect, useRef, useState } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import type { Feature, FeatureCollection, Geometry } from "geojson";
import type { DistrictRow, Scope } from "../data/selectors";
import type { MapMetric } from "../utils/mapScale";
import { differenceColors, groupCoordinates, intervalIndex, mapDomain, mapValue, sequentialColors } from "../utils/mapScale";
import { matchesSearch } from "../utils/search";
import { formatNumber } from "../utils/formatters";
import { categoryLabels, cropLabels } from "../data/types";

type RegionProperties = { shapeName: string; shapeISO?: string };
type Regions = FeatureCollection<Geometry, RegionProperties>;
const tulaView: L.LatLngBoundsExpression = [[53.08, 35.75], [54.88, 38.97]];

export default function GeoMap({ rows, metric, scope, selected, query, onSelect, onGroup }: {
  rows: DistrictRow[]; metric: MapMetric; scope: Scope; selected: string | null;
  query: string; onSelect: (id: string) => void; onGroup: (id: string) => void;
}) {
  const container = useRef<HTMLDivElement>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layerRef = useRef<L.LayerGroup | null>(null);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!container.current) return;
    const map = L.map(container.current, { zoomControl: false, minZoom: 2, maxZoom: 12, worldCopyJump: true });
    L.control.zoom({ position: "bottomright", zoomInTitle: "Приблизить", zoomOutTitle: "Отдалить" }).addTo(map);
    map.fitBounds(tulaView, { padding: [20, 20] });
    map.attributionControl.setPrefix(false);
    map.attributionControl.addAttribution('© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap</a> · geoBoundaries (2017)');
    const markerLayer = L.layerGroup().addTo(map);
    mapRef.current = map;
    layerRef.current = markerLayer;
    setReady(true);
    const controller = new AbortController();
    fetch(`${import.meta.env.BASE_URL}maps/russia-regions.geojson`, { signal: controller.signal })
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
            label.textContent = feature.properties.shapeISO === "RU-TUL" ? "Тульская область" : `${feature.properties.shapeName} · Нет данных`;
            layer.bindTooltip(label, { sticky: true });
          },
        }).addTo(map).bringToBack();
        setError("");
      })
      .catch((reason: unknown) => {
        if (!controller.signal.aborted) setError(reason instanceof Error ? reason.message : "Ошибка загрузки карты");
      });
    return () => { controller.abort(); map.remove(); mapRef.current = null; layerRef.current = null; };
  }, []);

  useEffect(() => {
    const markers = layerRef.current;
    if (!ready || !markers) return;
    markers.clearLayers();
    const domain = mapDomain(rows, metric);
    const palette = metric === "difference" ? differenceColors : sequentialColors;
    for (const group of groupCoordinates(rows)) {
      const first = group[0], value = mapValue(first, metric);
      const isSelected = group.some((row) => row.place.id === selected);
      const match = group.some((row) => !query.trim() || matchesSearch(row.place.name, query));
      const color = group.length > 1 ? "#617368" : value === null || !domain ? "#ffffff" :
        metric === "difference" && value === 0 ? "#ecefe9" : palette[intervalIndex(value, domain)];
      const label = group.length > 1
        ? `${group.length} муниципалитетов в одной точке: ${group.map((r) => r.place.name).join(", ")}`
        : `${first.place.name}, ${cropLabels[scope.crop]}, ${categoryLabels[scope.category]}: ${value === null ? "Нет прогноза" : `${formatNumber(value)} т/га`}`;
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
        info.textContent = `История: ${formatNumber(first.forecast?.history)} · Прогноз: ${formatNumber(first.forecast?.prediction)} т/га`;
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
  }, [ready, rows, metric, scope, selected, query, onSelect, onGroup]);

  return <div className="geo-map-shell">
    <div ref={container} className="geo-map" aria-label="Интерактивная карта регионов России и муниципалитетов" />
    <button type="button" className="map-reset" onClick={() => mapRef.current?.fitBounds(tulaView, { padding: [20, 20] })}>⌖ <span>Тульская область</span></button>
    {error && <p className="map-error" role="alert">{error}. Список муниципалитетов доступен рядом.</p>}
  </div>;
}
