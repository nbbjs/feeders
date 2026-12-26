<template>
  <div>
    <div class="topbar">
      <div class="brand"><span class="brand-dot"></span>设置</div>
      <div class="topbar-right">
        <router-link class="icon-btn" to="/library" title="视频库"><svg viewBox="0 0 24 24" class="ic"><path d="M4 6h16M4 12h16M4 18h16"/></svg></router-link>
        <router-link class="icon-btn" to="/favorites" title="收藏"><svg viewBox="0 0 24 24" class="ic"><path d="M19 14c1.49-1.46 3-3.21 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.76 0-3 .5-4.5 2-1.5-1.5-2.74-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4.05 3 5.5l7 7Z"/></svg></router-link>
        <router-link class="icon-btn" to="/feed" title="刷流"><svg viewBox="0 0 24 24" class="ic"><path d="M6 4l14 8-14 8z"/></svg></router-link>
      </div>
    </div>
    <div class="page" style="max-width:640px">
      <div class="section-title">视频库</div>
      <div class="card" style="padding:12px;display:flex;align-items:center;gap:10px">
        <div style="flex:1;color:var(--muted);font-size:13px">添加/管理视频目录，扫描视频文件</div>
        <router-link class="primary-btn" to="/library" style="text-decoration:none">打开视频库</router-link>
      </div>

      <div class="section-title">播放与转码</div>
      <div class="card" style="padding:6px 14px">
        <div class="row">
          <div class="lbl">按需转码<div class="sub">浏览器不支持的编码自动转成 MP4，CPU 转码并缓存本机</div></div>
          <button class="toggle" :class="{on: s.transcode_enabled==='1'}" @click="toggle('transcode_enabled')"><i></i></button>
        </div>
        <div class="row">
          <div class="lbl">转码画质</div>
          <select class="input" style="width:110px" v-model="s.transcode_quality" @change="save()">
            <option value="1080p">1080p</option><option value="720p">720p</option><option value="480p">480p</option>
          </select>
        </div>
        <div class="row">
          <div class="lbl">转码编码器<div class="sub">仅服务端转码时生效；{{ gpu.available ? '核显硬编(VAAPI)可用，失败自动回退 CPU' : '当前核显不可用，自动走 CPU 转码' }}。浏览器自身的硬解是客户端自动的</div></div>
          <select class="input" style="width:140px" v-model="s.transcode_encoder" @change="save()">
            <option value="auto">自动</option>
            <option value="gpu" :disabled="!gpu.available">GPU(VAAPI){{ gpu.available ? '' : '·不可用' }}</option>
            <option value="cpu">CPU(x264)</option>
          </select>
        </div>
        <div class="row">
          <div class="lbl">播放完自动下一个</div>
          <button class="toggle" :class="{on: s.auto_next==='1'}" @click="toggle('auto_next')"><i></i></button>
        </div>
        <div class="row">
          <div class="lbl">随机播放<div class="sub">刷流时打乱顺序（刷流页也可临时开关）</div></div>
          <button class="toggle" :class="{on: s.shuffle_play==='1'}" @click="toggle('shuffle_play')"><i></i></button>
        </div>
        <div class="row">
          <div class="lbl">重复刷到从头播放<div class="sub">关闭时回到看过的视频会从上次进度续播</div></div>
          <button class="toggle" :class="{on: s.restart_on_revisit==='1'}" @click="toggle('restart_on_revisit')"><i></i></button>
        </div>
        <div class="row">
          <div class="lbl">默认倍速</div>
          <select class="input" style="width:100px" v-model="s.default_speed" @change="save()">
            <option value="1.0">1.0×</option><option value="1.25">1.25×</option><option value="1.5">1.5×</option><option value="2.0">2.0×</option><option value="3.0">3.0×</option>
          </select>
        </div>
      </div>

      <div class="section-title">修改密码</div>
      <div class="card" style="padding:12px;display:flex;flex-direction:column;gap:10px">
        <input class="input" type="password" v-model="oldPw" placeholder="当前密码" />
        <input class="input" type="password" v-model="newPw" placeholder="新密码（至少 6 位）" />
        <button class="primary-btn" @click="changePw">保存新密码</button>
      </div>

      <div class="section-title">缓存</div>
      <div class="card" style="padding:12px">
        <div style="color:var(--muted);font-size:13px">缩略图 {{ mb(stats.thumb) }} · 进度预览图 {{ mb(stats.sprite) }} · 转码缓存 {{ mb(stats.cache) }}</div>
        <div style="display:flex;gap:8px;margin-top:10px">
          <button class="ghost-btn" @click="refreshStats">刷新</button>
          <button class="small-btn danger" @click="clearCache">清空缓存</button>
        </div>
      </div>

      <div style="margin-top:18px">
        <button class="small-btn" @click="doLogout">退出登录</button>
      </div>
    </div>
    <div v-if="toast" class="toast">{{ toast }}</div>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { api, logout } from '../api.js'

const router = useRouter()
const s = reactive({})
const stats = reactive({ thumb: 0, sprite: 0, cache: 0 })
const gpu = reactive({ detected: false, available: false })
const oldPw = ref('')
const newPw = ref('')
const toast = ref('')

function say(msg) {
  toast.value = msg
  setTimeout(() => { if (toast.value === msg) toast.value = '' }, 2500)
}
function mb(n) { return (n / 1024 / 1024).toFixed(1) + ' MB' }

async function loadSettings() { Object.assign(s, await api('/settings')) }
async function save() {
  const body = {}
  for (const k of Object.keys(s)) body[k] = s[k]
  Object.assign(s, await api('/settings', { method: 'PUT', body }))
  say('已保存')
}
async function toggle(key) {
  s[key] = s[key] === '1' ? '0' : '1'
  await save()
}
async function refreshStats() { Object.assign(stats, await api('/settings/cache')) }
async function detectGpu() {
  try { Object.assign(gpu, await api('/settings/gpu')) } catch { gpu.detected = false; gpu.available = false }
}
async function clearCache() {
  await api('/settings/cache/clear', { method: 'POST' })
  await refreshStats()
  say('缓存已清空')
}
async function changePw() {
  try {
    await api('/auth/change-password', { method: 'POST', body: { old_password: oldPw.value, new_password: newPw.value } })
    oldPw.value = ''
    newPw.value = ''
    say('密码已修改，请重新登录')
    setTimeout(() => { logout(); router.replace('/login') }, 800)
  } catch (e) { say(e.message) }
}
function doLogout() { logout(); router.replace('/login') }

onMounted(async () => {
  try {
    await loadSettings()
    await Promise.all([refreshStats(), detectGpu()])
  } catch (e) { say(e.message) }
})
</script>
