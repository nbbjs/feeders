<template>
  <div class="login-wrap">
    <form class="card login-card" @submit.prevent="submit">
      <h1><span class="brand-dot"></span>Feeders</h1>
      <div class="field">
        <label for="pw">访问密码</label>
        <input id="pw" class="input" type="password" v-model="password" autocomplete="current-password" autofocus />
      </div>
      <div v-if="error" class="err">{{ error }}</div>
      <div v-if="unconfigured" class="err">尚未设置访问密码，请在应用中心重新配置后再打开</div>
      <button class="primary-btn" type="submit" :disabled="busy">{{ busy ? '登录中…' : '进入' }}</button>
    </form>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { login, authStatus } from '../api.js'

const router = useRouter()
const password = ref('')
const error = ref('')
const busy = ref(false)
const unconfigured = ref(false)

onMounted(async () => {
  try {
    const st = await authStatus()
    if (st && st.configured === false) unconfigured.value = true
  } catch {}
})

async function submit() {
  if (!password.value) { error.value = '请输入密码'; return }
  busy.value = true
  error.value = ''
  try {
    await login(password.value)
    password.value = ''
    router.replace('/feed')
  } catch (e) {
    error.value = e.message || '登录失败'
  } finally {
    busy.value = false
  }
}
</script>
