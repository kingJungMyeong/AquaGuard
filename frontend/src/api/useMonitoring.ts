import { useCallback, useEffect, useState } from 'react'
import type { Species } from '../data/types'
import { fetchCatalog, fetchFarm } from './client'

type Result<T, Key> = { key: Key; data: T; loadedAt: Date } | { key: Key; error: string }

function useRequest<T, Key extends string | number>(
  key: Key | undefined, load: (signal: AbortSignal) => Promise<T>,
) {
  const [latest, setLatest] = useState<Result<T, Key>>()
  useEffect(() => {
    if (key === undefined) return
    const controller = new AbortController()
    load(controller.signal).then(data => {
      if (!controller.signal.aborted) setLatest({ key, data, loadedAt: new Date() })
    }).catch((error: unknown) => {
      if (!controller.signal.aborted) {
        setLatest({ key, error: error instanceof Error ? error.message : '데이터 조회에 실패했습니다.' })
      }
    })
    return () => controller.abort()
  }, [key, load])
  return { current: latest?.key === key ? latest : undefined, latest }
}

export function useMonitoring() {
  const [revision, setRevision] = useState(0)
  const [selection, setSelection] = useState<{ id: string; species?: Species }>()
  const catalogRequest = useRequest(revision, fetchCatalog)
  const catalogResult = catalogRequest.current
  const displayedCatalog = catalogResult ?? catalogRequest.latest
  const catalog = displayedCatalog && 'data' in displayedCatalog ? displayedCatalog.data : undefined
  const farms = catalog?.farms.data
  const activeFarm = farms?.find(item => item.id === selection?.id) ?? farms?.[0]
  const activeId = activeFarm?.id
  const activeSpecies = activeFarm?.id === selection?.id && selection?.species
    ? selection.species : activeFarm?.species

  const loadFarm = useCallback(async (signal: AbortSignal) => {
    if (!activeId || !activeSpecies) throw new Error('양식장과 어종을 선택해 주세요.')
    return fetchFarm(activeId, activeSpecies, signal)
  }, [activeId, activeSpecies])
  const detailsKey = catalogResult && activeId && activeSpecies
    ? JSON.stringify([revision, activeId, activeSpecies]) : undefined
  const detailRequest = useRequest(detailsKey, loadFarm)
  const previousDetails = detailRequest.latest
  // 갱신 중에도 동일한 양식장·어종의 직전 화면과 상담을 유지합니다.
  const keepPrevious = !catalogResult && previousDetails && 'data' in previousDetails
    && previousDetails.data.farm.data.id === activeId && previousDetails.data.risk.data.species === activeSpecies

  return {
    catalog, activeFarm, activeSpecies,
    details: detailRequest.current ?? (keepPrevious ? previousDetails : undefined),
    loadingCatalog: catalogResult === undefined,
    catalogError: catalogResult && 'error' in catalogResult ? catalogResult.error : undefined,
    lastReload: revision > 0 && detailRequest.current && 'data' in detailRequest.current
      && catalogResult && 'loadedAt' in catalogResult ? catalogResult.loadedAt : undefined,
    selectFarm(id: string) {
      if (id !== activeId) setSelection({ id })
    },
    selectSpecies(species: Species) {
      if (activeId) setSelection({ id: activeId, species })
    },
    refresh() {
      setRevision(previous => previous + 1)
    },
  }
}
