import React, { useMemo, useState } from 'react';

interface EudrGeoMapProps {
  geojsonText: string;
  areaHa?: number;
  compliantGeometry?: boolean | null;
  officialSatelliteVerified?: boolean;
  satelliteStatus?: string;
}

type LonLat = [number, number];

interface ParsedFeature {
  type: 'Point' | 'Polygon' | 'MultiPolygon' | 'Unknown';
  rings: LonLat[][];
  points: LonLat[];
  error?: string;
}

function parseGeoJson(raw: string): ParsedFeature {
  try {
    const obj = JSON.parse(raw);
    if (!obj || typeof obj !== 'object') {
      return { type: 'Unknown', rings: [], points: [], error: 'GeoJSON inválido.' };
    }
    const geom = obj.type === 'Feature' ? obj.geometry : obj.type === 'FeatureCollection' ? obj.features?.[0]?.geometry : obj;
    if (!geom || !geom.type) {
      return { type: 'Unknown', rings: [], points: [], error: 'Objeto sem campo geometry.type.' };
    }
    if (geom.type === 'Point' && Array.isArray(geom.coordinates) && geom.coordinates.length >= 2) {
      return {
        type: 'Point',
        rings: [],
        points: [[Number(geom.coordinates[0]), Number(geom.coordinates[1])]],
      };
    }
    if (geom.type === 'Polygon' && Array.isArray(geom.coordinates)) {
      const rings: LonLat[][] = geom.coordinates
        .filter((r: unknown) => Array.isArray(r))
        .map((r: any[]) => r.map((pt) => [Number(pt[0]), Number(pt[1])] as LonLat));
      return { type: 'Polygon', rings, points: rings.flat() };
    }
    if (geom.type === 'MultiPolygon' && Array.isArray(geom.coordinates)) {
      const rings: LonLat[][] = [];
      for (const poly of geom.coordinates) {
        if (Array.isArray(poly)) {
          for (const r of poly) {
            if (Array.isArray(r)) {
              rings.push(r.map((pt) => [Number(pt[0]), Number(pt[1])] as LonLat));
            }
          }
        }
      }
      return { type: 'MultiPolygon', rings, points: rings.flat() };
    }
    return {
      type: 'Unknown',
      rings: [],
      points: [],
      error: `Tipo '${String(geom.type)}' não suportado para visualização.`,
    };
  } catch (err: any) {
    return { type: 'Unknown', rings: [], points: [], error: err?.message || 'Erro de sintaxe JSON.' };
  }
}

const EudrGeoMap: React.FC<EudrGeoMapProps> = ({
  geojsonText,
  areaHa,
  compliantGeometry,
  officialSatelliteVerified = false,
  satelliteStatus,
}) => {
  const [zoom, setZoom] = useState<number>(1);
  const parsed = useMemo(() => parseGeoJson(geojsonText), [geojsonText]);

  const width = 460;
  const height = 260;
  const pad = 28;

  const projection = useMemo(() => {
    const valid = parsed.points.filter(([lon, lat]) => Number.isFinite(lon) && Number.isFinite(lat));
    if (valid.length === 0) return null;

    let minLon = Math.min(...valid.map((p) => p[0]));
    let maxLon = Math.max(...valid.map((p) => p[0]));
    let minLat = Math.min(...valid.map((p) => p[1]));
    let maxLat = Math.max(...valid.map((p) => p[1]));

    if (Math.abs(maxLon - minLon) < 1e-6) {
      minLon -= 0.01;
      maxLon += 0.01;
    }
    if (Math.abs(maxLat - minLat) < 1e-6) {
      minLat -= 0.01;
      maxLat += 0.01;
    }

    const midLon = (minLon + maxLon) / 2;
    const midLat = (minLat + maxLat) / 2;
    const halfLon = ((maxLon - minLon) / 2) * (1.25 / zoom);
    const halfLat = ((maxLat - minLat) / 2) * (1.25 / zoom);

    const viewMinLon = midLon - halfLon;
    const viewMaxLon = midLon + halfLon;
    const viewMinLat = midLat - halfLat;
    const viewMaxLat = midLat + halfLat;

    const project = ([lon, lat]: LonLat): [number, number] => {
      const x = pad + ((lon - viewMinLon) / (viewMaxLon - viewMinLon)) * (width - pad * 2);
      const y = height - pad - ((lat - viewMinLat) / (viewMaxLat - viewMinLat)) * (height - pad * 2);
      return [x, y];
    };

    return {
      minLon,
      maxLon,
      minLat,
      maxLat,
      midLon,
      midLat,
      viewMinLon,
      viewMaxLon,
      viewMinLat,
      viewMaxLat,
      project,
    };
  }, [parsed, zoom]);

  const requiresPolygon = (areaHa ?? 0) > 4.0;
  const pointRuleViolation = requiresPolygon && parsed.type === 'Point';

  const strokeColor =
    compliantGeometry === false || pointRuleViolation
      ? '#ef4444'
      : compliantGeometry === true
        ? '#22c55e'
        : '#38bdf8';

  const fillColor =
    compliantGeometry === false || pointRuleViolation
      ? 'rgba(239,68,68,0.22)'
      : compliantGeometry === true
        ? 'rgba(34,197,94,0.22)'
        : 'rgba(56,189,248,0.18)';

  return (
    <div className="border border-border rounded-lg bg-muted/20 p-3 space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="font-semibold text-foreground">Mapa Vetorial EUDR (WGS84)</span>
          <span className="px-2 py-0.5 rounded-full bg-muted text-muted-foreground">
            {parsed.type}
          </span>
          {requiresPolygon && (
            <span
              className={`px-2 py-0.5 rounded-full font-medium ${
                pointRuleViolation ? 'bg-red-500/20 text-red-300' : 'bg-amber-500/20 text-amber-300'
              }`}
            >
              {pointRuleViolation ? 'Violação: >4 ha exige Polígono' : 'Regra >4 ha: Polígono'}
            </span>
          )}
          <span
            className={`px-2 py-0.5 rounded-full font-medium ${
              officialSatelliteVerified
                ? 'bg-emerald-500/20 text-emerald-300'
                : 'bg-zinc-500/20 text-zinc-300'
            }`}
          >
            {officialSatelliteVerified
              ? 'INPE WFS: Verificado'
              : satelliteStatus
                ? `INPE: ${satelliteStatus}`
                : 'INPE: Pendente'}
          </span>
        </div>
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => setZoom((z) => Math.max(0.5, Number((z - 0.25).toFixed(2))))}
            className="px-2 py-0.5 rounded border border-border bg-background hover:bg-muted"
            aria-label="Reduzir zoom"
          >
            −
          </button>
          <span className="w-10 text-center font-mono text-[11px]">{Math.round(zoom * 100)}%</span>
          <button
            type="button"
            onClick={() => setZoom((z) => Math.min(4, Number((z + 0.25).toFixed(2))))}
            className="px-2 py-0.5 rounded border border-border bg-background hover:bg-muted"
            aria-label="Aumentar zoom"
          >
            +
          </button>
          <button
            type="button"
            onClick={() => setZoom(1)}
            className="px-2 py-0.5 rounded border border-border bg-background hover:bg-muted"
          >
            Reset
          </button>
        </div>
      </div>

      {parsed.error || !projection ? (
        <div className="h-[200px] flex items-center justify-center rounded border border-dashed border-border text-xs text-red-300">
          {parsed.error || 'Nenhuma coordenada válida encontrada no GeoJSON.'}
        </div>
      ) : (
        <svg
          viewBox={`0 0 ${width} ${height}`}
          className="w-full h-[220px] rounded border border-border bg-slate-950/80"
          role="img"
          aria-label="Visualização vetorial da geometria GeoJSON EUDR"
        >
          {/* Grade WGS84 */}
          {[0, 0.25, 0.5, 0.75, 1].map((t) => {
            const x = pad + t * (width - pad * 2);
            const y = pad + t * (height - pad * 2);
            const lonLabel = (projection.viewMinLon + t * (projection.viewMaxLon - projection.viewMinLon)).toFixed(4);
            const latLabel = (projection.viewMaxLat - t * (projection.viewMaxLat - projection.viewMinLat)).toFixed(4);
            return (
              <g key={t}>
                <line x1={x} y1={pad} x2={x} y2={height - pad} stroke="rgba(148,163,184,0.16)" strokeWidth="1" />
                <line x1={pad} y1={y} x2={width - pad} y2={y} stroke="rgba(148,163,184,0.16)" strokeWidth="1" />
                {(t === 0 || t === 0.5 || t === 1) && (
                  <>
                    <text x={x} y={height - 8} fill="#94a3b8" fontSize="9" textAnchor="middle" fontFamily="monospace">
                      {lonLabel}
                    </text>
                    <text x={4} y={y + 3} fill="#94a3b8" fontSize="9" fontFamily="monospace">
                      {latLabel}
                    </text>
                  </>
                )}
              </g>
            );
          })}

          {/* Polígonos */}
          {parsed.rings.map((ring, idx) => {
            const pts = ring
              .map((p) => {
                const [px, py] = projection.project(p);
                return `${px.toFixed(1)},${py.toFixed(1)}`;
              })
              .join(' ');
            return (
              <polygon
                key={idx}
                points={pts}
                fill={idx === 0 ? fillColor : 'rgba(15,23,42,0.7)'}
                stroke={strokeColor}
                strokeWidth="2"
              />
            );
          })}

          {/* Vértices / Pontos */}
          {parsed.points.map((p, idx) => {
            const [px, py] = projection.project(p);
            return (
              <circle
                key={`${idx}-${p[0]}-${p[1]}`}
                cx={px}
                cy={py}
                r={parsed.type === 'Point' ? 6 : 2.8}
                fill={strokeColor}
                stroke="#0f172a"
                strokeWidth="1"
              />
            );
          })}
        </svg>
      )}

      {projection && (
        <div className="flex flex-wrap justify-between gap-2 text-[11px] font-mono text-muted-foreground">
          <span>
            Centroide: {projection.midLat.toFixed(5)}°, {projection.midLon.toFixed(5)}°
          </span>
          <span>
            BBox: [{projection.minLon.toFixed(4)}, {projection.minLat.toFixed(4)}] → [{projection.maxLon.toFixed(4)}, {projection.maxLat.toFixed(4)}]
          </span>
          <span>Vértices: {parsed.points.length}</span>
        </div>
      )}
    </div>
  );
};

export default EudrGeoMap;
