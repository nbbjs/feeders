// Token lives in memory only: reload / re-enter => login again.
let token = null
const listeners = new Set()

export function getToken() { return token }
export function setToken(t) { token = t }
export function onUnauthorized(fn) { listeners.add(fn); return () => listeners.delete(fn) }

export function basePath() {
  const p = window.location.pathname
  const m = p.match(/^\/app\/feeders(?=\/|$)/)
  return m ? '/app/feeders' : ''
}

export async function api(path, options = {}) {
  const headers = { ...(options.headers || {}) }
  if (token) headers.Authorization = `Bearer ${token}`
  if (options.body && typeof options.body !== 'string') {
    headers['Content-Type'] = 'application/json'
    options = { ...options, body: JSON.stringify(options.body) }
  }
  const res = await fetch(basePath() + '/api' + path, { ...options, headers })
  if (res.status === 401) {
    token = null
    listeners.forEach(fn => fn())
    throw new Error('未登录')
  }
  if (!res.ok) {
    let msg = `请求失败 (${res.status})`
    try { const j = await res.json(); if (j.detail) msg = typeof j.detail === 'string' ? j.detail : msg } catch {}
    throw new Error(msg)
  }
  return res.json()
}

export function mediaUrl(id, kind = 'stream') {
  return `${basePath()}/api/videos/${id}/${kind}?t=${encodeURIComponent(token || '')}`
}

export async function authStatus() {
  const res = await fetch(basePath() + '/api/auth/status')
  return res.json()
}

export async function login(password) {
  const res = await fetch(basePath() + '/api/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ password })
  })
  if (!res.ok) {
    const j = await res.json().catch(() => ({}))
    throw new Error(j.detail || '登录失败')
  }
  const data = await res.json()
  token = data.token
  return true
}

export function logout() {
  if (token) {
    fetch(basePath() + '/api/auth/logout', { method: 'POST', headers: { Authorization: `Bearer ${token}` } }).catch(() => {})
  }
  token = null
}

export function fmtTime(sec) {
  if (!Number.isFinite(sec) || sec < 0) return '0:00'
  const s = Math.floor(sec % 60), m = Math.floor(sec / 60)
  return `${m}:${String(s).padStart(2, '0')}`
}
