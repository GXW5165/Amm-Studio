import { ref } from "vue";
import { api } from "../lab";

export function useAuth(refresh: () => Promise<void>, notify: (message: string) => void) {
  const name = ref(""),
    password = ref(""),
    account = ref(""),
    authDialog = ref<HTMLDialogElement>(),
    authMode = ref<"login" | "register">("login"),
    authHint = ref(""),
    authError = ref(""),
    showPassword = ref(false);
  let resumeAction: (() => Promise<void>) | undefined;
  function openAuth(hint = "", action?: () => Promise<void>) {
    resumeAction = action;
    authHint.value = hint;
    authError.value = "";
    authMode.value = "login";
    showPassword.value = false;
    authDialog.value?.showModal();
  }
  function closeAuth() {
    resumeAction = undefined;
    password.value = "";
    authDialog.value?.close();
  }
  function authorized(action: () => Promise<void>, label: string) {
    if (account.value) return true;
    openAuth("登录后继续" + label + "。", action);
    return false;
  }
  async function auth() {
    authError.value = "";
    const action = authMode.value;
    const u = await api<{ name: string }>("auth/" + action, {
      name: name.value,
      password: password.value,
    });
    account.value = u.name;
    password.value = "";
    const resume = resumeAction;
    closeAuth();
    await refresh();
    if (resume) await resume();
    else notify(action === "login" ? "已登录" : "账户已创建");
  }
  return { name, password, account, authDialog, authMode, authHint, authError, showPassword, openAuth, closeAuth, authorized, auth };
}
