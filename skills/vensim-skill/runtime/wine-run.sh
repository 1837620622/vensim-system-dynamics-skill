#!/usr/bin/env bash
# wine-run.sh — 免 root、无头（自建 Xvfb 显示号）、静音的 Wine 运行包装器（x86_64 / ARM64）。
#
# 用法：
#   runtime/wine-run.sh [选项] <skill 命令> [参数...]
#       在 Wine 的 Windows Python 里运行本 skill 的 skill_cli.py，例如：
#         runtime/wine-run.sh vensim-selftest --output-dir 'Z:\out\selftest' --edition ple
#       输出（stdout/stderr）与退出码原样来自 skill 命令。
#   runtime/wine-run.sh --check [--json]
#       无头冒烟：Xvfb + wineserver -p + `wine cmd /c echo ok`（ARM64 上 FEX 失败自动记录回落 Box64EC）
#       + 定位 prefix 内的 Windows Python（C:\python-embed\python.exe）+ 跑 `vensim-info`。
#       stdout 只输出一个 JSON 对象；退出码 0 通过 / 4 运行时不可用 / 5 超时。
#   runtime/wine-run.sh --winpath /unix/path
#       打印对应的 Windows 路径（Z:\...），方便拼参数。
#
# 环境变量（都可选）：
#   VENSIM_SKILL_WINE_ROOT    便携运行时根目录（含 wine/*/bin/wine、sysroot、prefix、etc/fonts/fonts.conf）
#   VENSIM_SKILL_WINE_BIN     指定 wine 可执行文件（默认：便携根目录 → PATH 里的 wine）
#   VENSIM_SKILL_SYSROOT      便携 sysroot（提供 Xvfb-patched、xkb、xdotool 与 glib 库路径）
#   WINEPREFIX                默认：便携根目录/prefix，否则 ~/.wine
#   VENSIM_SKILL_WIN_PYTHON   prefix 内 Windows Python（默认自动找 C:\python-embed\python.exe）
#   VENSIM_SKILL_XVFB         Xvfb 可执行文件（默认便携 sysroot 的 Xvfb-patched 或 PATH 的 Xvfb）
#   VENSIM_SKILL_FONTCONFIG   fontconfig 配置文件（便携包自带）
#   VENSIM_SKILL_LOGS         日志目录（默认 $XDG_RUNTIME_DIR/vensim-logs）
#   始终强制：WINEDEBUG=-all、WINEDLLOVERRIDES=mscoree,mshtml=（已有值时尊重已有值）、PYTHONUTF8=1
#
# 约束与契约（详见 references/RUNTIME_WINE.md）：
#   - 免 root：不调用 sudo、不注册 binfmt_misc、不用 FUSE。
#   - 每个 WINEPREFIX 一把 flock（$WINEPREFIX/.vensim-skill.lock）串行化同一前缀上的并发调用。
#   - 用自己的 Xvfb 显示号，退出时只清理自己启动的 Xvfb PID 与自建显示号的 lock/socket。
#   - 默认不执行 `wineserver -k`（它会杀掉同一前缀上别的任务）；确实要清理加 --kill-server。
#   - ARM64：默认 HODLL64=libarm64ecfex.dll（FEX，TSO 默认开）；FEX 崩溃（退出码 ≥128）时记录回落
#     HODLL64=box64ec.dll + BOX64_DYNAREC_STRONGMEM=1 重试；16K/64K 宿主页大小记录在 JSON 的 warnings。
#   - 退出码：直接沿用子进程；超时 124 → 5；脚本自身错误 2/4。

set -u

usage() {
  sed -n '2,32p' "$0" | sed 's/^# \{0,1\}//'
}

MODE="run"
TIMEOUT=300
LOCK_TIMEOUT=300
KILL_SERVER=0
QUIET=0
DISPLAY_NUM=""
REQUESTED_DISPLAY=""
while [ $# -gt 0 ]; do
  case "$1" in
    --check) MODE="check"; shift ;;
    --winpath) MODE="winpath"; shift ;;
    --display) DISPLAY_NUM="${2:-}"; shift 2 ;;
    --timeout) TIMEOUT="${2:-300}"; shift 2 ;;
    --lock-timeout) LOCK_TIMEOUT="${2:-300}"; shift 2 ;;
    --prefix) WINEPREFIX="${2:-}"; export WINEPREFIX; shift 2 ;;
    --wine-root) VENSIM_SKILL_WINE_ROOT="${2:-}"; shift 2 ;;
    --wine-bin) VENSIM_SKILL_WINE_BIN="${2:-}"; shift 2 ;;
    --sysroot) VENSIM_SKILL_SYSROOT="${2:-}"; shift 2 ;;
    --win-python) VENSIM_SKILL_WIN_PYTHON="${2:-}"; shift 2 ;;
    --kill-server) KILL_SERVER=1; shift ;;
    --quiet) QUIET=1; shift ;;
    -h|--help) usage; exit 0 ;;
    --) shift; break ;;
    -*) echo "wine-run.sh: 未知选项 $1" >&2; usage >&2; exit 2 ;;
    *) break ;;
  esac
done

START_TS="$(date +%s.%N 2>/dev/null || date +%s)"
ROOT="${VENSIM_SKILL_WINE_ROOT:-}"
SYSROOT="${VENSIM_SKILL_SYSROOT:-}"
if [ -n "$ROOT" ]; then
  if [ -z "$SYSROOT" ] && [ -d "$ROOT/sysroot" ]; then SYSROOT="$ROOT/sysroot"; fi
  if [ -z "${WINEPREFIX:-}" ] && [ -d "$ROOT/prefix" ]; then WINEPREFIX="$ROOT/prefix"; fi
  if [ -z "${VENSIM_SKILL_FONTCONFIG:-}" ] && [ -f "$ROOT/etc/fonts/fonts.conf" ]; then
    VENSIM_SKILL_FONTCONFIG="$ROOT/etc/fonts/fonts.conf"
  fi
  if [ -z "${VENSIM_SKILL_RUNTIME_DIR:-}" ] && [ -d "$ROOT/runtime" ]; then
    VENSIM_SKILL_RUNTIME_DIR="$ROOT/runtime"
  fi
  if [ -z "${VENSIM_SKILL_LOGS:-}" ] && [ -d "$ROOT/logs" ]; then VENSIM_SKILL_LOGS="$ROOT/logs"; fi
fi

to_win_path() {
  local p="$1"
  case "$p" in
    [A-Za-z]:*) printf '%s' "$p"; return 0 ;;
  esac
  if [ -x "${WINE_BIN_DIR:-}/winepath" ]; then
    local w
    w="$("$WINE_BIN_DIR/winepath" -w "$p" 2>/dev/null | tr -d '\r')"
    if [ -n "$w" ]; then printf '%s' "$w"; return 0; fi
  fi
  printf 'Z:%s' "$(printf '%s' "$p" | sed 's#/#\\#g')"
}

if [ "$MODE" = "winpath" ]; then
  if [ $# -lt 1 ]; then echo "wine-run.sh --winpath 需要一个路径" >&2; exit 2; fi
  to_win_path "$1"
  echo
  exit 0
fi

log() {
  [ "$QUIET" = "1" ] && return 0
  printf '[wine-run] %s\n' "$*" >&2
}

die_json() {
  # die_json <exit_code> <message>
  local code="$1" message="$2"
  printf '{"ok":false,"error":"%s","exit_code":%s}\n' "${message//\"/\'}" "$code"
  exit "$code"
}

# ---- 定位 wine / wineserver -------------------------------------------------
if [ -z "${WINEPREFIX:-}" ]; then WINEPREFIX="$HOME/.wine"; fi
export WINEPREFIX

WINE_BIN="${VENSIM_SKILL_WINE_BIN:-${WINEBIN:-}}"
if [ -z "$WINE_BIN" ] && [ -n "$ROOT" ]; then
  for cand in "$ROOT/bin/wine" "$ROOT/bin/wine64" "$ROOT"/wine/*/bin/wine; do
    if [ -x "$cand" ]; then WINE_BIN="$cand"; break; fi
  done
fi
if [ -z "$WINE_BIN" ]; then WINE_BIN="$(command -v wine 2>/dev/null || true)"; fi
if [ -z "$WINE_BIN" ] || [ ! -x "$WINE_BIN" ]; then
  die_json 4 "wine executable not found (set VENSIM_SKILL_WINE_BIN or VENSIM_SKILL_WINE_ROOT)"
fi
WINE_BIN_DIR="$(cd "$(dirname "$WINE_BIN")" && pwd)"
WINE_BIN="$WINE_BIN_DIR/$(basename "$WINE_BIN")"
WINESERVER="${VENSIM_SKILL_WINESERVER:-}"
if [ -z "$WINESERVER" ]; then
  if [ -x "$WINE_BIN_DIR/wineserver" ]; then
    WINESERVER="$WINE_BIN_DIR/wineserver"
  else
    WINESERVER="$(command -v wineserver 2>/dev/null || true)"
  fi
fi

if [ -n "$SYSROOT" ]; then
  export PATH="$WINE_BIN_DIR:$SYSROOT/usr/bin:$PATH"
  export LD_LIBRARY_PATH="$SYSROOT/usr/lib/x86_64-linux-gnu:$SYSROOT/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
else
  export PATH="$WINE_BIN_DIR:$PATH"
fi
export WINEDEBUG="${WINEDEBUG:--all}"
export WINEDLLOVERRIDES="${WINEDLLOVERRIDES:-mscoree,mshtml=}"
export PYTHONUTF8="${PYTHONUTF8:-1}"
export PYTHONIOENCODING="${PYTHONIOENCODING:-utf-8}"
export LANG="${LANG:-C.UTF-8}"
if [ -n "${VENSIM_SKILL_FONTCONFIG:-}" ]; then export FONTCONFIG_FILE="$VENSIM_SKILL_FONTCONFIG"; fi
RUNTIME_DIR_XDG="${VENSIM_SKILL_RUNTIME_DIR:-${XDG_RUNTIME_DIR:-$HOME/.cache/vensim-skill-runtime}}"
mkdir -p "$RUNTIME_DIR_XDG" 2>/dev/null || true
export XDG_RUNTIME_DIR="$RUNTIME_DIR_XDG"
LOGDIR="${VENSIM_SKILL_LOGS:-$XDG_RUNTIME_DIR/vensim-logs}"
mkdir -p "$LOGDIR" 2>/dev/null || true

PY3="$(command -v python3 2>/dev/null || command -v python 2>/dev/null || true)"

# ---- 退出清理：只清自己启动的 PID 与自建显示号 --------------------------------
XVFB_PID=""
CHILD_PID=""
OWN_DISPLAY="0"
cleanup() {
  local rc=$?
  trap - EXIT INT TERM
  if [ -n "$CHILD_PID" ] && kill -0 "$CHILD_PID" 2>/dev/null; then
    kill "$CHILD_PID" 2>/dev/null || true
    sleep 0.1
    kill -9 "$CHILD_PID" 2>/dev/null || true
  fi
  if [ -n "$XVFB_PID" ] && kill -0 "$XVFB_PID" 2>/dev/null; then
    kill "$XVFB_PID" 2>/dev/null || true
    sleep 0.1
    kill -9 "$XVFB_PID" 2>/dev/null || true
  fi
  if [ "$OWN_DISPLAY" = "1" ] && [ -n "${DISPLAY:-}" ]; then
    local n="${DISPLAY#:}"
    rm -f "/tmp/.X${n}-lock" "/tmp/.X11-unix/X${n}" 2>/dev/null || true
  fi
  if [ "$KILL_SERVER" = "1" ] && [ -n "${WINESERVER:-}" ]; then
    "$WINESERVER" -k >/dev/null 2>&1 9>&- || true
  fi
  exit "$rc"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# ---- 每个 prefix 一把 flock（同一前缀上的并发调用排队）--------------------------
mkdir -p "$WINEPREFIX" 2>/dev/null || true
LOCKFILE=""
HAVE_LOCK="0"
if command -v flock >/dev/null 2>&1; then
  LOCK_TARGET="$WINEPREFIX/.vensim-skill.lock"
  if ! ( : >> "$LOCK_TARGET" ) 2>/dev/null; then
    LOCK_TARGET="$LOGDIR/.vensim-skill.lock"
    ( : >> "$LOCK_TARGET" ) 2>/dev/null || LOCK_TARGET=""
  fi
  if [ -n "$LOCK_TARGET" ]; then
    LOCKFILE="$LOCK_TARGET"
    exec 9>>"$LOCKFILE"
    if flock -w "$LOCK_TIMEOUT" 9; then
      HAVE_LOCK="1"
    else
      die_json 5 "timeout waiting for prefix lock $LOCKFILE (${LOCK_TIMEOUT}s)"
    fi
  fi
fi

# ---- 自建 Xvfb 显示号（复用已有可用 DISPLAY）----------------------------------
if [ -n "${DISPLAY:-}" ]; then
  d="${DISPLAY#:}"
  if [ -S "/tmp/.X11-unix/X${d}" ]; then
    REQUESTED_DISPLAY="$DISPLAY"
  fi
fi
if [ -z "$REQUESTED_DISPLAY" ]; then
  XVFB_BIN=""
  XVFB_EXTRA=()
  if [ -n "$SYSROOT" ] && [ -x "$SYSROOT/usr/bin/Xvfb-patched" ]; then
    XVFB_BIN="$SYSROOT/usr/bin/Xvfb-patched"
    XVFB_EXTRA=(-xkbdir "$SYSROOT/usr/share/X11/xkb")
    mkdir -p /tmp/x /tmp/.X11-unix 2>/dev/null || true
    if [ -e "$SYSROOT/usr/bin/xkbcomp" ]; then
      ln -sf "$SYSROOT/usr/bin/xkbcomp" /tmp/x/xkbcomp 2>/dev/null || true
    fi
  else
    XVFB_BIN="${VENSIM_SKILL_XVFB:-$(command -v Xvfb 2>/dev/null || true)}"
  fi
  if [ -z "$XVFB_BIN" ] || [ ! -x "$XVFB_BIN" ]; then
    die_json 4 "Xvfb not found (install Xvfb or set DISPLAY / VENSIM_SKILL_XVFB)"
  fi
  num="${DISPLAY_NUM:-90}"
  while [ -e "/tmp/.X${num}-lock" ] || [ -e "/tmp/.X11-unix/X${num}" ]; do
    num=$((num + 1))
    if [ "$num" -gt 220 ]; then die_json 4 "no free X display number in 90..220"; fi
  done
  mkdir -p /tmp/.X11-unix 2>/dev/null || true
  "$XVFB_BIN" ":$num" -screen 0 1920x1080x24 -nolisten tcp "${XVFB_EXTRA[@]}" -ac \
    >"$LOGDIR/xvfb-$num.log" 2>&1 9>&- &
  XVFB_PID=$!
  for _ in $(seq 1 100); do
    [ -S "/tmp/.X11-unix/X$num" ] && break
    sleep 0.05
  done
  if [ ! -S "/tmp/.X11-unix/X$num" ]; then
    echo "Xvfb failed to start on :$num; see $LOGDIR/xvfb-$num.log" >&2
    cat "$LOGDIR/xvfb-$num.log" >&2 || true
    die_json 4 "Xvfb failed to start"
  fi
  export DISPLAY=":$num"
  OWN_DISPLAY="1"
fi
log "DISPLAY=$DISPLAY prefix=$WINEPREFIX wine=$WINE_BIN"

# ---- wineserver -p 常驻复用（不杀别的任务）------------------------------------
WINESERVER_P="none"
if [ -n "$WINESERVER" ]; then
  if "$WINESERVER" -p >/dev/null 2>&1 9>&-; then WINESERVER_P="ok"; else WINESERVER_P="failed"; fi
fi

# ---- 架构事实 ---------------------------------------------------------------
ARCH="$(uname -m 2>/dev/null || echo unknown)"
PAGESIZE="$(getconf PAGESIZE 2>/dev/null || echo 0)"
KERNEL="$(uname -r 2>/dev/null || echo unknown)"
NTSYNC="0"
[ -e /dev/ntsync ] && NTSYNC="1"
WINE_VERSION="$("$WINE_BIN" --version 2>/dev/null 9>&- | head -1 | tr -d '\r')"

# ---- ARM64：默认 FEX，崩溃时记录回落 Box64EC ----------------------------------
ATTEMPTS=()
add_attempt() { ATTEMPTS+=("{\"hop\":\"$1\",\"rc\":$2,\"note\":\"$3\"}"); }
attempts_json() {
  if [ "${#ATTEMPTS[@]}" -eq 0 ]; then
    printf '[]'
    return
  fi
  local joined=""
  local item
  for item in "${ATTEMPTS[@]}"; do
    if [ -z "$joined" ]; then joined="$item"; else joined="$joined,$item"; fi
  done
  printf '[%s]' "$joined"
}

# run_child <log_out> <log_err> <cmd...>  → 返回子进程退出码
run_child() {
  local out="$1" err="$2"
  shift 2
  local rc=0
  if command -v timeout >/dev/null 2>&1; then
    timeout --kill-after=10 "$TIMEOUT" "$@" >"$out" 2>"$err" 9>&- &
  else
    "$@" >"$out" 2>"$err" 9>&- &
  fi
  CHILD_PID=$!
  wait "$CHILD_PID"
  rc=$?
  CHILD_PID=""
  return "$rc"
}

# 定位 prefix 内的 Windows Python -------------------------------------------------
WINPY="${VENSIM_SKILL_WIN_PYTHON:-}"
if [ -z "$WINPY" ]; then
  if [ -f "$WINEPREFIX/drive_c/python-embed/python.exe" ]; then
    WINPY='C:\python-embed\python.exe'
  else
    for cand in "$WINEPREFIX"/drive_c/Python*/python.exe; do
      if [ -f "$cand" ]; then
        rel="${cand#"$WINEPREFIX/drive_c/"}"
        WINPY="C:\\${rel//\//\\}"
        break
      fi
    done
  fi
fi

SKILL_CLI_UNIX="$(cd "$(dirname "$0")/.." && pwd)/scripts/skill_cli.py"
SKILL_CLI_WIN=""
if [ -f "$SKILL_CLI_UNIX" ]; then SKILL_CLI_WIN="$(to_win_path "$SKILL_CLI_UNIX")"; fi

# ---- --check 模式 ------------------------------------------------------------
if [ "$MODE" = "check" ]; then
  OK="0"
  SMOKE_RC="99"
  SMOKE_OUT=""
  WINPY_VERSION=""
  WINPY_RC="99"
  VENSIM_INFO_RC="99"
  VENSIM_EDITION=""
  HODLL_USED=""
  WARNINGS=()

  if [ "$PAGESIZE" != "4096" ] && [ "$ARCH" != "x86_64" ]; then
    WARNINGS+=("host pagesize $PAGESIZE != 4096: 16K/64K host page needs 4K-page emulation; test before relying on it")
  fi
  if [ "$NTSYNC" != "1" ]; then
    WARNINGS+=("no /dev/ntsync (kernel < 6.14 or NTSYNC disabled): Wine falls back to legacy sync")
  fi

  smoke() {
    local o="$LOGDIR/smoke.out" e="$LOGDIR/smoke.err"
    run_child "$o" "$e" "$WINE_BIN" cmd /c echo ok
    SMOKE_RC=$?
    SMOKE_OUT="$(tr -d '\r\n' < "$o" 2>/dev/null || true)"
    return "$SMOKE_RC"
  }

  smoke
  HODLL_USED="${HODLL64:-default}"
  if [ "$SMOKE_RC" -eq 0 ] && [ "$SMOKE_OUT" = "ok" ]; then
    add_attempt "wine_cmd_echo" 0 "ok"
    OK="1"
  else
    add_attempt "wine_cmd_echo" "$SMOKE_RC" "failed"
    if [ "$ARCH" = "aarch64" ]; then
      HODLL64="box64ec.dll"
      BOX64_DYNAREC_STRONGMEM="${BOX64_DYNAREC_STRONGMEM:-1}"
      export HODLL64 BOX64_DYNAREC_STRONGMEM
      HODLL_USED="box64ec.dll"
      smoke
      if [ "$SMOKE_RC" -eq 0 ] && [ "$SMOKE_OUT" = "ok" ]; then
        add_attempt "wine_cmd_echo_box64ec" 0 "ok"
        OK="1"
      else
        add_attempt "wine_cmd_echo_box64ec" "$SMOKE_RC" "failed"
      fi
    fi
  fi

  if [ -n "$WINPY" ] && [ "$OK" = "1" ]; then
    o="$LOGDIR/winpy.out" e="$LOGDIR/winpy.err"
    run_child "$o" "$e" "$WINE_BIN" "$WINPY" -c "import sys; print(sys.version.split()[0])"
    WINPY_RC=$?
    WINPY_VERSION="$(tr -d '\r\n' < "$o" 2>/dev/null || true)"
    add_attempt "win_python" "$WINPY_RC" "${WINPY_VERSION:-none}"
    if [ "$WINPY_RC" = "0" ] && [ -n "$SKILL_CLI_WIN" ]; then
      info_json="$LOGDIR/check-vensim-info.json"
      o="$LOGDIR/vensim-info.out" e="$LOGDIR/vensim-info.err"
      run_child "$o" "$e" "$WINE_BIN" "$WINPY" "$SKILL_CLI_WIN" vensim-info --quiet --out-json "$info_json"
      VENSIM_INFO_RC=$?
      if [ "$VENSIM_INFO_RC" = "0" ] && [ -f "$info_json" ]; then
        VENSIM_EDITION="$(sed -n 's/^[[:space:]]*"edition": "\([^"]*\)".*/\1/p' "$info_json" | head -1)"
        cp "$info_json" "$o" 2>/dev/null || true
      fi
      add_attempt "vensim_info" "$VENSIM_INFO_RC" "${VENSIM_EDITION:-unknown}"
    fi
  elif [ -z "$WINPY" ]; then
    WARNINGS+=("Windows Python not found in prefix (expected C:\\python-embed\\python.exe)")
  fi

  ELAPSED="$("$PY3" -c "import sys;print(round(float(sys.argv[2])-float(sys.argv[1]),3))" "$START_TS" "$(date +%s.%N 2>/dev/null || date +%s)" 2>/dev/null || echo 0)"
  DISPLAY_VAL="${DISPLAY:-}"
  OWN_DISPLAY_VAL="$OWN_DISPLAY"
  VSR_OK="$OK" VSR_ARCH="$ARCH" VSR_PAGESIZE="$PAGESIZE" VSR_KERNEL="$KERNEL" \
  VSR_NTSYNC="$NTSYNC" VSR_DISPLAY="$DISPLAY_VAL" VSR_OWN_DISPLAY="$OWN_DISPLAY_VAL" \
  VSR_WINE_BIN="$WINE_BIN" VSR_WINE_VERSION="$WINE_VERSION" VSR_WINESERVER="$WINESERVER" \
  VSR_WINESERVER_P="$WINESERVER_P" VSR_PREFIX="$WINEPREFIX" VSR_WINPY="$WINPY" \
  VSR_WINPY_VERSION="$WINPY_VERSION" VSR_WINPY_RC="$WINPY_RC" VSR_INFO_RC="$VENSIM_INFO_RC" \
  VSR_EDITION="$VENSIM_EDITION" VSR_HODLL="$HODLL_USED" VSR_ATTEMPTS="$(attempts_json)" \
  VSR_ELAPSED="$ELAPSED" VSR_LOGDIR="$LOGDIR" VSR_LOCK="$HAVE_LOCK" \
  VSR_WARN="$(printf '%s\n' "${WARNINGS[@]:-}")" \
  "$PY3" - <<'PY'
import json, os

def flag(key):
    return os.environ.get(key, "0") == "1"

def num(key, default=None):
    raw = os.environ.get(key, "")
    try:
        return int(raw)
    except ValueError:
        return default

warnings = [line for line in os.environ.get("VSR_WARN", "").splitlines() if line.strip()]
try:
    attempts = json.loads(os.environ.get("VSR_ATTEMPTS", "[]") or "[]")
except json.JSONDecodeError:
    attempts = []

payload = {
    "ok": flag("VSR_OK"),
    "mode": "check",
    "arch": os.environ.get("VSR_ARCH"),
    "pagesize": num("VSR_PAGESIZE"),
    "kernel": os.environ.get("VSR_KERNEL"),
    "ntsync": flag("VSR_NTSYNC"),
    "display": os.environ.get("VSR_DISPLAY") or None,
    "display_owned": flag("VSR_OWN_DISPLAY"),
    "wine": {
        "binary": os.environ.get("VSR_WINE_BIN"),
        "version": os.environ.get("VSR_WINE_VERSION") or None,
    },
    "wineserver": os.environ.get("VSR_WINESERVER") or None,
    "wineserver_p": os.environ.get("VSR_WINESERVER_P"),
    "prefix": os.environ.get("VSR_PREFIX"),
    "lock": os.environ.get("VSR_LOCK") == "1",
    "win_python": os.environ.get("VSR_WINPY") or None,
    "win_python_version": os.environ.get("VSR_WINPY_VERSION") or None,
    "win_python_rc": num("VSR_WINPY_RC"),
    "vensim_info": {"rc": num("VSR_INFO_RC"), "edition": os.environ.get("VSR_EDITION") or None},
    "arm64_emulator_dll": os.environ.get("VSR_HODLL") or None,
    "attempts": attempts,
    "elapsed_s": float(os.environ.get("VSR_ELAPSED") or 0),
    "log_dir": os.environ.get("VSR_LOGDIR"),
    "warnings": warnings,
}
print(json.dumps(payload, ensure_ascii=False, indent=2))
PY
  if [ "$OK" = "1" ] && [ -n "$WINPY" ] && [ "$WINPY_RC" != "0" ]; then exit 4; fi
  if [ "$OK" = "1" ]; then exit 0; fi
  exit 4
fi

# ---- run 模式：在 Wine 的 Windows Python 里执行 skill 命令 ----------------------
if [ $# -lt 1 ]; then
  echo "wine-run.sh: 需要 skill 命令（例如 vensim-selftest --output-dir Z:\\out）" >&2
  usage >&2
  exit 2
fi
if [ -z "$WINPY" ]; then
  echo "wine-run.sh: prefix 里没找到 Windows Python（默认 C:\\python-embed\\python.exe）；设置 VENSIM_SKILL_WIN_PYTHON" >&2
  exit 4
fi
if [ -z "$SKILL_CLI_WIN" ] || [ ! -f "$SKILL_CLI_UNIX" ]; then
  echo "wine-run.sh: 找不到 $SKILL_CLI_UNIX" >&2
  exit 4
fi

if [ "$ARCH" = "aarch64" ]; then
  export HODLL64="${HODLL64:-libarm64ecfex.dll}"
  export HODLL="${HODLL:-wowbox64.dll}"
  if [ "$PAGESIZE" != "4096" ]; then
    log "warning: host pagesize $PAGESIZE != 4096 (16K/64K host); 4K-page emulation risk is recorded"
  fi
fi

OUT_TMP="$LOGDIR/run-stdout.$$"
ERR_TMP="$LOGDIR/run-stderr.$$"
rc=0
run_child "$OUT_TMP" "$ERR_TMP" "$WINE_BIN" "$WINPY" "$SKILL_CLI_WIN" "$@"
rc=$?
cat "$OUT_TMP" 2>/dev/null || true
cat "$ERR_TMP" >&2 2>/dev/null || true
rm -f "$OUT_TMP" "$ERR_TMP"

# ARM64：崩溃（退出码 ≥128）时记录回落 Box64EC 重试
if [ "$ARCH" = "aarch64" ] && [ "$rc" -ge 128 ] && [ "$rc" -ne 124 ] && [ "$rc" -ne 130 ] && [ "$rc" -ne 143 ]; then
  log "FEX run exited with $rc (crash-like); retrying with Box64EC (BOX64_DYNAREC_STRONGMEM=${BOX64_DYNAREC_STRONGMEM:-1})"
  export HODLL64="box64ec.dll"
  export BOX64_DYNAREC_STRONGMEM="${BOX64_DYNAREC_STRONGMEM:-1}"
  printf '{"hop":"run_hodll64","value":"box64ec.dll","rc_previous":%s}\n' "$rc" >> "$LOGDIR/arm64-fallback.jsonl"
  run_child "$OUT_TMP" "$ERR_TMP" "$WINE_BIN" "$WINPY" "$SKILL_CLI_WIN" "$@"
  rc=$?
  cat "$OUT_TMP" 2>/dev/null || true
  cat "$ERR_TMP" >&2 2>/dev/null || true
  rm -f "$OUT_TMP" "$ERR_TMP"
fi

if [ "$rc" -eq 124 ]; then
  echo "wine-run.sh: timeout after ${TIMEOUT}s (exit 5)" >&2
  exit 5
fi
exit "$rc"
