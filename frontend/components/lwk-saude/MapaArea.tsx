"use client";

import "leaflet/dist/leaflet.css";
import L from "leaflet";
import { useEffect, useMemo } from "react";
import { Circle, CircleMarker, MapContainer, Marker, TileLayer, Tooltip, useMap } from "react-leaflet";

/** Marcador do centro: ícone próprio (sem as imagens padrão do Leaflet, que quebram no bundler). */
const ICONE_CENTRO = L.divIcon({
  className: "",
  html: '<div style="width:22px;height:22px;border-radius:50%;background:#DC2626;border:3px solid #fff;box-shadow:0 1px 4px rgba(0,0,0,.4)"></div>',
  iconSize: [22, 22],
  iconAnchor: [11, 11],
});

function Enquadrar({ centro, raio, relogio }: { centro: [number, number]; raio: number; relogio?: [number, number] | null }) {
  const mapa = useMap();
  useEffect(() => {
    const limites = L.latLng(centro).toBounds(raio * 2.4);
    if (relogio) limites.extend(relogio);
    mapa.fitBounds(limites, { padding: [16, 16], maxZoom: 18 });
  }, [mapa, centro, raio, relogio]);
  return null;
}

export type PosicaoRelogioMapa = { latitude: number; longitude: number; precisao_m: number | null; em: string; antiga: boolean };

/**
 * Centro arrastável, círculo do raio em escala real (metros) e a última posição do relógio com o círculo de precisão.
 * Tiles do OpenStreetMap (atribuição obrigatória). Uso só no cadastro de áreas (baixo volume).
 */
export default function MapaArea({
  latitude,
  longitude,
  raio,
  relogio,
  aoMover,
}: {
  latitude: number;
  longitude: number;
  raio: number;
  relogio: PosicaoRelogioMapa | null;
  aoMover: (lat: number, lon: number) => void;
}) {
  const centro = useMemo<[number, number]>(() => [latitude, longitude], [latitude, longitude]);
  // Depende dos números (o objeto do relógio é recriado a cada render e reenquadrava o mapa a cada tecla).
  const relLat = relogio?.latitude;
  const relLon = relogio?.longitude;
  const posRelogio = useMemo<[number, number] | null>(() => (relLat != null && relLon != null ? [relLat, relLon] : null), [relLat, relLon]);
  return (
    // isolate: as camadas do Leaflet (z-index 400 a 1000) ficavam por cima do cabeçalho fixo e do menu ao rolar.
    <MapContainer center={centro} zoom={17} scrollWheelZoom={false} className="isolate z-0 h-[320px] w-full rounded-xl" attributionControl>
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">colaboradores do OpenStreetMap</a>'
        url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
        maxZoom={19}
      />
      <Circle center={centro} radius={raio} pathOptions={{ color: "#0F766E", fillColor: "#14B8A6", fillOpacity: 0.18, weight: 2 }} />
      <Marker
        position={centro}
        icon={ICONE_CENTRO}
        draggable
        eventHandlers={{
          dragend: (e) => {
            const p = (e.target as L.Marker).getLatLng();
            aoMover(Number(p.lat.toFixed(6)), Number(p.lng.toFixed(6)));
          },
        }}
      >
        <Tooltip direction="top" offset={[0, -10]}>Centro da área (arraste para ajustar)</Tooltip>
      </Marker>
      {relogio && posRelogio ? (
        <>
          {relogio.precisao_m ? (
            <Circle center={posRelogio} radius={relogio.precisao_m} pathOptions={{ color: "#4F46E5", fillColor: "#818CF8", fillOpacity: 0.15, weight: 1, dashArray: "4 4" }} />
          ) : null}
          <CircleMarker center={posRelogio} radius={7} pathOptions={{ color: "#fff", weight: 2, fillColor: relogio.antiga ? "#9CA3AF" : "#4F46E5", fillOpacity: 1 }}>
            <Tooltip direction="top">Relógio{relogio.antiga ? " (posição desatualizada)" : ""}</Tooltip>
          </CircleMarker>
        </>
      ) : null}
      <Enquadrar centro={centro} raio={raio} relogio={posRelogio} />
    </MapContainer>
  );
}
