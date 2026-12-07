import { ref, onBeforeUnmount } from "vue";

export function useNotice() {
  const msg = ref("");
  const isError = ref(false);
  let timer: ReturnType<typeof setTimeout> | undefined;
  function dismiss() {
    clearTimeout(timer);
    msg.value = "";
  }
  function notify(message: string, error = false) {
    dismiss();
    isError.value = error;
    msg.value = message;
    if (!error) timer = setTimeout(dismiss, 3500);
  }
  onBeforeUnmount(dismiss);
  return { msg, isError, dismiss, notify };
}
