<template>
  <div>
    <div class="topbar">
      <div class="brand"><span class="brand-dot"></span>Feeders</div>
      <div class="topbar-right">
        <router-link class="icon-btn" to="/favorites" title="收藏">
          <svg viewBox="0 0 24 24" class="ic"><path d="M19 14c1.49-1.46 3-3.21 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.76 0-3 .5-4.5 2-1.5-1.5-2.74-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4.05 3 5.5l7 7Z"/></svg>
        </router-link>
        <router-link class="icon-btn" to="/settings" title="设置">
          <svg viewBox="0 0 24 24" class="ic"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>
        </router-link>
        <router-link class="icon-btn" to="/feed" title="刷流">
          <svg viewBox="0 0 24 24" class="ic"><path d="M6 4l14 8-14 8z"/></svg>
        </router-link>
      </div>
    </div>

    <div class="page">
      <div class="search">
        <svg viewBox="0 0 24 24" class="ic"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/></svg>
        <input v-model="q" placeholder="搜索标题 / 文件名，回车去刷流" @keyup.enter="searchFeed" />
        <button v-if="q" class="small-btn" @click="q = ''">清除</button>
      </div>

      <div class="section-title">
        视频目录
        <span class="spacer"></span>
        <button class="small-btn" @click="toggleBrowser">{{ browserOpen ? '收起' : '添加目录' }}</button>
      </div>

      <div v-if="browserOpen" class="card browser">
        <div class="crumb-row">
          <button class="crumb" :disabled="!curPath" @click="browseRoot">
            <svg viewBox="0 0 24 24" class="ic"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/></svg>
            授权目录
          </button>
          <template v-for="(seg, i) in crumbs" :key="i">
            <span class="crumb-sep">/</span>
            <button class="crumb" @click="browseTo(i)">{{ seg }}</button>
          </template>
        </div>
        <div v-if="browsing" class="empty" style="padding:24px">读取中…</div>
        <div v-else-if="items.length" class="browse-list">
          <div v-for="it in items" :key="it.host_path" class="browse-row" @click="openDir(it)">
            <span class="browse-icon">
              <svg viewBox="0 0 24 24" class="ic"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/></svg>
            </span>
            <span class="browse-name">{{ it.name }}</span>
            <span class="browse-arrow">›</span>
          </div>
        </div>
        <div v-else class="empty" style="padding:24px">{{ curPath ? '该目录下没有子文件夹' : '还没有授权目录，请先到飞牛「应用设置」里的「目录授权」授权一个视频文件夹' }}</div>
        <div class="browser-actions">
          <button class="ghost-btn" :disabled="!curPath" @click="up">上一级</button>
          <button class="primary-btn" :disabled="!curPath" @click="addCurrent">添加当前目录</button>
        </div>
        <div v-if="sdkAvailable" class="browser-actions" style="margin-top:8px">
          <button class="small-btn" @click="pickWithSdk">用飞牛选择器选择</button>
        </div>
      </div>

      <div v-if="!folders.length" class="empty">还没有目录，点「添加目录」浏览并选择一个视频文件夹</div>
      <div v-for="f in folders" :key="f.id" class="card folder-row">
        <div style="flex:1;min-width:0">
          <div class="name">{{ f.name }} <span style="color:var(--muted);font-weight:400">· {{ f.count }} 个视频</span></div>
          <div class="path">{{ f.host_path }}</div>
          <div v-if="folderScan(f)" class="scan-line" :class="folderScan(f).type">
            <svg v-if="folderScan(f).type === 'running'" viewBox="0 0 24 24" class="ic spin">
              <path d="M12 3a9 9 0 1 0 9 9"/>
            </svg>
            <span>{{ folderScan(f).text }}</span>
          </div>
        </div>
        <button class="small-btn" :disabled="isScanning(f)" @click="scan(f.id)">扫描</button>
        <button class="small-btn danger" @click="remove(f)">删除</button>
      </div>

      <div v-if="authorized && !authorized.unavailable" class="card" style="padding:12px;margin-top:10px">
        <div style="color:var(--muted);font-size:12px">飞牛已授权目录：{{ authorized.paths && authorized.paths.length ? authorized.paths.join('、') : '无' }}</div>
      </div>

      <div class="section-title">仪表盘</div>
      <div class="dash">
        <div class="card stat"><div class="v">{{ stats.total }}</div><div class="k">视频总数</div></div>
        <div class="card stat"><div class="v">{{ fmtDur(stats.duration) }}</div><div class="k">总时长</div></div>
        <div class="card stat"><div class="v">{{ fmtSize(stats.size) }}</div><div class="k">总占用</div></div>
        <div class="card stat"><div class="v">{{ stats.favorites }}</div><div class="k">已收藏</div></div>
        <div class="card stat"><div class="v">{{ stats.folders }}</div><div class="k">目录数</div></div>
      </div>
      <div v-if="resolutions.length" class="card" style="padding:12px 14px;margin-top:10px">
        <div style="font-weight:600;font-size:13px;margin-bottom:4px">分辨率分布</div>
        <div v-for="r in resolutions" :key="r.label" class="dash-bar">
          <span class="lb">{{ r.label }}</span>
          <span class="track"><i :style="{ width: resPct(r.count) + '%' }"></i></span>
          <span class="n">{{ r.count }}</span>
        </div>
      </div>
    </div>
    <div v-if="toast" class="toast">{{ toast }}</div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../api.js'

const router = useRouter()
const folders = ref([])
const stats = ref({ total: 0, duration: 0, size: 0, favorites: 0, folders: 0, resolutions: [] })
const q = ref('')
const authorized = ref(null)
const toast = ref('')
const browserOpen = ref(false)
const curPath = ref('')
const roots = ref([])
const items = ref([])
const browsing = ref(false)
const sdkAvailable = ref(false)
let sdk = null

// 已授权目录作为浏览起点：面包屑只展示授权根以下的部分
const curRoot = computed(() => {
  const p = curPath.value
  if (!p) return ''
  return roots.value
    .filter(r => p === r || p.startsWith(r + '/'))
    .sort((a, b) => b.length - a.length)[0] || ''
})
const crumbs = computed(() => {
  const p = curPath.value
  const base = curRoot.value
  const rel = base ? p.slice(base.length) : p
  return rel.split('/').filter(Boolean)
})

function say(msg) {
  toast.value = msg
  setTimeout(() => { if (toast.value === msg) toast.value = '' }, 2800)
}

async function loadFolders() { folders.value = await api('/folders') }

/* ---------- 扫描状态轮询 ---------- */
let pollTimer = null
const startGuard = {}   // 刚触发扫描、后端还没把状态置为 running 的目录
const prevStates = {}   // 上一次看到的 state，用来捕捉「扫描结束」的瞬间

function isScanning(f) { return !!(f.scan && f.scan.state === 'running') }

function doneText(f, s) {
  if (!s.found) return '扫描完成：没有找到视频文件'
  const parts = []
  if (s.added) parts.push(`新增 ${s.added}`)
  if (s.updated) parts.push(`更新 ${s.updated}`)
  if (s.removed) parts.push(`移除 ${s.removed}`)
  // 找到文件但一条都没入库：多半是已被上级目录收录（host_path 去重）
  if (!parts.length && f.shadowed_by) return `找到 ${s.found} 个视频，已被「${f.shadowed_by}」收录`
  if (!parts.length) return `找到 ${s.found} 个视频，均已在库中`
  return `扫描完成：找到 ${s.found} 个视频` + `（${parts.join('，')}）`
}

function folderScan(f) {
  const s = f.scan || {}
  if (s.state === 'running') {
    const text = s.phase === 'indexing'
      ? `扫描中 · 已处理 ${s.processed || 0}/${s.total ?? s.found ?? 0}`
      : `扫描中 · 已发现 ${s.found || 0} 个视频`
    return { type: 'running', text }
  }
  if (s.state === 'error') return { type: 'err', text: s.error || '扫描失败' }
  if (s.state === 'done') return { type: s.found ? 'ok' : 'warn', text: doneText(f, s) }
  if (f.last_scan_error) return { type: 'err', text: f.last_scan_error }
  if (f.shadowed_by) return { type: 'warn', text: `已被上级目录「${f.shadowed_by}」包含，扫描不会再产生新条目` }
  if (f.last_scan_at) {
    if (f.last_found == null) return { type: 'muted', text: '上次扫描：没有记录结果' }
    const n = f.last_found
    return { type: n ? 'ok' : 'warn', text: n ? `上次扫描：找到 ${n} 个视频` : '上次扫描：没有找到视频文件' }
  }
  return null
}

function markScanning(id) {
  startGuard[id] = Date.now()
  prevStates[id] = 'running'
  const f = folders.value.find(x => x.id === id)
  if (f) f.scan = { state: 'running', phase: 'walking', found: 0, scanned: 0 }
  startPolling()
}
function startPolling() {
  if (!pollTimer) pollTimer = setInterval(pollFolders, 1200)
}
function stopPolling() {
  if (pollTimer) { clearInterval(pollTimer); pollTimer = null }
}
async function pollFolders() {
  let list
  try { list = await api('/folders') } catch { return }
  let finished = ''
  for (const f of list) {
    const g = startGuard[f.id]
    if (g) {
      if (!f.scan || f.scan.state === 'idle') {
        if (Date.now() - g < 8000) f.scan = { state: 'running', phase: 'walking', found: 0, scanned: 0 }
        else delete startGuard[f.id]
      } else {
        delete startGuard[f.id]
      }
    }
    const st = (f.scan || {}).state || 'idle'
    if (prevStates[f.id] === 'running' && st === 'done') finished = `「${f.name}」` + doneText(f, f.scan)
    if (prevStates[f.id] === 'running' && st === 'error') finished = `「${f.name}」扫描失败：${f.scan.error || ''}`
    prevStates[f.id] = st
  }
  folders.value = list
  if (finished) { say(finished); loadStats() }
  if (!list.some(f => isScanning(f))) stopPolling()
}
async function loadAuthorized() {
  try { authorized.value = await api('/folders/authorized') } catch { authorized.value = null }
}
async function loadStats() {
  stats.value = await api('/videos/stats')
}
const resolutions = computed(() => stats.value.resolutions || [])
function resPct(n) {
  const max = Math.max(...resolutions.value.map(r => r.count), 1)
  return Math.round((n / max) * 100)
}
function fmtDur(sec) {
  const s = Math.round(sec || 0)
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60)
  return h ? `${h}h ${m}m` : `${m}m`
}
function fmtSize(bytes) {
  const n = Number(bytes) || 0
  if (n >= 1024 ** 4) return (n / 1024 ** 4).toFixed(2) + ' TB'
  if (n >= 1024 ** 3) return (n / 1024 ** 3).toFixed(1) + ' GB'
  return (n / 1024 ** 2).toFixed(0) + ' MB'
}
function searchFeed() {
  const kw = q.value.trim()
  router.push(kw ? { path: '/feed', query: { q: kw } } : '/feed')
}
async function browse(path = '') {
  browsing.value = true
  try {
    const res = await api('/folders/browse' + (path ? '?path=' + encodeURIComponent(path) : ''))
    curPath.value = res.current || ''
    items.value = res.items || []
    if (!curPath.value) roots.value = items.value.map(it => it.host_path)
  } catch (e) {
    say(e.message)
    items.value = []
  } finally {
    browsing.value = false
  }
}
function openDir(it) { browse(it.host_path) }
function toggleBrowser() {
  browserOpen.value = !browserOpen.value
  if (browserOpen.value && !items.value.length && !browsing.value) browse(curPath.value || '')
}
function browseRoot() { browse('') }
function up() {
  const seg = crumbs.value
  const base = curRoot.value
  if (!seg.length) { browse(''); return }   // 已在授权根：退回授权目录列表
  if (seg.length === 1) { browse(base || ''); return }
  const rel = seg.slice(0, -1).join('/')
  browse(base ? base + '/' + rel : '/' + rel)
}
function browseTo(i) {
  const base = curRoot.value
  const rel = crumbs.value.slice(0, i + 1).join('/')
  browse(base ? base + '/' + rel : '/' + rel)
}

async function addFolder(path) {
  if (!path) return
  try {
    const res = await api('/folders', { method: 'POST', body: { path } })
    say('已添加目录，开始扫描…')
    await loadFolders(); await loadAuthorized(); loadStats()
    if (res && res.id) markScanning(res.id)
  } catch (e) { say(e.message) }
}
function addCurrent() { addFolder(curPath.value) }

async function getSdk() {
  if (sdk) return sdk
  try {
    const mod = await import('@trimjs/web-app')
    const TrimApp = mod.TrimApp || mod.default
    sdk = new TrimApp()
    await sdk.ready?.()
    sdkAvailable.value = !sdk.isStandaloneWeb
  } catch {
    sdk = null
    sdkAvailable.value = false
  }
  return sdk
}
async function pickWithSdk() {
  const s = await getSdk()
  if (!s || !sdkAvailable.value) { say('当前环境不支持飞牛选择器，可在上方浏览选择'); return }
  try {
    const res = await s.pickSharedFile({ title: '选择视频目录', okText: '授权此目录', sidebarGroup: ['myFiles', 'otherShare', 'favorites'] })
    if (res && res.data && res.data.length) for (const p of res.data) await addFolder(p)
    else say('未选择目录')
  } catch (e) { say(e.message) }
}

async function scan(id) {
  try {
    await api(`/folders/${id}/scan`, { method: 'POST' })
    say('开始扫描…')
    markScanning(id)
  } catch (e) { say(e.message) }
}
async function remove(f) {
  if (!confirm(`删除目录索引「${f.name}」？（不会删除原文件）`)) return
  await api(`/folders/${f.id}`, { method: 'DELETE' })
  await loadFolders(); await loadStats()
}

onMounted(async () => {
  try {
    await loadFolders(); await loadStats()
    for (const f of folders.value) prevStates[f.id] = (f.scan || {}).state || 'idle'
    if (folders.value.some(isScanning)) startPolling()
  } catch (e) { say(e.message) }
  loadAuthorized()
  getSdk()
})

onBeforeUnmount(stopPolling)
</script>
