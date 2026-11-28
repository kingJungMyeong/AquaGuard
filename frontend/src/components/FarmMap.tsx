import { useEffect, useMemo, useState } from 'react'
import { divIcon, latLngBounds } from 'leaflet'
import type { MultiPolygon } from 'geojson'
import { GeoJSON, MapContainer, Marker, Tooltip, useMap, ZoomControl } from 'react-leaflet'
import type { FarmIdentity, FarmSummary, RiskAssessment, Species } from '../data/types'
import { riskLabels } from '../domain/monitoring'

function Overview({ farms, viewKey }: { farms: readonly FarmSummary[]; viewKey: number }) {
  const map = useMap()
  useEffect(() => {
    function fit() {
      map.invalidateSize()
      map.fitBounds(latLngBounds(farms.map(farm => farm.coordinates)), { padding: [25, 37], maxZoom: 9, animate: false })
    }
    fit()
    const observer = new ResizeObserver(fit)
    observer.observe(map.getContainer())
    return () => observer.disconnect()
  }, [map, farms, viewKey])
  return null
}

export default function FarmMap({ farms, selected, species, assessment, onSelect }: {
  farms: readonly FarmSummary[]
  selected: FarmIdentity
  species: Species
  assessment?: RiskAssessment
  onSelect: (id: string) => void
}) {
  const [land, setLand] = useState<MultiPolygon>()
  const [loadFailed, setLoadFailed] = useState(false)
  const [viewKey, setViewKey] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    fetch(import.meta.env.BASE_URL + 'south-coast.geojson', { signal: controller.signal })
      .then(response => {
        if (!response.ok) throw new Error('지도 배경을 불러오지 못했습니다.')
        return response.json()
      })
      .then(setLand)
      .catch(() => { if (!controller.signal.aborted) setLoadFailed(true) })
    return () => controller.abort()
  }, [])

  const pins = useMemo(() => farms.map(farm => {
    const active = farm.id === selected.id
    const risk = active ? assessment?.risk ?? (species === farm.species ? farm.risk : 'unknown') : farm.risk
    return { farm, risk, active, icon: divIcon({
      className: 'farm-marker',
      html: `<span class="map-pin ${risk} ${active ? 'selected' : ''}"><i></i></span>`,
      iconAnchor: [13, 25], iconSize: [26, 26], tooltipAnchor: [0, -26],
    }) }
  }), [farms, selected.id, species, assessment])

  return <div className="map-frame">
    <MapContainer className="farm-map" center={[34.74, 128]} zoom={8} minZoom={6} maxZoom={12}
      maxBounds={[[32, 124], [38, 132]]} maxBoundsViscosity={1}
      zoomControl={false} attributionControl={false} scrollWheelZoom={false} zoomAnimation={false} fadeAnimation={false}>
      <Overview farms={farms} viewKey={viewKey} />
      <ZoomControl position="bottomright" zoomInTitle="지도 확대" zoomOutTitle="지도 축소" />
      {land && <GeoJSON data={land} style={{ color: '#668e8c', weight: 0.7, fillColor: '#3b6663', fillOpacity: 1, interactive: false }} />}
      {pins.map(({ farm, risk, active, icon }) => <Marker key={farm.id + ':' + risk} position={farm.coordinates}
        title={`${farm.city} · ${riskLabels[risk]}`} alt={`${farm.city} 양식장 선택`}
        zIndexOffset={active ? 800 : 0} icon={icon} eventHandlers={{ click: () => onSelect(farm.id) }}>
        <Tooltip key={active ? 'active' : 'inactive'} direction="top" permanent={active} className="map-tooltip">
          {farm.city}{active ? ' · ' + riskLabels[risk] : ''}
        </Tooltip>
      </Marker>)}
    </MapContainer>
    <button className="map-reset" type="button" onClick={() => setViewKey(key => key + 1)}>전체 위치</button>
    {loadFailed && <span className="map-error" role="status">지도 배경 로딩 실패</span>}
    <div className="map-credit"><a href="https://www.naturalearthdata.com/" target="_blank" rel="noreferrer">Natural Earth 지도</a></div>
  </div>
}
