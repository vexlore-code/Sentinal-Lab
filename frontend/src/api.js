async function requestJson(path, options = {}) {
  let response
  try {
    response = await fetch(`/api${path}`, options)
  } catch (error) {
    if (options.signal?.aborted) throw error
    throw new Error('Not available. Check the connection and try again.')
  }
  let body
  try {
    body = await response.json()
  } catch {
    body = null
  }
  if (!response.ok) {
    const message =
      body?.error?.message ||
      body?.message ||
      `The request could not be completed (${response.status}).`
    const error = new Error(message)
    error.status = response.status
    error.code = body?.error?.code || body?.error || 'REQUEST_FAILED'
    error.detail = body?.detail
    throw error
  }
  if (body === null)
    throw new Error('The server returned an unreadable response.')
  return body
}

export function getJson(path, options = {}) {
  return requestJson(path, options)
}
export function postJson(path, body) {
  return requestJson(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  })
}

export const percent = (value, digits = 2) =>
  `${(value * 100).toFixed(digits)}%`
export const times = (value, digits = 2) => `${value.toFixed(digits)}×`
export const count = (value) => value.toLocaleString('en-US')
