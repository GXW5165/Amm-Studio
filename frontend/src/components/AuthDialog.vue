<script setup lang="ts">
import type { useAuth } from "../composables/useAuth";
import type { Task } from "../lab";

const props = defineProps<{ session: ReturnType<typeof useAuth>; busy: boolean; task: Task }>();
const { name, password, authDialog, authMode, authHint, authError, showPassword, closeAuth, auth } = props.session;
</script>
<template>
  <dialog ref="authDialog" class="auth-dialog" aria-labelledby="auth-title"
    @click="($event.target === authDialog && !busy) && closeAuth()" @cancel.prevent="!busy && closeAuth()">
    <form @submit.prevent="task(auth)">
      <button type="button" class="close-dialog" aria-label="关闭账户窗口" :disabled="busy" @click="closeAuth">×</button>
      <h2 id="auth-title">{{ authMode === "login" ? "登录实验台" : "创建账户" }}</h2>
      <p v-if="authHint">{{ authHint }}</p>
      <label>用户名<input autofocus v-model="name" required maxlength="40" autocomplete="username" /></label>
      <label for="auth-password">密码</label>
      <span class="password-field"><input id="auth-password" v-model="password" required minlength="8"
        :aria-describedby="authMode === 'register' ? 'password-help' : undefined"
        :type="showPassword ? 'text' : 'password'" :autocomplete="authMode === 'login' ? 'current-password' : 'new-password'" />
        <button type="button" :aria-pressed="showPassword" @click="showPassword = !showPassword">{{ showPassword ? "隐藏" : "显示" }}</button>
      </span>
      <small id="password-help" v-if="authMode === 'register'">密码至少 8 个字符</small>
      <p v-if="authError" class="auth-error" role="alert">{{ authError }}</p>
      <button class="primary submit-auth" :disabled="busy">{{ busy ? "提交中…" : authMode === "login" ? "登录" : "注册并登录" }}</button>
      <div class="auth-switch">{{ authMode === "login" ? "还没有账户？" : "已有账户？" }}
        <button type="button" :disabled="busy" @click="authMode = authMode === 'login' ? 'register' : 'login'; authError = ''">{{ authMode === "login" ? "注册账户" : "返回登录" }}</button>
      </div>
    </form>
  </dialog>
</template>
