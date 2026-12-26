<template>
  <div class="feed" ref="feedEl">
    <div class="feed-top">
      <div class="brand" style="color:#fff"><span class="brand-dot"></span>Feeders</div>
      <div class="spacer"></div>
      <router-link class="icon-btn" to="/library" title="视频库">
        <svg viewBox="0 0 24 24" class="ic"><path d="M4 6h16M4 12h16M4 18h16"/></svg>
      </router-link>
      <router-link class="icon-btn" to="/favorites" title="收藏">
        <svg viewBox="0 0 24 24" class="ic"><path d="M19 14c1.49-1.46 3-3.21 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.76 0-3 .5-4.5 2-1.5-1.5-2.74-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4.05 3 5.5l7 7Z"/></svg>
      </router-link>
      <router-link class="icon-btn" to="/settings" title="设置">
        <svg viewBox="0 0 24 24" class="ic"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>
      </router-link>
    </div>

    <div class="feed-scroll" ref="scrollEl" v-if="videos.length">
      <div
        v-for="(v, i) in videos"
        :key="v.id"
        class="slide"
        :ref="el => { slideEls[i] = el }"
        @pointerdown="onDown($event, i)"
        @pointermove="onMove($event, i)"
        @pointerup="onUp($event, i)"
        @pointercancel="onCancel($event, i)"
        @contextmenu.prevent
      >
        <video
          :ref="el => { videoEls[i] = el }"
          :poster="posterFor(i)"
          :preload="preloadFor(i)"
          playsinline
          webkit-playsinline
          @click.prevent
          @error="onError(i)"
          @timeupdate="onTime(i)"
          @ended="onEnded(i)"
          @loadedmetadata="onMeta(i)"
          @playing="onPlaying(i)"
        ></video>

        <div class="center-flash" :class="{ show: flash[i] }">
          <svg v-if="flashText[i] === 'play'" viewBox="0 0 24 24" class="ic"><path d="M6 4l14 8-14 8z"/></svg>
          <svg v-else-if="flashText[i] === 'pause'" viewBox="0 0 24 24" class="ic"><path d="M9 5v14M15 5v14"/></svg>
          <svg v-else-if="flashText[i] === 'ff'" viewBox="0 0 24 24" class="ic"><path d="M4 5l8 7-8 7zM13 5l8 7-8 7z"/></svg>
        </div>
        <div
          v-if="seekHud && seekHud.index === i && sprite.meta && spritePoint"
          class="sprite-preview"
          :style="spriteStyle"
        ></div>
        <div v-if="transcoding && active === i" class="seek-hud">转码中，稍候…</div>

        <div class="rail" @pointerdown.stop>
          <button class="rb" :class="{ fav: v.favorite }" @click.stop="toggleFav(i)" title="收藏">
            <svg viewBox="0 0 24 24" class="ic"><path d="M19 14c1.49-1.46 3-3.21 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.76 0-3 .5-4.5 2-1.5-1.5-2.74-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4.05 3 5.5l7 7Z"/></svg>
          </button>
          <button class="rb" @click.stop="openSheet(i)" title="选集">
            <svg viewBox="0 0 24 24" class="ic"><path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/></svg>
          </button>
          <button class="rb" :class="{ on: shuffle }" @click.stop="toggleShuffle()" title="随机播放">
            <svg viewBox="0 0 24 24" class="ic"><path d="M16 3h5v5M4 20 21 3M21 16v5h-5M15 15l6 6M4 4l5 5"/></svg>
          </button>
          <button class="rb speed-btn" :class="{ on: speed !== 1 }" @click.stop="cycleSpeed()" title="倍速">
            <span>×{{ speed }}</span>
          </button>
          <button class="rb" @click.stop="toggleMute()" title="声音">
            <svg v-if="muted" viewBox="0 0 24 24" class="ic"><path d="M11 4.7a.7.7 0 0 0-1.2-.5L6.4 7.6A1.4 1.4 0 0 1 5.4 8H3a1 1 0 0 0-1 1v6a1 1 0 0 0 1 1h2.4a1.4 1.4 0 0 1 1 .4l3.4 3.4a.7.7 0 0 0 1.2-.5zM22 9l-6 6M16 9l6 6"/></svg>
            <svg v-else viewBox="0 0 24 24" class="ic"><path d="M11 4.7a.7.7 0 0 0-1.2-.5L6.4 7.6A1.4 1.4 0 0 1 5.4 8H3a1 1 0 0 0-1 1v6a1 1 0 0 0 1 1h2.4a1.4 1.4 0 0 1 1 .4l3.4 3.4a.7.7 0 0 0 1.2-.5zM16 9a5 5 0 0 1 0 6M19.4 18.4a9 9 0 0 0 0-12.8"/></svg>
          </button>
          <button class="rb" @click.stop="toggleFullscreen()" title="全屏">
            <svg viewBox="0 0 24 24" class="ic"><path d="M8 3H5a2 2 0 0 0-2 2v3M21 8V5a2 2 0 0 0-2-2h-3M3 16v3a2 2 0 0 0 2 2h3M16 21h3a2 2 0 0 0 2-2v-3"/></svg>
          </button>
        </div>

        <div class="feed-bottom">
          <div
            class="progress"
            @pointerdown.stop.prevent="onProgressDown($event, i)"
            @pointermove.stop.prevent="onProgressMove($event, i)"
            @pointerup.stop.prevent="onProgressUp($event, i)"
            @pointercancel.stop.prevent="onProgressCancel($event, i)"
            @click.stop
          ><i :style="{ width: (i === active ? pct : 0) + '%' }"></i></div>
          <div class="feed-title">{{ v.title }}</div>
          <div class="feed-meta">
            {{ fmtTime(i === active ? curTime : 0) }} / {{ fmtTime(v.duration || 0) }}
            <span v-if="v.width"> · {{ v.width }}×{{ v.height }}</span>
          </div>
        </div>
      </div>
    </div>

    <div v-if="!videos.length && !loading" class="empty" :style="{ color: '#9aa0a6', paddingTop: 'calc(72px + env(safe-area-inset-top, 0px))', paddingLeft: '16px', paddingRight: '16px' }">
      没有可播放的视频，请先到「视频库」添加目录
      <div style="margin-top:12px">
        <router-link class="primary-btn" to="/library" style="text-decoration:none">去视频库添加目录</router-link>
      </div>
    </div>

    <div v-if="sheet" class="sheet-mask" @click="sheet = false"></div>
    <div v-if="sheet" class="sheet" @click.stop>
      <div style="display:flex;align-items:center;padding:6px 8px 10px">
        <b>选集</b>
        <span class="spacer"></span>
        <button class="small-btn" @click="sheet = false">关闭</button>
      </div>
      <button
        v-for="v in sheetItems"
        :key="v.id"
        class="sheet-item"
        :class="{ active: v.id === videos[active]?.id }"
        @click="goTo(videos.findIndex(x => x.id === v.id))"
      >{{ v.title }}</button>
    </div>

    <div v-if="toast" class="toast">{{ toast }}</div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted, onBeforeUnmount, nextTick } from 'vue'
import { useRoute } from 'vue-router'
import { api, mediaUrl, fmtTime } from '../api.js'

// 预加载窗口。浏览器同源只有 6 条连接，<video> 同时占用太多会把连接吃光：
// 所以划走的视频只记进度（回来续播）不再留 src/连接，同时只有 active 会整片下载，
// 后面的 +1..+NEXT 只拉元数据（preload=metadata），给 sprite/thumb/进度 等留出余量。
const PREV = 2       // 划走的保留最近 2 条的播放进度（内存记，回来续播）
const NEXT = 3       // 往后预加载 3 条，优先级逐级下降

const route = useRoute()
const feedEl = ref(null)
const scrollEl = ref(null)
const videos = ref([])
const slideEls = []
const videoEls = []
const active = ref(0)
const curTime = ref(0)
const pct = ref(0)
const loading = ref(true)
const speed = ref(1)
const muted = ref(true)
const toast = ref('')
const sheet = ref(false)
const sheetItems = ref([])
const flash = reactive({})
const flashText = reactive({})
const seekHud = ref(null)
const settings = ref({ auto_next: '1', default_speed: '1.0', resume_enabled: '1', shuffle_play: '0', restart_on_revisit: '0' })
const transcoding = ref(false)
const sprite = reactive({ meta: null, url: '' })
const spritePoint = ref(null)
const shuffle = ref(false)
// 分批加载：10 万条也能刷；每页小一点，DOM 和节点更少，预加载窗口不乱抢连接
const PAGE_SIZE = 20
let shuffleSeed = 1
let noMore = false
let loadMoreBusy = false
const loadedIdx = new Set()

let observer = null
let reportTimer = null
let toastTimer = null
let speedBeforeHold = 1
let spriteReqId = -1
const spriteFetched = new Set()

const gest = { downX: 0, downY: 0, downT: 0, startTime: 0, long: null, hold: false, mode: '', target: 0, timer: null, lastTap: 0 }
const scrub = { active: false, pointerId: null, index: -1, bar: null, duration: 0, target: 0 }

function say(msg) {
  toast.value = msg
  clearTimeout(toastTimer)
  toastTimer = setTimeout(() => { if (toast.value === msg) toast.value = '' }, 2000)
}
function flashFor(i, text, ms = 700) {
  flash[i] = true
  flashText[i] = text
  setTimeout(() => { flash[i] = false }, ms)
}

function initObserver() {
  if (observer) observer.disconnect()
  observer = new IntersectionObserver((entries) => {
    for (const e of entries) {
      if (e.isIntersecting && e.intersectionRatio > 0.55) {
        const idx = Number(e.target.dataset.idx)
        if (!Number.isNaN(idx) && idx !== active.value) setActive(idx)
      }
    }
  }, { root: scrollEl.value, threshold: [0.55] })
  slideEls.forEach((el, i) => { if (el) { el.dataset.idx = i; observer.observe(el) } })
}

function clearGesture() {
  clearTimeout(gest.long); gest.long = null
  clearTimeout(gest.timer); gest.timer = null
  gest.mode = ''
  gest.hold = false
  gest.target = 0
}

function stopOthers(idx) {
  videoEls.forEach((el, j) => {
    if (!el || j === idx) return
    if (!el.paused) el.pause()
    if (!el.muted) el.muted = true
  })
}

function playIfActive(idx, el) {
  if (active.value !== idx || !el || !el.paused) return
  el.play().catch(() => {})
}
function armPlay(idx, el) {
  if (active.value !== idx) return
  if (el.readyState >= 2) { playIfActive(idx, el); return }
  el.addEventListener('canplay', () => { if (active.value === idx && el.paused) el.play().catch(() => {}) }, { once: true })
}

async function setActive(idx) {
  const prev = active.value
  if (prev !== idx) {
    const oldEl = videoEls[prev]
    if (oldEl) {
      oldEl.pause()
      const pos = oldEl.currentTime
      const oldV = videos.value[prev]
      // 记到内存里，滑回来能续播（后端进度也照常上报）
      if (oldV && Number.isFinite(pos) && pos > 0) oldV.position = pos
      reportProgress(prev, pos, oldEl.duration)
    }
    // 划走就释放 src / 连接：不再保留缓冲，否则旧元素会把同源 6 条连接占满（滑几条后就加载不动）
    releaseSrc(prev)
    loadedIdx.delete(prev)
  }
  active.value = idx
  curTime.value = 0
  pct.value = 0
  clearGesture()
  cancelProgressScrub()
  seekHud.value = null
  spritePoint.value = null
  // 只有当前这一条可以出声，其它一律暂停 + 静音（防止旧视频在后台继续播）
  stopOthers(idx)
  const v = videos.value[idx]
  const el = videoEls[idx]
  if (!el || !v) return
  // 先把 preload 提回 auto 再挂 src：Vue 的 :preload 绑定要到 nextTick 才 patch，
  // 晚一步的话 Chrome 会按旧的 metadata 起下载
  el.preload = 'auto'
  if (!el.src) el.src = mediaUrl(v.id, 'stream')
  el.playbackRate = speed.value
  el.volume = 1
  el.muted = muted.value
  if (settings.value.restart_on_revisit === '1') {
    // 重复刷到时从头播放
    try { el.currentTime = 0 } catch {}
  } else if (settings.value.resume_enabled === '1' && v.position > 3 && v.duration && v.position < v.duration - 3) {
    const seek = () => {
      if (active.value !== idx) return
      if (Math.abs(el.currentTime - v.position) < 1) return
      try { el.currentTime = v.position } catch {}
    }
    if (el.readyState >= 1) seek()
    else el.addEventListener('loadedmetadata', seek, { once: true })
  }
  armPlay(idx, el)
  syncWindow()
  loadSprite(idx)
  prefetchSprites(idx)
  if (idx >= videos.value.length - 8) appendPage()
}

function loadSrc(i) {
  const v = videos.value[i]
  const el = videoEls[i]
  if (v && el && !el.src) el.src = mediaUrl(v.id, 'stream')
}
function releaseSrc(i) {
  const el = videoEls[i]
  if (!el || !el.src) return
  el.pause()
  el.muted = true
  el.removeAttribute('src')
  el.load()
}
// 分级预加载：只有当前这条 auto（整片连续缓冲）；+1..+NEXT 一律只拉元数据，
// 不提前整片下载（否则大文件会把手机带宽和同源连接全占死）。切为 active 后
// 浏览器会从已拉到的位置继续连续发 Range 请求，不会重新下载、也不会断档。
function preloadFor(i) {
  const d = i - active.value
  if (d === 0) return 'auto'
  if (d > 0 && d <= NEXT) return 'metadata'
  return 'none'
}
// 只有当前和下一条拿封面（缩略图也占连接），别的一次不发
function posterFor(i) {
  const v = videos.value[i]
  if (!v) return undefined
  const d = i - active.value
  return d === 0 || d === 1 ? mediaUrl(v.id, 'thumb') : undefined
}
// 当前视频真正开始播放后，才给后面的预加载挂 src，保证首帧不抢带宽
let preloadArmed = false
function onPlaying(i) {
  if (i !== active.value) return
  if (!preloadArmed) { preloadArmed = true; syncWindow() }
}
function syncWindow() {
  const a = active.value
  if (a < 0) return
  const hi = Math.min(videos.value.length - 1, a + NEXT)
  // 只有 active 和它前面的 NEXT 条可以有 src；划走的一律释放连接（进度已另存）
  const want = new Set([a])
  for (let i = a + 1; i <= hi; i += 1) want.add(i)
  for (const i of Array.from(loadedIdx)) {
    if (!want.has(i)) { releaseSrc(i); loadedIdx.delete(i) }
  }
  // 1) 当前这条最先挂 src
  if (!loadedIdx.has(a)) { loadSrc(a); loadedIdx.add(a) }
  // 2) 后面的预加载：等当前视频能播了再挂，按 +1 → +NEXT 顺序铺开（只拉元数据）
  if (preloadArmed) {
    for (let i = a + 1; i <= hi; i += 1) {
      if (!loadedIdx.has(i)) { loadSrc(i); loadedIdx.add(i) }
    }
  }
}

function onMeta(i) {
  if (i !== active.value) return
  const el = videoEls[i]
  const v = videos.value[i]
  if (v && !v.duration && el && el.duration) v.duration = el.duration
}
function onTime(i) {
  if (i !== active.value) return
  const el = videoEls[i]
  if (!el) return
  curTime.value = el.currentTime
  const d = el.duration || videos.value[i]?.duration || 0
  pct.value = d ? Math.min(100, (el.currentTime / d) * 100) : 0
}
function onEnded(i) {
  if (i !== active.value) return
  if (settings.value.auto_next === '1' && i + 1 < videos.value.length) goTo(i + 1)
}
function reportProgress(i, pos, dur) {
  const v = videos.value[i]
  if (!v || !Number.isFinite(pos) || pos < 1) return
  api(`/videos/${v.id}/progress`, { method: 'POST', body: { position: pos, duration: Number.isFinite(dur) ? dur : null } }).catch(() => {})
}

/* ---------- 雪碧图（进度预览） ---------- */
async function loadSprite(idx) {
  const v = videos.value[idx]
  spriteReqId = v ? v.id : -1
  sprite.meta = null
  sprite.url = ''
  spritePoint.value = null
  if (!v) return
  // 后端在后台抽帧，第一次常返回 404：隔一会儿重试，拿到就用
  for (const delay of [0, 1200, 2000, 2500]) {
    if (spriteReqId !== v.id) return
    if (delay) await new Promise(r => setTimeout(r, delay))
    if (spriteReqId !== v.id) return
    try {
      const meta = await api(`/videos/${v.id}/sprite.json`)
      if (spriteReqId !== v.id) return
      sprite.meta = meta
      sprite.url = mediaUrl(v.id, 'sprite')
      return
    } catch { /* 还没生成好 */ }
  }
}
function prefetchSprites(idx) {
  for (const j of [idx + 1, idx + 2]) {
    const v = videos.value[j]
    if (!v || spriteFetched.has(v.id)) continue
    spriteFetched.add(v.id)
    api(`/videos/${v.id}/sprite.json`).catch(() => {})
  }
}
function spriteAt(pos) {
  const m = sprite.meta
  if (!m || !m.interval || !m.count) return null
  const k = Math.min(m.count - 1, Math.max(0, Math.floor(pos / m.interval)))
  const col = k % m.cols
  const row = Math.floor(k / m.cols)
  return { bx: -col * m.cell_w, by: -row * m.cell_h, bw: m.cols * m.cell_w, bh: m.rows * m.cell_h }
}
const spriteStyle = computed(() => {
  const p = spritePoint.value
  if (!p) return {}
  return {
    backgroundImage: `url(${sprite.url})`,
    backgroundPosition: `${p.bx}px ${p.by}px`,
    backgroundSize: `${p.bw}px ${p.bh}px`
  }
})

/* ---------- 转码兜底 ---------- */
async function waitTranscode(i) {
  const v = videos.value[i]
  const el = videoEls[i]
  if (!v || !el) return
  for (let n = 0; n < 120; n += 1) {
    let st
    try { st = await api(`/videos/${v.id}/playback`) } catch { break }
    if (st.ready && st.mode === 'done') {
      transcoding.value = false
      if (active.value !== i) return
      el.src = mediaUrl(v.id, 'transcode')
      el.play().catch(() => {})
      return
    }
    if (st.mode === 'failed') { transcoding.value = false; say(st.reason || '转码失败'); return }
    if (st.mode === 'disabled') { transcoding.value = false; say('转码未开启'); return }
    transcoding.value = true
    if (active.value !== i) { transcoding.value = false; return }
    await new Promise(r => setTimeout(r, 5000))
  }
  transcoding.value = false
  say('转码等待超时')
}
async function onError(i) {
  const v = videos.value[i]
  const el = videoEls[i]
  if (!v || !el || el.dataset.transTried) return
  let st
  try { st = await api(`/videos/${v.id}/playback`) } catch { return }
  if (st.mode === 'disabled') { say(st.reason || '该视频浏览器无法播放'); return }
  if (st.mode !== 'direct') {
    el.dataset.transTried = '1'
    await waitTranscode(i)
  }
}

/* ---------- 手势 ---------- */
function onDown(e, i) {
  if (i !== active.value) return
  if (e.target.closest?.('.rail') || e.target.closest?.('a') || e.target.closest?.('.progress')) return
  clearGesture()
  gest.downX = e.clientX
  gest.downY = e.clientY
  gest.downT = performance.now()
  const el = videoEls[i]
  gest.startTime = el ? el.currentTime : 0
  gest.long = setTimeout(() => {
    if (gest.mode === '') {
      gest.hold = true
      speedBeforeHold = speed.value
      if (el) el.playbackRate = 2
      flashFor(i, 'ff', 900)
    }
  }, 320)
}
function onMove(e, i) {
  if (i !== active.value || gest.hold) return
  const dx = e.clientX - gest.downX
  const dy = e.clientY - gest.downY
  if (gest.mode === '' && Math.abs(dx) > 14 && Math.abs(dx) > Math.abs(dy) * 1.2) {
    // 全屏任意位置左右滑都能拖进度（不再限制底部 64px 的“进度条区”）
    gest.mode = 'seek'
    clearTimeout(gest.long); gest.long = null
  }
  if (gest.mode === 'seek') {
    const el = videoEls[i]
    const d = (el && el.duration) || videos.value[i]?.duration || 0
    const span = Math.min(d || 60, 180)
    const delta = (dx / (scrollEl.value?.clientWidth || window.innerWidth)) * Math.max(span, 20)
    gest.target = Math.max(0, Math.min(d || 1e9, gest.startTime + delta))
    seekHud.value = { index: i, text: `${fmtTime(gest.target)}  ${delta >= 0 ? '+' : ''}${Math.round(delta)}s` }
    spritePoint.value = spriteAt(gest.target)
  }
}
function onUp(e, i) {
  clearTimeout(gest.long); gest.long = null
  if (i !== active.value) { clearGesture(); return }
  const el = videoEls[i]
  if (gest.hold) {
    gest.hold = false
    speed.value = speedBeforeHold
    if (el) el.playbackRate = speed.value
    return
  }
  if (gest.mode === 'seek') {
    gest.mode = ''
    const t = gest.target
    seekHud.value = null
    spritePoint.value = null
    if (el && Number.isFinite(t)) {
      try { el.currentTime = t } catch {}
      curTime.value = t
    }
    return
  }
  gest.mode = ''
  if (performance.now() - gest.downT > 600) return
  const now = performance.now()
  if (now - gest.lastTap < 300) {
    gest.lastTap = 0
    clearTimeout(gest.timer); gest.timer = null
    toggleFav(i)
    return
  }
  gest.lastTap = now
  clearTimeout(gest.timer)
  gest.timer = setTimeout(() => {
    gest.timer = null
    // 已经划到别的视频了就别再动旧的那条
    if (active.value !== i) return
    const v = videoEls[i]
    if (!v) return
    if (v.paused) { v.play().catch(() => {}); flashFor(i, 'play') }
    else { v.pause(); flashFor(i, 'pause') }
  }, 270)
}
function onCancel(e, i) {
  clearTimeout(gest.long); gest.long = null
  if (gest.hold) {
    gest.hold = false
    speed.value = speedBeforeHold
    const el = videoEls[i]
    if (el) el.playbackRate = speed.value
  }
  gest.mode = ''
  seekHud.value = null
  spritePoint.value = null
}

/* ---------- 底部进度条：点击/拖动跳转 ---------- */
function progressDuration(i) {
  const el = videoEls[i]
  const raw = (el && Number.isFinite(el.duration) && el.duration > 0) ? el.duration : Number(videos.value[i]?.duration)
  return Number.isFinite(raw) && raw > 0 ? raw : 0
}
function progressTarget(e, i) {
  const rect = scrub.bar?.getBoundingClientRect()
  const width = rect?.width || 0
  if (!width || !scrub.duration) return 0
  const ratio = Math.max(0, Math.min(1, (e.clientX - rect.left) / width))
  return ratio * scrub.duration
}
function applyProgressPreview(e, i) {
  const target = progressTarget(e, i)
  scrub.target = target
  const ratio = scrub.duration ? target / scrub.duration : 0
  curTime.value = target
  pct.value = ratio * 100
  seekHud.value = { index: i, text: fmtTime(target) }
  spritePoint.value = spriteAt(target)
}
function onProgressDown(e, i) {
  if (i !== active.value) return
  if (e.pointerType === 'mouse' && e.button !== 0) return
  const d = progressDuration(i)
  if (!d) return
  cancelProgressScrub()
  clearGesture()
  const bar = e.currentTarget
  try { bar.setPointerCapture?.(e.pointerId) } catch {}
  scrub.active = true
  scrub.pointerId = e.pointerId
  scrub.index = i
  scrub.bar = bar
  scrub.duration = d
  scrub.target = 0
  applyProgressPreview(e, i)
}
function onProgressMove(e, i) {
  if (!scrub.active || scrub.index !== i || e.pointerId !== scrub.pointerId) return
  applyProgressPreview(e, i)
}
function onProgressUp(e, i) {
  if (!scrub.active || scrub.index !== i || e.pointerId !== scrub.pointerId) return
  applyProgressPreview(e, i)
  const target = scrub.target
  const d = progressDuration(i) || scrub.duration
  const el = videoEls[i]
  releaseProgressPointer()
  seekHud.value = null
  spritePoint.value = null
  if (el && d > 0) {
    const t = Math.max(0, Math.min(d, target))
    try { el.currentTime = t } catch {}
    curTime.value = t
    pct.value = d ? (t / d) * 100 : 0
  }
}
function onProgressCancel(e, i) {
  if (!scrub.active || scrub.index !== i) return
  cancelProgressScrub()
}
function releaseProgressPointer() {
  const bar = scrub.bar
  const pointerId = scrub.pointerId
  if (bar && pointerId != null) {
    try {
      if (!bar.hasPointerCapture || bar.hasPointerCapture(pointerId)) bar.releasePointerCapture(pointerId)
    } catch {}
  }
  scrub.active = false
  scrub.pointerId = null
  scrub.index = -1
  scrub.bar = null
  scrub.duration = 0
  scrub.target = 0
}
function cancelProgressScrub() {
  if (!scrub.active) return
  const i = scrub.index
  const el = videoEls[i]
  releaseProgressPointer()
  seekHud.value = null
  spritePoint.value = null
  if (el) {
    const d = (el && Number.isFinite(el.duration) && el.duration > 0) ? el.duration : Number(videos.value[i]?.duration) || 0
    const t = el.currentTime || 0
    curTime.value = t
    pct.value = d ? (t / d) * 100 : 0
  }
}

/* ---------- 按钮动作 ---------- */
async function toggleFav(i) {
  const v = videos.value[i]
  if (!v) return
  const next = !v.favorite
  v.favorite = next
  try {
    await api(`/videos/${v.id}/favorite`, { method: 'POST', body: { favorite: next } })
  } catch (e) {
    v.favorite = !next
    say(e.message)
  }
}
function listParams(offset) {
  const p = new URLSearchParams({ limit: String(PAGE_SIZE), offset: String(offset) })
  if (route.query.favorites === '1') p.set('favorite', '1')
  if (route.query.folder) p.set('folder_id', route.query.folder)
  if (route.query.q) p.set('q', route.query.q)
  if (shuffle.value) { p.set('sort', 'random'); p.set('seed', String(shuffleSeed)) }
  return p
}
async function fetchPage(offset) {
  return api('/videos?' + listParams(offset))
}
async function appendPage() {
  if (loadMoreBusy || noMore) return
  loadMoreBusy = true
  try {
    const base = videos.value.length
    const chunk = await fetchPage(base)
    if (chunk.length < PAGE_SIZE) noMore = true
    if (chunk.length) {
      videos.value.push(...chunk)
      await nextTick()
      for (let i = base; i < videos.value.length; i += 1) {
        const el = slideEls[i]
        if (el && observer) { el.dataset.idx = i; observer.observe(el) }
      }
    }
  } catch { /* 网络抖动下次滑到边界再试 */ } finally {
    loadMoreBusy = false
  }
}
async function reloadList() {
  noMore = false
  loadMoreBusy = false
  preloadArmed = false
  loadedIdx.clear()
  slideEls.length = 0
  videoEls.length = 0
  videos.value = []
  try { videos.value = await fetchPage(0) } catch (e) { say(e.message) }
  if (videos.value.length < PAGE_SIZE) noMore = true
  await nextTick()
  initObserver()
  active.value = -1
  const sc = scrollEl.value
  if (sc) sc.scrollTop = 0
  if (videos.value.length) setActive(0)
}
async function toggleShuffle() {
  shuffle.value = !shuffle.value
  shuffleSeed = Math.floor(Math.random() * 1e6) + 1
  await reloadList()
}
function cycleSpeed() {
  const list = [0.75, 1, 1.25, 1.5, 2, 3]
  speed.value = list[(list.indexOf(speed.value) + 1) % list.length]
  const el = videoEls[active.value]
  if (el) el.playbackRate = speed.value
}
function toggleMute() {
  muted.value = !muted.value
  const el = videoEls[active.value]
  if (el) {
    el.muted = muted.value
    if (!el.paused) el.play().catch(() => {})
  }
}
function toggleFullscreen() {
  const el = feedEl.value
  if (!document.fullscreenElement) (el?.requestFullscreen?.() || el?.webkitRequestFullscreen?.())?.catch?.(() => {})
  else document.exitFullscreen?.()
}
function openSheet(i) {
  const v = videos.value[i]
  if (!v) return
  sheetItems.value = videos.value.filter(x => x.folder_id === v.folder_id)
  if (sheetItems.value.length <= 1) sheetItems.value = videos.value.slice()
  sheet.value = true
  nextTick(() => {
    const el = document.querySelector('.sheet .sheet-item.active')
    el?.scrollIntoView({ block: 'center' })
  })
}
function goTo(i) {
  sheet.value = false
  if (i < 0 || i >= videos.value.length) return
  const sc = scrollEl.value
  if (!sc) return
  sc.scrollTo({ top: i * sc.clientHeight, behavior: 'smooth' })
  setTimeout(() => { if (active.value !== i) setActive(i) }, 350)
}

function onKey(e) {
  const tag = (e.target?.tagName || '').toLowerCase()
  if (tag === 'input' || tag === 'select' || tag === 'textarea') return
  const el = videoEls[active.value]
  if (e.code === 'Space') { e.preventDefault(); if (el) { el.paused ? el.play().catch(() => {}) : el.pause() } }
  else if (e.code === 'ArrowUp') { e.preventDefault(); goTo(Math.max(0, active.value - 1)) }
  else if (e.code === 'ArrowDown') { e.preventDefault(); goTo(Math.min(videos.value.length - 1, active.value + 1)) }
  else if (e.code === 'ArrowLeft' && el) { e.preventDefault(); el.currentTime = Math.max(0, el.currentTime - 5) }
  else if (e.code === 'ArrowRight' && el) { e.preventDefault(); el.currentTime = el.currentTime + 5 }
  else if (e.key === 'f' || e.key === 'F') toggleFullscreen()
  else if (e.key === 'm' || e.key === 'M') toggleMute()
}

function onVisibility() {
  if (document.hidden) {
    videoEls.forEach(el => { if (el && !el.paused) el.pause() })
  } else {
    const el = videoEls[active.value]
    if (el && el.paused) el.play().catch(() => {})
  }
}

onMounted(async () => {
  try {
    settings.value = await api('/settings')
    speed.value = Number(settings.value.default_speed) || 1
    shuffle.value = settings.value.shuffle_play === '1'
    shuffleSeed = Math.floor(Math.random() * 1e6) + 1
    videos.value = await fetchPage(0)
    if (videos.value.length < PAGE_SIZE) noMore = true
    // 收藏/搜索跳转：目标不在第一页时多翻几页找（最多 20 页 / 2000 条）
    if (route.query.start) {
      for (let n = 0; n < 20; n += 1) {
        if (noMore || videos.value.some(v => String(v.id) === String(route.query.start))) break
        const chunk = await fetchPage(videos.value.length)
        if (chunk.length < PAGE_SIZE) noMore = true
        if (!chunk.length) break
        videos.value.push(...chunk)
      }
    }
  } catch (e) {
    say(e.message)
  } finally {
    loading.value = false
  }
  await nextTick()
  if (!videos.value.length) return
  let start = 0
  if (route.query.start) {
    const idx = videos.value.findIndex(v => String(v.id) === String(route.query.start))
    if (idx >= 0) start = idx
  }
  active.value = -1
  initObserver()
  const sc = scrollEl.value
  if (sc) sc.scrollTop = start * sc.clientHeight
  setActive(start)
  window.addEventListener('keydown', onKey)
  document.addEventListener('visibilitychange', onVisibility)
  reportTimer = setInterval(() => {
    const el = videoEls[active.value]
    const v = videos.value[active.value]
    if (el && v && !el.paused) reportProgress(active.value, el.currentTime, el.duration)
    // 看门狗：后台绝不允许有别的视频在播
    videoEls.forEach((other, j) => { if (other && j !== active.value && !other.paused) other.pause() })
  }, 4000)
  const unlock = () => {
    muted.value = false
    const el = videoEls[active.value]
    if (el) { el.muted = false; el.play().catch(() => {}) }
    window.removeEventListener('pointerdown', unlock)
  }
  window.addEventListener('pointerdown', unlock)
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKey)
  document.removeEventListener('visibilitychange', onVisibility)
  clearInterval(reportTimer)
  clearGesture()
  observer?.disconnect()
  const el = videoEls[active.value]
  if (el) reportProgress(active.value, el.currentTime, el.duration)
  // ref 回调在卸载时会被置空，videoEls 可能已经拿不到元素 → 直接扫 DOM 兜底停播
  document.querySelectorAll('.feed video').forEach(v => {
    try { v.pause(); v.removeAttribute('src'); v.load() } catch {}
  })
})
</script>
