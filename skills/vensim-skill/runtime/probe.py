#!/usr/bin/env python3
"""跨架构运行时探测（x86_64 / ARM64、Wine、无头显示、容器约束）：纯标准库、只读。

用法：
    python3 runtime/probe.py            # 体检 JSON（缩进 2）
    python3 runtime/probe.py --compact  # 单行 JSON
    python3 runtime/probe.py --install-plan   # 打印 BYO 安装清单（官方 URL/大小/SHA-256）
    python3 runtime/probe.py --json     # 与 --probe 相同

输出给 Personal Agent / MCP 直接解析：stdout 只有一个 JSON 对象。
所有探测只读：不写 Wine 注册表、不启动 Wine 进程（只跑 `wine --version` 与 getconf/ldd 这类只读命令），
不下载任何文件。ARM64 的最优方案与回落链来自公开 Release/文档，本仓库没有在 ARM64 宿主实跑过。
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess  # nosec B404 # 只运行 getconf/ldd/wine --version 这类只读探测命令
import sys
from pathlib import Path

RUNTIME_DIR = Path(__file__).resolve().parent
MANIFEST_PATH = RUNTIME_DIR / "manifest.json"
SKILL_ROOT = RUNTIME_DIR.parent

# /etc/os-release id + VERSION_ID → Hangover 资产里的发行版标记
_HANGOVER_DISTRO_TOKENS = {
    ("debian", "12"): "debian12_bookworm",
    ("debian", "13"): "debian13_trixie",
    ("ubuntu", "22.04"): "ubuntu2204_jammy",
    ("ubuntu", "24.04"): "ubuntu2404_noble",
    ("ubuntu", "25.10"): "ubuntu2510_questing",
    ("ubuntu", "26.04"): "ubuntu2604_resolute",
}

_DLL_NAMES = (
    "libarm64ecfex.dll",
    "box64ec.dll",
    "wowbox64.dll",
    "libwow64fex.dll",
    "libarm64ecfex.so",
    "libwow64fex.so",
)


def _run(cmd: list[str], timeout: float = 5.0) -> tuple[int, str]:
    """运行只读探测命令；可执行文件用绝对路径（shutil.which 解析），失败返回 (-1, "")。"""
    if platform.system() == "Windows" and Path(cmd[0]).suffix.lower() not in {
        ".exe",
        ".com",
        ".bat",
        ".cmd",
    }:
        # Wine 内的 Windows Python 里 PATH 可能含宿主 Unix 脚本（如 wine 本身），CreateProcess 会挂起
        return -1, ""
    try:
        completed = subprocess.run(  # nosec B603 # 绝对路径 + 列表参数
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return completed.returncode, (completed.stdout or "") + (completed.stderr or "")
    except (OSError, subprocess.SubprocessError):
        return -1, ""


def _which(name: str) -> str | None:
    found = shutil.which(name)
    return str(Path(found).resolve()) if found else None


def _normalize_arch(machine: str) -> str:
    value = (machine or "").strip().lower()
    if value in {"x86_64", "amd64", "x64"}:
        return "x86_64"
    if value in {"aarch64", "arm64", "armv8l"}:
        return "aarch64"
    return value or "unknown"


def _pagesize() -> int | None:
    """优先 getconf PAGESIZE（要求如此），其次 os.sysconf，Windows 用 GetSystemInfo。"""
    getconf = _which("getconf")
    if getconf:
        code, out = _run([getconf, "PAGESIZE"], timeout=3)
        if code == 0 and out.strip().isdigit():
            return int(out.strip())
    try:
        return int(os.sysconf("SC_PAGE_SIZE"))
    except (AttributeError, ValueError, OSError):
        pass
    try:
        import ctypes

        class SYSTEM_INFO(ctypes.Structure):
            _fields_ = [
                ("wProcessorArchitecture", ctypes.c_uint16),
                ("wReserved", ctypes.c_uint16),
                ("dwPageSize", ctypes.c_uint32),
                ("lpMinimumApplicationAddress", ctypes.c_void_p),
                ("lpMaximumApplicationAddress", ctypes.c_void_p),
                ("dwActiveProcessorMask", ctypes.c_void_p),
                ("dwNumberOfProcessors", ctypes.c_uint32),
                ("dwProcessorType", ctypes.c_uint32),
                ("dwAllocationGranularity", ctypes.c_uint32),
                ("wProcessorLevel", ctypes.c_uint16),
                ("wProcessorRevision", ctypes.c_uint16),
            ]

        info = SYSTEM_INFO()
        ctypes.windll.kernel32.GetNativeSystemInfo(ctypes.byref(info))
        return int(info.dwPageSize) or None
    except Exception:  # noqa: BLE001 - 非 Windows 或旧系统
        return None


def _distro() -> dict:
    path = Path("/etc/os-release")
    result: dict = {}
    if path.is_file():
        try:
            for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
                if "=" not in raw or raw.lstrip().startswith("#"):
                    continue
                key, _, value = raw.partition("=")
                value = value.strip().strip('"')
                if key.strip() in {"ID", "VERSION_ID", "PRETTY_NAME"}:
                    result[key.strip().lower()] = value
        except OSError:
            pass
    return result


def _libc() -> dict:
    lib, version = platform.libc_ver()
    result = {"name": lib or None, "version": version or None}
    ldd = _which("ldd")
    if ldd:
        code, out = _run([ldd, "--version"], timeout=3)
        first = out.strip().splitlines()[0] if out.strip() else ""
        if code == 0 and first:
            result["ldd_version"] = first[:160]
    return result


def _ulimit_n() -> int | None:
    try:
        import resource

        soft, _hard = resource.getrlimit(resource.RLIMIT_NOFILE)
        return int(soft) if soft != resource.RLIM_INFINITY else None
    except (ImportError, ValueError, OSError):
        return None


def _fstype_for(path: Path) -> str | None:
    try:
        mounts = Path("/proc/mounts").read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None
    target = str(path)
    best = None
    best_len = -1
    for line in mounts:
        parts = line.split()
        if len(parts) < 3:
            continue
        mount_point, fstype = parts[1], parts[2]
        if (target == mount_point or target.startswith(mount_point.rstrip("/") + "/")) and len(
            mount_point
        ) > best_len:
            best, best_len = fstype, len(mount_point)
    return best


def _disk(path: Path) -> dict:
    result = {"path": str(path), "exists": path.exists()}
    if not path.exists():
        return result
    try:
        usage = shutil.disk_usage(path)
        result.update({"free_bytes": usage.free, "total_bytes": usage.total})
    except OSError:
        pass
    fstype = _fstype_for(path)
    if fstype:
        result["fstype"] = fstype
    return result


def _wine_binary(env: dict) -> dict:
    """定位 Wine 可执行文件：显式变量 → 便携包根目录 → PATH。"""
    if platform.system() == "Windows":
        # Windows（含 Wine 内的 Windows Python）用本机 Vensim，不需要探测 Wine
        return {"binary": None, "version": None, "root": None}
    candidates: list[Path] = []
    for key in ("VENSIM_SKILL_WINE_BIN", "WINEBIN"):
        value = env.get(key)
        if value:
            candidates.append(Path(value))
    root = env.get("VENSIM_SKILL_WINE_ROOT")
    if root:
        root_path = Path(root)
        candidates.append(root_path / "bin" / "wine")
        candidates.append(root_path / "bin" / "wine64")
        wine_dir = root_path / "wine"
        if wine_dir.is_dir():
            candidates.extend(sorted(wine_dir.glob("*/bin/wine")))
    path_wine = _which("wine")
    if path_wine:
        candidates.append(Path(path_wine))
    chosen = next((item for item in candidates if item.is_file()), None)
    result: dict = {"binary": str(chosen) if chosen else None, "root": None}
    if chosen is None:
        return result
    wine_root = chosen.parent.parent
    result["root"] = str(wine_root)
    code, out = _run([str(chosen), "--version"], timeout=8)
    result["version"] = out.strip().splitlines()[0] if out.strip() else None
    result["version_ok"] = code == 0
    return result


def _prefix_info(env: dict, wine_root: str | None) -> dict:
    value = env.get("WINEPREFIX")
    portable_root = env.get("VENSIM_SKILL_WINE_ROOT")
    if value:
        prefix = Path(value)
    elif portable_root:
        # 与 wine-run.sh 一致：便携布局的 prefix 在 $VENSIM_SKILL_WINE_ROOT/prefix，
        # 不在 wine 版本目录（$ROOT/wine/<版本>/）下。
        prefix = Path(portable_root) / "prefix"
    elif wine_root:
        prefix = Path(wine_root) / "prefix"
    else:
        prefix = Path.home() / ".wine"
    result = {
        "path": str(prefix),
        "exists": prefix.is_dir(),
        "writable": bool(prefix.is_dir() and os.access(prefix, os.W_OK)),
        "system_reg": (prefix / "system.reg").is_file(),
    }
    if prefix.is_dir():
        try:
            usage = shutil.disk_usage(prefix)
            result["free_bytes"] = usage.free
        except OSError:
            pass
    return result


def _search_dirs(wine_root: str | None, prefix: str | None) -> list[Path]:
    dirs: list[Path] = []
    if wine_root:
        root = Path(wine_root)
        dirs.append(root)
        lib_wine = root / "lib" / "wine"
        if lib_wine.is_dir():
            dirs.extend(sorted(p for p in lib_wine.iterdir() if p.is_dir()))
        dirs.append(root / "lib64" / "wine")
    if prefix:
        dirs.append(Path(prefix) / "drive_c" / "windows" / "system32")
    return dirs


def _wine_dlls(wine_root: str | None, prefix: str | None) -> dict:
    """找 Wine 目录/前缀里已装的 ARM64EC / WoW64 模拟器 DLL（Hangover + FEX/Box64）。"""
    found: dict[str, str] = {}
    for folder in _search_dirs(wine_root, prefix):
        try:
            entries = (
                {item.name.lower(): item for item in folder.iterdir()} if folder.is_dir() else {}
            )
        except OSError:
            continue
        for name in _DLL_NAMES:
            if name not in found and name.lower() in entries:
                found[name] = str(entries[name.lower()])
    return {name: {"present": name in found, "path": found.get(name)} for name in _DLL_NAMES}


def _xvfb_path(env: dict) -> str | None:
    value = env.get("VENSIM_SKILL_XVFB")
    if value and Path(value).is_file():
        return str(value)
    # 与 wine-run.sh 一致：未设 VENSIM_SKILL_SYSROOT 时，便携根目录下的 sysroot 自动生效。
    sysroot = env.get("VENSIM_SKILL_SYSROOT")
    if not sysroot:
        portable_root = env.get("VENSIM_SKILL_WINE_ROOT")
        if portable_root and (Path(portable_root) / "sysroot").is_dir():
            sysroot = str(Path(portable_root) / "sysroot")
    if sysroot:
        for name in ("Xvfb-patched", "Xvfb"):
            candidate = Path(sysroot) / "usr" / "bin" / name
            if candidate.is_file():
                return str(candidate)
    return _which("Xvfb")


def _tmp_info(env: dict) -> dict:
    import tempfile

    tmpdir = Path(env.get("TMPDIR") or tempfile.gettempdir())
    info = _disk(tmpdir)
    info["is_tmpfs"] = info.get("fstype") == "tmpfs"
    return info


def _detect_vensim() -> dict:
    scripts = SKILL_ROOT / "scripts"
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
    try:
        import vensim_editions

        info = vensim_editions.detect_installed()
        candidates = [
            {
                "exe": item.get("exe"),
                "edition": item.get("edition"),
                "version": item.get("version"),
            }
            for item in info.get("candidates", [])
        ]
        return {"detected": bool(candidates), "candidates": candidates}
    except Exception as exc:  # noqa: BLE001 - 探测失败不影响其余字段
        return {"detected": None, "error": f"{type(exc).__name__}: {exc}"}


def collect_facts(env: dict | None = None, include_vensim: bool = True) -> dict:
    env = dict(os.environ if env is None else env)
    machine = platform.machine()
    wine = _wine_binary(env)
    prefix = _prefix_info(env, wine.get("root"))
    facts = {
        "os": platform.system(),
        "arch": _normalize_arch(machine),
        "machine_raw": machine,
        "pagesize": _pagesize(),
        "kernel": platform.release(),
        "python": sys.version.split()[0],
        "libc": _libc(),
        "distro": _distro(),
        "ntsync": Path("/dev/ntsync").exists(),
        "ulimit_n": _ulimit_n(),
        "tmp": _tmp_info(env),
        "headless": {
            "display": env.get("DISPLAY"),
            "wayland_display": env.get("WAYLAND_DISPLAY"),
            "xvfb": _xvfb_path(env),
        },
        "wine": wine,
        "prefix": prefix,
        "wine_dlls": _wine_dlls(wine.get("root"), prefix.get("path")),
        "env": {
            "VENSIM_SKILL_WINE_ROOT": env.get("VENSIM_SKILL_WINE_ROOT"),
            "VENSIM_SKILL_WINE_BIN": env.get("VENSIM_SKILL_WINE_BIN"),
            "VENSIM_SKILL_SYSROOT": env.get("VENSIM_SKILL_SYSROOT"),
            "WINEPREFIX": env.get("WINEPREFIX"),
            "DISPLAY": env.get("DISPLAY"),
        },
        "venv_python": sys.executable,
    }
    if include_vensim:
        facts["vensim"] = _detect_vensim()
    return facts


def load_manifest() -> dict:
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


def match_hangover_asset(manifest: dict, distro: dict | None) -> dict | None:
    """按 /etc/os-release 的 ID + VERSION_ID 从 manifest 里挑 Hangover 资产（12.0-rc3 优先，其次 11.16）。"""
    if not distro:
        return None
    token = _HANGOVER_DISTRO_TOKENS.get((distro.get("id"), distro.get("version_id")))
    if not token:
        return None
    for release in ("hangover-12.0-rc3", "hangover-11.16"):
        entry = manifest.get("runtimes", {}).get(release, {})
        for asset in entry.get("assets", []):
            name = asset.get("name", "")
            if token in name and "dlls" not in name:
                return {"release": release, **asset}
    return None


def recommend(facts: dict, manifest: dict | None = None) -> dict:
    """纯函数：由探测事实给出推荐方案与回落链（便于单测 mock x86_64/aarch64、4K/16K、ntsync）。"""
    os_name = facts.get("os")
    arch = facts.get("arch")
    pagesize = facts.get("pagesize")
    warnings: list[str] = []
    notes: list[str] = []

    if os_name == "Windows":
        return {
            "plan": "windows_native",
            "runtime": "installed-vensim",
            "env": {},
            "fallback_chain": [],
            "warnings": [],
            "notes": [
                "Windows 上直接用本机 Vensim 与 WindowsDriver，不需要 Wine；先跑 vensim-selftest"
            ],
        }
    if os_name != "Linux":
        return {
            "plan": "unsupported_os",
            "runtime": None,
            "env": {},
            "fallback_chain": [],
            "warnings": [f"本探测只覆盖 Linux（x86_64 / aarch64）；当前系统 {os_name}"],
            "notes": ["macOS 不是本技能真机驱动与 Wine 运行时的验证目标"],
        }

    common_env = {"WINEDEBUG": "-all", "WINEDLLOVERRIDES": "mscoree,mshtml="}
    tmp_free = (facts.get("tmp") or {}).get("free_bytes")
    tmp_path = (facts.get("tmp") or {}).get("path") or "tmp"
    if tmp_free is not None and tmp_free < 32 * 1024 * 1024:
        warnings.append(
            f"{tmp_path} 可用空间仅 {tmp_free} 字节（<32 MB）：Xvfb 的 socket/lock 可能起不来"
        )
    ulimit_n = facts.get("ulimit_n")
    if ulimit_n is not None and ulimit_n < 1024:
        warnings.append(f"ulimit -n={ulimit_n} 低于 1024：Wine 可能打不开足够文件描述符")
    if not facts.get("headless", {}).get("xvfb"):
        warnings.append("未找到 Xvfb：无头环境需要 Xvfb（或设置 DISPLAY 指向已有 X 服务器）")
    if not facts.get("ntsync"):
        notes.append(
            "无 /dev/ntsync（内核 < 6.14 或未启用 NTSync）：Wine 11 自动退回旧同步机制；"
            "esync/fsync 在 Wine 11.23 便携构建上不可用，不要靠它们提速"
        )
    if not facts.get("wine", {}).get("binary"):
        warnings.append(
            "未找到 wine 可执行文件：安装系统 Wine 11.x，或设置 VENSIM_SKILL_WINE_BIN/VENSIM_SKILL_WINE_ROOT"
        )

    if arch == "x86_64":
        if pagesize not in (4096, None):
            notes.append(f"x86_64 上页大小 {pagesize} 非常见值（通常 4096）")
        return {
            "plan": "x86_64_linux_wine",
            "runtime": "system-or-portable-wine-11x",
            "wine_version": facts.get("wine", {}).get("version"),
            "env": {**common_env, "PYTHONUTF8": "1"},
            "fallback_chain": [
                {
                    "step": 1,
                    "name": "x86_64 原生 Wine 11.x（wow64/amd64，便携或发行版包）",
                    "env": common_env,
                },
                {
                    "step": 2,
                    "name": "qemu-x86_64 + x86_64 Wine（仅非 x86_64 宿主兜底，慢但语义正确）",
                },
            ],
            "warnings": warnings,
            "notes": notes,
        }

    if arch == "aarch64":
        pagesize_ok = pagesize == 4096
        if not pagesize_ok:
            warnings.append(
                f"宿主页大小 {pagesize} ≠ 4096：Wine 11 的 4K 页模拟官方仅保证简单应用可用；"
                "先跑 runtime check 与 vensim-selftest，失败时考虑 4K 页内核、Box64 0.4.6 假 4K 或 qemu-user"
            )
        notes.append(
            "ARM64 首选 Hangover + FEX：HODLL64=libarm64ecfex.dll（x64 PE），FEX_TSOENABLED 保持默认开（多线程更稳）"
        )
        notes.append(
            "ARM64 未在本仓库验证环境实跑过：耗时与 selftest 通过率必须在 ARM64 宿主上另测并如实记录"
        )
        asset = match_hangover_asset(manifest, facts.get("distro")) if manifest else None
        runtime = "hangover-12.0-rc3 (preferred) / hangover-11.16 (stable)"
        if asset:
            runtime = asset["release"]
            notes.append(f"按发行版匹配到的资产：{asset['name']}")
        elif manifest is not None:
            notes.append(
                "未在 Hangover manifest 里匹配到本发行版资产：可按 glibc 选最接近的包，或自行构建"
            )
        fallbacks = [
            {
                "step": 1,
                "name": "Hangover + FEX",
                "env": {
                    **common_env,
                    "HODLL64": "libarm64ecfex.dll",
                    "HODLL": "wowbox64.dll",
                    "FEX_TSOENABLED": "1",
                },
            },
            {
                "step": 2,
                "name": "Hangover + Box64EC（FEX 崩溃/输出不一致时）",
                "env": {**common_env, "HODLL64": "box64ec.dll", "BOX64_DYNAREC_STRONGMEM": "1"},
                "note": "仍不稳把 BOX64_DYNAREC_STRONGMEM 升到 2；.box64rc 放 %USERPROFILE%",
            },
            {
                "step": 3,
                "name": "Linux Box64 0.4.6 + x86_64 Wine（box64 wine64 app.exe）",
                "env": {**common_env, "BOX64_DYNAREC_STRONGMEM": "1"},
                "note": "0.4.6 起 16K/64K 宿主页的假 4K 大幅改进",
            },
            {
                "step": 4,
                "name": "qemu-x86_64 + x86_64 Wine",
                "note": "最保守的兜底，慢 5–20×",
            },
        ]
        return {
            "plan": "arm64_hangover_fex" if pagesize_ok else "arm64_hangover_fex_16k_pagesize_risk",
            "pagesize_ok": pagesize_ok,
            "runtime": runtime,
            "asset": asset,
            "env": {
                **common_env,
                "PYTHONUTF8": "1",
                "HODLL64": "libarm64ecfex.dll",
                "HODLL": "wowbox64.dll",
            },
            "fallback_chain": fallbacks,
            "warnings": warnings,
            "notes": notes,
        }

    return {
        "plan": "unsupported_arch",
        "runtime": None,
        "env": {},
        "fallback_chain": [],
        "warnings": [f"不支持的架构 {arch}；x86_64 用原生 Wine，aarch64 用 Hangover+FEX/Box64"],
        "notes": [],
    }


def probe_runtime(
    env: dict | None = None,
    include_vensim: bool = True,
    manifest: dict | None = None,
) -> dict:
    facts = collect_facts(env=env, include_vensim=include_vensim)
    loaded = manifest if manifest is not None else load_manifest()
    return {
        "schema": 1,
        "facts": facts,
        "recommendation": recommend(facts, loaded),
        "manifest": {
            "generated": loaded.get("generated"),
            "runtimes": sorted(loaded.get("runtimes", {})),
        },
    }


def install_plan(
    env: dict | None = None, manifest: dict | None = None, facts: dict | None = None
) -> dict:
    """BYO 安装清单：只打印官方 URL/大小/SHA-256 与校验命令，不下载、不改系统。"""
    loaded = manifest if manifest is not None else load_manifest()
    facts = facts if facts is not None else collect_facts(env=env, include_vensim=False)
    rec = recommend(facts, loaded)
    downloads = []
    if rec.get("plan", "").startswith("arm64"):
        asset = rec.get("asset")
        if asset:
            downloads.append(
                {
                    "name": asset["name"],
                    "url": asset["url"],
                    "size": asset["size"],
                    "sha256": asset["sha256"],
                    "verify": (
                        f"curl -fL '{asset['url']}' -o '{asset['name']}' && "
                        f"echo '{asset['sha256']}  {asset['name']}' | sha256sum -c -"
                    ),
                }
            )
        else:
            for release in ("hangover-12.0-rc3", "hangover-11.16"):
                entry = loaded.get("runtimes", {}).get(release, {})
                downloads.append(
                    {
                        "release": release,
                        "release_url": entry.get("release_url"),
                        "assets": [
                            {
                                "name": item["name"],
                                "url": item["url"],
                                "size": item["size"],
                                "sha256": item["sha256"],
                            }
                            for item in entry.get("assets", [])
                        ],
                        "note": "未匹配到发行版：按发行版名选对应 tar（或自行构建）",
                    }
                )
        box = loaded.get("runtimes", {}).get("box64-v0.4.6", {})
        downloads.append(
            {
                "release": "box64-v0.4.6",
                "release_url": box.get("release_url"),
                "assets": [
                    {
                        "name": item["name"],
                        "url": item["url"],
                        "size": item["size"],
                        "sha256": item["sha256"],
                    }
                    for item in box.get("assets", [])
                ],
                "note": "回落用（Box64EC / WowBox64 的 Windows DLL zip；Linux 版走发行版包或源码）",
            }
        )
    vensim = loaded.get("vensim", {})
    installer = vensim.get("installer", {})
    return {
        "schema": 1,
        "generated": loaded.get("generated"),
        "plan": rec.get("plan"),
        "runtime": rec.get("runtime"),
        "downloads": downloads,
        "vensim_installer": {
            "filename": installer.get("filename"),
            "size": installer.get("size"),
            "sha256": installer.get("sha256"),
            "source": installer.get("source"),
            "verify": (
                f"echo '{installer.get('sha256')}  {installer.get('filename')}' | sha256sum -c -"
            ),
            "silent_args": installer.get("silent_args"),
            "note": "BYO：本仓库不下载、不分发 Vensim 安装包；使用者自行从 Ventana 官方获取后核对上面的 SHA-256",
        },
        "steps": [
            "1) python3 runtime/probe.py 查看推荐方案与回落链",
            "2) 按 downloads 里的 curl + sha256sum 命令自行下载并校验运行时（不要提交进仓库或发布包）",
            "3) x86_64：解包/安装 Wine 11.x 后设置 WINEPREFIX；ARM64：tar -xf hangover tar 或 dpkg -x 到自选目录（免 root）",
            "4) 准备 Vensim：Windows 上运行官方安装器（静默参数见上）后把 prefix 拷贝过来，或在 Linux 上用 innoextract 解包"
            "（需合法登记块，innoextract 产物是占位 vrf 不能直接用；不得伪造他人登记信息）",
            "5) 按 references/RUNTIME_WINE.md 设置环境变量（WINEDEBUG=-all、WINEDLLOVERRIDES=mscoree,mshtml=、PYTHONUTF8=1）",
            "6) ./skill.sh runtime check → vensim-info → vensim-selftest",
        ],
        "license_notes": [
            "Hangover: LGPL-2.1；FEX / Box64: MIT；Wine: LGPL-2.1（只记录来源链接，不随仓库分发）",
            "Vensim PLE：个人学习与教育用途免费，商业用途 90 天评估后需购买许可",
            "仓库只内嵌 OFL 1.1 的 Source Han Sans SC 字体，不含任何闭源二进制、安装器、微软字体或第三方 DLL",
        ],
        "warnings": rec.get("warnings", []),
        "notes": [
            "install-plan 只输出命令与校验值，不联网、不下载、不安装",
            "ARM64 的一切结论来自官方 Release/文档，未在 ARM64 宿主实跑",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if "--help" in args or "-h" in args:
        print(__doc__)
        return 0
    compact = "--compact" in args
    try:
        if "--install-plan" in args or "--print-install-plan" in args:
            payload = install_plan()
        else:
            payload = probe_runtime(include_vensim="--no-vensim" not in args)
    except Exception as exc:  # noqa: BLE001 - 探测失败给出一行 JSON 说明
        payload = {"schema": 1, "ok": False, "error": f"{type(exc).__name__}: {exc}"}
        print(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
            if compact
            else json.dumps(payload, ensure_ascii=False, indent=2)
        )
        return 2
    print(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        if compact
        else json.dumps(payload, ensure_ascii=False, indent=2)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
