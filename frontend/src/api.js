export async function getJson(path) {
  const response = await fetch(`/api${path}`)
  if (!response.ok) {
    let message = `HTTP ${response.status}`
    try {
      const body = await response.json()
      if (body && body.message) message = `${response.status}: ${body.message}`
      if (body && body.detail) message += ` (${body.detail})`
    } catch {
      // keep the status-only message
    }
    const error = new Error(message)
    error.status = response.status
    throw error
  }
  return response.json()
}

export const percent = (value, digits = 2) =>
  `${(value * 100).toFixed(digits)}%`
export const times = (value, digits = 2) => `${value.toFixed(digits)}×`
export const count = (value) => value.toLocaleString('en-US')
