<template>
  <div>
    <div class="topbar">
      <div class="brand"><span class="brand-dot"></span>收藏</div>
      <div class="topbar-right">
        <router-link class="icon-btn" to="/library" title="视频库"><svg viewBox="0 0 24 24" class="ic"><path d="M4 6h16M4 12h16M4 18h16"/></svg></router-link>
        <router-link class="icon-btn" to="/settings" title="设置"><svg viewBox="0 0 24 24" class="ic"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg></router-link>
        <router-link class="icon-btn" to="/feed" title="刷流"><svg viewBox="0 0 24 24" class="ic"><path d="M6 4l14 8-14 8z"/></svg></router-link>
      </div>
    </div>
    <div class="page">
      <div v-if="!videos.length" class="empty">还没有收藏，刷视频时双击屏幕即可收藏</div>
      <div class="grid-videos">
        <div v-for="v in videos" :key="v.id" class="card vcard" @click="openFeed(v.id)">
          <img class="thumb" loading="lazy" :src="mediaUrl(v.id, 'thumb')" alt="" />
          <div class="t">{{ v.title }}</div>
          <div class="m"><span>{{ v.width }}×{{ v.height }}</span><span>{{ fmtTime(v.duration || 0) }}</span></div>
        </div>
      </div>
    </div>
    <div v-if="toast" class="toast">{{ toast }}</div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { api, mediaUrl, fmtTime } from '../api.js'

const router = useRouter()
const videos = ref([])
const toast = ref('')

onMounted(async () => {
  try { videos.value = await api('/videos?favorite=1&limit=2000') } catch (e) { toast.value = e.message }
})
function openFeed(id) { router.push({ path: '/feed', query: { favorites: '1', start: String(id) } }) }
</script>
