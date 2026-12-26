export async function request(path, { token, method = 'GET', body } = {}) {
  const headers = { Accept: 'application/json' }
  if (token) headers.Authorization = `Bearer ${token}`
  if (body) headers['Content-Type'] = 'application/json'
  let response
  try {
    response = await fetch(path, { method, headers, body: body ? JSON.stringify(body) : undefined })
  } catch {
    throw new Error('Could not reach the backend. Check that both servers are running.')
  }
  const data = await response.json().catch(() => null)
  if (!response.ok) {
    const message = typeof data?.detail === 'string' ? data.detail : 'Check your input and try again.'
    throw Object.assign(new Error(message), { status: response.status })
  }
  return data
}

export async function uploadDataset(file, token) {
  let response
  try {
    response = await fetch('/api/connections/upload?filename=' + encodeURIComponent(file.name), {
      method: 'POST',
      headers: { Authorization: 'Bearer ' + token, 'Content-Type': 'application/octet-stream', Accept: 'application/json' },
      body: file
    })
  } catch {
    throw new Error('Could not upload the file. Check that both servers are running.')
  }
  const data = await response.json().catch(() => null)
  if (!response.ok) throw Object.assign(new Error(typeof data?.detail === 'string' ? data.detail : 'Upload failed.'), { status: response.status })
  return data
}

export async function downloadResults(result, format, token) {
  let response
  try {
    response = await fetch('/api/exports/' + format, {
      method: 'POST',
      headers: { Authorization: 'Bearer ' + token, 'Content-Type': 'application/json' },
      body: JSON.stringify({ columns: result.columns, rows: result.rows })
    })
  } catch {
    throw new Error('Could not reach the export service.')
  }
  if (!response.ok) {
    const data = await response.json().catch(() => null)
    throw Object.assign(new Error(typeof data?.detail === 'string' ? data.detail : 'Export failed.'), { status: response.status })
  }
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = 'querymind-results.' + format
  anchor.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
