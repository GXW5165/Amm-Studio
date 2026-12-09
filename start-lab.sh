#!/bin/sh
set -eu
cd "$(dirname "$0")"

fail() { echo "$1" >&2; exit 1; }
[ -x .venv/bin/python ] || fail "缺少 .venv，请按 README 创建环境并安装依赖。"
[ -f frontend/dist/index.html ] || fail "缺少前端构建，请运行 npm --prefix frontend run build。"
[ -n "${AMM_DATABASE_URL:-}${PGPASSWORD:-}" ] || fail "请设置 AMM_DATABASE_URL 或 PGPASSWORD。"

host=${AMM_HOST:-127.0.0.1}
port=${AMM_PORT:-8765}
threads=${AMM_THREADS:-4}
case "$port" in *[!0-9]*) fail "AMM_PORT 须为整数";; esac
case "$threads" in *[!0-9]*) fail "AMM_THREADS 须为整数";; esac
[ "$port" -ge 1 ] && [ "$port" -le 65535 ] || fail "AMM_PORT 须为 1 至 65535"
[ "$threads" -ge 1 ] || fail "AMM_THREADS 须为正整数"

set -- "--host=$host" "--port=$port" "--threads=$threads"
if [ "${AMM_TRUST_PROXY:-0}" = 1 ]; then
    set -- "$@" --trusted-proxy=127.0.0.1 --trusted-proxy-headers=x-forwarded-for
fi
exec .venv/bin/python -m waitress "$@" --call src.api:create_app
