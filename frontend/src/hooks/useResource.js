import { useCallback, useEffect, useState } from 'react'
import { getJson } from '../api'

export default function useResource(path, refreshKey = 0) {
  const [version, setVersion] = useState(0)
  const requestKey = JSON.stringify([path, refreshKey, version])
  const [state, setState] = useState({
    requestKey: null,
    path: null,
    data: null,
    error: null,
    loading: false,
  })
  const reload = useCallback(() => setVersion((value) => value + 1), [])
  const setData = useCallback(
    (data) => setState({ requestKey, path, data, error: null, loading: false }),
    [requestKey, path],
  )

  useEffect(() => {
    if (!path) return undefined
    const controller = new AbortController()
    setState({ requestKey, path, data: null, error: null, loading: true })
    getJson(path, { signal: controller.signal })
      .then((data) => {
        if (!controller.signal.aborted)
          setState({ requestKey, path, data, error: null, loading: false })
      })
      .catch((error) => {
        if (!controller.signal.aborted)
          setState({ requestKey, path, data: null, error, loading: false })
      })
    return () => controller.abort()
  }, [path, requestKey])

  const current =
    state.requestKey === requestKey
      ? state
      : { path, data: null, error: null, loading: Boolean(path) }
  return { ...current, reload, setData }
}
