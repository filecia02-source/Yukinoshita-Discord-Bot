"""Local PC access & agentic build bridge for Yukinoshita (Owner-Only).

Implements Hybrid Option C:
- Fast Path (/pc): PC/bot status, workspace browsing, safe file/log reading,
  and guarded PowerShell command execution (safe vs confirm vs blocked).
- Heavy Build Path (/build): Non-interactive delegation to Antigravity CLI (`agy`)
  scoped strictly to a whitelisted project directory under PC_AGENT_ROOT (default: C:\\za).
"""

from __future__ import annotations

import asyncio
import os
import re
import shutil
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

WIB = timezone(timedelta(hours=7))

DEFAULT_WORKSPACE_ROOT = Path(os.getenv("PC_AGENT_ROOT", r"C:\za")).resolve()

SENSITIVE_FILENAME_PATTERNS = (
    re.compile(r"^\.env(\..+)?$", re.IGNORECASE),
    re.compile(r".*\.(pem|key|pfx|p12|jks|keystore)$", re.IGNORECASE),
    re.compile(r"^(id_rsa|id_ed25519)(\.pub)?$", re.IGNORECASE),
    re.compile(r"^(credentials|secrets|token|tokens)\.json$", re.IGNORECASE),
)

BLOCKED_COMMAND_PATTERNS = (
    re.compile(r"\b(format|diskpart|bcdedit|sfc|dism)\b", re.IGNORECASE),
    re.compile(r"\b(shutdown|restart-computer|stop-computer|logoff)\b", re.IGNORECASE),
    re.compile(r"\breg\s+(delete|add)\b", re.IGNORECASE),
    re.compile(r"\bremove-item\b.*(\bc:\\windows\b|\bc:\\program\s*files\b|\bc:\\users\\[^\\]+\\appdata\b)", re.IGNORECASE),
    re.compile(r"\b(rm\s+-rf\s+/|del\s+/s\s+/q\s+c:\\)", re.IGNORECASE),
    re.compile(r"\bcipher\s+/w\b", re.IGNORECASE),
)

# Read-only / verification commands that can run without extra confirmation
# (only when there are NO shell chaining / redirection operators).
CHAIN_OR_REDIRECT_PATTERN = re.compile(r"[;&|`<>]|\$\(")

SAFE_COMMAND_PATTERNS = (
    re.compile(r"^git\s+(status|log|diff|branch|show)\b", re.IGNORECASE),
    re.compile(r"^(dir|ls|pwd|whoami|hostname)\b", re.IGNORECASE),
    re.compile(r"^get-(childitem|location|date|process)\b", re.IGNORECASE),
    re.compile(r"^(python|py|\.\\\.venv\\scripts\\python(\.exe)?)\s+-m\s+(unittest|pytest)\b", re.IGNORECASE),
    re.compile(r"^node\s+--check\b", re.IGNORECASE),
    re.compile(r"^npm(\.cmd)?\s+test\b", re.IGNORECASE),
    re.compile(r"^(where|where\.exe|get-command)\b", re.IGNORECASE),
)

VALID_AGY_MODES = ("auto", "accept-edits", "plan")

CASUAL_NON_COMMAND_PREFIXES = re.compile(
    r"^\s*(kemarin|tadi|barusan|aku\s+(habis|baru|lagi\s+cerita|cuma|cuman)|menurutmu|gimana\s+kalau|kira-kira)\b",
    re.IGNORECASE,
)


def project_aliases() -> list[tuple[str, tuple[str, ...]]]:
    """Nama panggilan proyek dari `.env`: `folder=alias 1|alias 2;induk/anak=alias 3`."""
    found = [("discord-gemini-bot", ("bot yukinoshita", "yukinoshita bot"))]
    for entry in os.environ.get("PC_AGENT_ALIASES", "").split(";"):
        folder, _, names = entry.partition("=")
        aliases = tuple(name.strip().lower() for name in names.split("|") if name.strip())
        if folder.strip() and aliases:
            found.append((folder.strip(), aliases))
    return found


BUILD_ACTION_VERB_PATTERN = re.compile(
    r"\b(build|rebuild|compile|fix|benerin|perbaiki|tambah|tambahin|tambahkan|"
    r"ubah|ubahin|edit|refactor|update|implement|pasang|bikin|bikinin|buat|buatkan|"
    r"hapus|rapikan|optimalkan|tes|test|plan)\b",
    re.IGNORECASE,
)

INSPECT_ACTION_VERB_PATTERN = re.compile(
    r"\b(buka|cek|periksa|analisa|analisis|analyze|rangkum|ringkas|summarize|"
    r"review|audit|jelaskan|jelasin|explain|inspect|pelajari|telusuri|cari|carikan|lihat)\b",
    re.IGNORECASE,
)


@dataclass
class NaturalPcIntent:
    action: str  # "status" | "usage" | "list" | "baca" | "tail" | "jalankan" | "build"
    target: str = ""
    command: str = ""
    task: str = ""
    mode: str = "auto"


@dataclass
class CommandResult:
    ok: bool
    exit_code: int
    stdout: str
    stderr: str
    duration_sec: float
    timed_out: bool
    cwd: str

    def combined_output(self, max_chars: int = 3500) -> str:
        parts = []
        if self.stdout.strip():
            parts.append(self.stdout.strip())
        if self.stderr.strip():
            parts.append(f"[STDERR]\n{self.stderr.strip()}")
        text = "\n\n".join(parts) or "(tidak ada output)"
        if len(text) > max_chars:
            text = text[: max_chars - 40] + "\n... [output dipotong, lihat lampiran]"
        return text


def get_workspace_root(root: Optional[Path] = None) -> Path:
    return (root or Path(os.getenv("PC_AGENT_ROOT", str(DEFAULT_WORKSPACE_ROOT)))).resolve()


def resolve_workspace_path(rel_path: str = "", root: Optional[Path] = None) -> Path:
    """Resolve a path strictly inside workspace root. Raises PermissionError if outside."""
    base = get_workspace_root(root)
    cleaned = (rel_path or "").strip()
    if not cleaned or cleaned in {".", "./", ".\\"}:
        return base

    candidate = Path(cleaned)
    resolved = candidate.resolve() if candidate.is_absolute() else (base / candidate).resolve()
    try:
        resolved.relative_to(base)
    except ValueError as exc:
        raise PermissionError(
            f"Akses ditolak: path `{rel_path}` berada di luar workspace yang diizinkan (`{base}`)."
        ) from exc
    return resolved


def is_sensitive_file(path: Path) -> bool:
    name = path.name
    return any(pattern.match(name) for pattern in SENSITIVE_FILENAME_PATTERNS)


def classify_command_risk(command: str) -> tuple[str, str]:
    """Classify a PowerShell command into ('blocked' | 'safe' | 'confirm', reason)."""
    cmd = (command or "").strip()
    if not cmd:
        return ("blocked", "Perintah kosong.")

    for pattern in BLOCKED_COMMAND_PATTERNS:
        if pattern.search(cmd):
            return ("blocked", "Perintah sistem berisiko tinggi diblokir otomatis demi keamanan PC.")

    if CHAIN_OR_REDIRECT_PATTERN.search(cmd):
        return ("confirm", "Perintah memakai operator chaining/redirection sehingga butuh konfirmasi.")

    for pattern in SAFE_COMMAND_PATTERNS:
        if pattern.match(cmd):
            return ("safe", "Perintah baca/verifikasi aman.")

    return ("confirm", "Perintah berpotensi mengubah file atau menjalankan proses; butuh konfirmasi owner.")


def discover_projects(root: Optional[Path] = None) -> list[str]:
    """Return available project folders under workspace root for autocomplete."""
    base = get_workspace_root(root)
    if not base.exists() or not base.is_dir():
        return []
    projects: list[str] = []
    for entry in sorted(base.iterdir(), key=lambda p: p.name.lower()):
        if not entry.is_dir() or entry.name.startswith("."):
            continue
        projects.append(entry.name)
        # Subfolder ikut ditawarkan kalau diberi nama panggilan.
        for folder, _ in project_aliases():
            parent, _, child = folder.partition("/")
            if child and parent.lower() == entry.name.lower() and (entry / child).is_dir():
                projects.append(folder)
    return projects[:25]


def list_workspace_dir(
    rel_path: str = "",
    root: Optional[Path] = None,
    max_items: int = 45,
) -> str:
    target = resolve_workspace_path(rel_path, root=root)
    if not target.exists():
        raise FileNotFoundError(f"Folder tidak ditemukan: `{target}`")
    if not target.is_dir():
        raise NotADirectoryError(f"Path bukan folder: `{target}`")

    entries = sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
    lines = [f"📁 `{target}` ({len(entries)} item)"]
    for entry in entries[:max_items]:
        if entry.is_dir():
            lines.append(f"  📂 {entry.name}/")
        else:
            try:
                size = entry.stat().st_size
                size_str = f"{size / 1024:.1f} KB" if size >= 1024 else f"{size} B"
            except OSError:
                size_str = "?"
            tag = " 🔒" if is_sensitive_file(entry) else ""
            lines.append(f"  📄 {entry.name} ({size_str}){tag}")
    if len(entries) > max_items:
        lines.append(f"  ... dan {len(entries) - max_items} item lainnya.")
    return "\n".join(lines)


def read_workspace_file(
    rel_path: str,
    max_lines: int = 120,
    tail: bool = False,
    root: Optional[Path] = None,
) -> str:
    target = resolve_workspace_path(rel_path, root=root)
    if not target.exists():
        raise FileNotFoundError(f"File tidak ditemukan: `{target}`")
    if not target.is_file():
        raise IsADirectoryError(f"Path adalah folder, bukan file: `{target}`")
    if is_sensitive_file(target):
        raise PermissionError(
            f"File `{target.name}` diblokir otomatis dari pembacaan Discord karena berisi rahasia/kredensial."
        )

    raw_bytes = target.read_bytes()
    if b"\x00" in raw_bytes[:2048]:
        raise ValueError(f"File `{target.name}` adalah file biner dan tidak bisa dibaca sebagai teks.")

    text = raw_bytes.decode("utf-8", errors="replace")
    all_lines = text.splitlines()
    total = len(all_lines)
    max_lines = max(10, min(max_lines, 300))

    if total <= max_lines:
        selected = all_lines
        header = f"📄 `{target}` ({total} baris)"
    elif tail:
        selected = all_lines[-max_lines:]
        header = f"📄 `{target}` ({max_lines} baris terakhir dari {total})"
    else:
        selected = all_lines[:max_lines]
        header = f"📄 `{target}` ({max_lines} baris pertama dari {total})"

    body = "\n".join(selected)
    return f"{header}\n```\n{body}\n```"


def find_agy_executable() -> Optional[str]:
    env_bin = os.getenv("AGY_BIN", "").strip()
    if env_bin and Path(env_bin).is_file():
        return env_bin
    from_path = shutil.which("agy")
    if from_path:
        return from_path
    default_win = Path.home() / "AppData" / "Local" / "agy" / "bin" / "agy.exe"
    if default_win.is_file():
        return str(default_win)
    return None


async def _exec_subprocess(
    args: list[str],
    cwd: Path,
    timeout_sec: int,
) -> CommandResult:
    started = time.monotonic()
    proc = await asyncio.create_subprocess_exec(
        *args,
        cwd=str(cwd),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    timed_out = False
    try:
        stdout_b, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=timeout_sec)
    except asyncio.TimeoutError:
        timed_out = True
        try:
            proc.kill()
        except ProcessLookupError:
            pass
        stdout_b, stderr_b = await proc.communicate()

    duration = round(time.monotonic() - started, 2)
    exit_code = -1 if timed_out else (proc.returncode if proc.returncode is not None else -1)
    stdout = stdout_b.decode("utf-8", errors="replace")
    stderr = stderr_b.decode("utf-8", errors="replace")
    if timed_out:
        stderr = (stderr + f"\n[TIMEOUT setelah {timeout_sec} detik]").strip()
    return CommandResult(
        ok=(not timed_out and exit_code == 0),
        exit_code=exit_code,
        stdout=stdout,
        stderr=stderr,
        duration_sec=duration,
        timed_out=timed_out,
        cwd=str(cwd),
    )


async def run_powershell_command(
    command: str,
    rel_cwd: str = "",
    timeout_sec: int = 90,
    root: Optional[Path] = None,
) -> CommandResult:
    risk, reason = classify_command_risk(command)
    if risk == "blocked":
        raise PermissionError(reason)

    cwd = resolve_workspace_path(rel_cwd, root=root)
    if not cwd.exists() or not cwd.is_dir():
        raise FileNotFoundError(f"Direktori kerja tidak ditemukan: `{cwd}`")

    return await _exec_subprocess(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-Command",
            command,
        ],
        cwd=cwd,
        timeout_sec=max(5, min(timeout_sec, 300)),
    )


async def get_pc_status(root: Optional[Path] = None) -> str:
    base = get_workspace_root(root)
    ps_script = (
        "$os = Get-CimInstance Win32_OperatingSystem; "
        "$cpu = (Get-CimInstance Win32_Processor | Measure-Object -Property LoadPercentage -Average).Average; "
        "$ramTotal = [math]::Round($os.TotalVisibleMemorySize / 1MB, 1); "
        "$ramFree = [math]::Round($os.FreePhysicalMemory / 1MB, 1); "
        "$ramUsed = [math]::Round($ramTotal - $ramFree, 1); "
        "$disk = Get-CimInstance Win32_LogicalDisk -Filter \"DeviceID='C:'\"; "
        "$diskFree = [math]::Round($disk.FreeSpace / 1GB, 1); "
        "$diskTotal = [math]::Round($disk.Size / 1GB, 1); "
        "$uptime = (Get-Date) - $os.LastBootUpTime; "
        "$upStr = ('{0}d {1}h {2}m' -f $uptime.Days, $uptime.Hours, $uptime.Minutes); "
        "$procs = Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^(python|node|agy|electron)' } | "
        "Select-Object -First 8 Name, ProcessId, CommandLine; "
        "Write-Output \"Host: $env:COMPUTERNAME | Uptime: $upStr\"; "
        "Write-Output \"CPU: $cpu% | RAM: $ramUsed / $ramTotal GB | Disk C: $diskFree GB bebas / $diskTotal GB\"; "
        "Write-Output '--- Proses Aktif (python/node/agy/electron) ---'; "
        "foreach ($p in $procs) { "
        "  $cmd = if ($p.CommandLine) { $p.CommandLine.Substring(0, [math]::Min(95, $p.CommandLine.Length)) } else { $p.Name }; "
        "  Write-Output \"[$($p.ProcessId)] $($p.Name): $cmd\" "
        "}"
    )
    res = await _exec_subprocess(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps_script],
        cwd=base if base.exists() else Path.cwd(),
        timeout_sec=20,
    )
    projects = discover_projects(base)
    agy_bin = find_agy_executable()
    proj_line = ", ".join(f"`{p}`" for p in projects[:12]) if projects else "(tidak ditemukan)"
    agy_line = f"`{agy_bin}`" if agy_bin else "⚠️ Tidak ditemukan"
    return (
        f"**🖥️ Status PC Lokal**\n"
        f"```\n{res.combined_output(1400)}\n```\n"
        f"• **Workspace:** `{base}`\n"
        f"• **Proyek terdeteksi:** {proj_line}\n"
        f"• **Engine Build (`agy`):** {agy_line}"
    )


def format_agy_usage_output(raw_output: str) -> str:
    """Format tab-separated `agy usage` output into a clean Discord summary with WIB reset times."""
    lines = [line.strip() for line in (raw_output or "").splitlines() if line.strip()]
    if not lines:
        return "⚠️ Output `agy usage` kosong."

    groups: dict[str, list[str]] = {}
    for line in lines:
        parts = [p.strip() for p in line.split("\t")]
        if len(parts) < 3:
            groups.setdefault("Info", []).append(f"• {line}")
            continue
        group_name, limit_label, remaining = parts[0], parts[1], parts[2]
        reset_raw = parts[3] if len(parts) >= 4 else ""

        bar = ""
        pct_match = re.match(r"^(\d+)%$", remaining)
        if pct_match:
            pct = max(0, min(100, int(pct_match.group(1))))
            filled = round(pct / 10)
            bar = f"`{'█' * filled}{'░' * (10 - filled)}` **{pct}%**"
        else:
            bar = f"`{remaining}`"

        reset_str = ""
        if reset_raw:
            try:
                dt = datetime.fromisoformat(reset_raw.replace("Z", "+00:00")).astimezone(WIB)
                reset_str = f" (reset: `{dt.strftime('%d %b %H:%M WIB')}`)"
            except ValueError:
                reset_str = f" (reset: `{reset_raw}`)"

        groups.setdefault(group_name, []).append(f"• **{limit_label}:** {bar}{reset_str}")

    out = ["**📊 Kuota & Limit Agent (`agy usage`)**"]
    for group_name, entries in groups.items():
        out.append(f"\n**{group_name}**")
        out.extend(entries)
    return "\n".join(out)


async def get_agy_usage(root: Optional[Path] = None) -> str:
    agy_bin = find_agy_executable()
    if not agy_bin:
        raise FileNotFoundError(
            "Antigravity CLI (`agy`) tidak ditemukan di PATH atau `AppData\\Local\\agy\\bin\\agy.exe`."
        )
    base = get_workspace_root(root)
    res = await _exec_subprocess(
        [agy_bin, "usage"],
        cwd=base if base.exists() else Path.cwd(),
        timeout_sec=20,
    )
    if not res.ok:
        raise RuntimeError(res.combined_output(800))
    return format_agy_usage_output(res.stdout)


DEEP_RESEARCH_TRIGGER_PATTERN = re.compile(
    r"\b(riset\s+mendalam|deep\s+research|riset\s+(?:pakai|pake|via|lewat)\s+(?:agent|agy)|"
    r"cari\s+tah?u\s+detail|riset\s+detail)\b",
    re.IGNORECASE,
)


def extract_deep_research_topic(text: str) -> Optional[str]:
    """Detect explicit deep-research triggers and return the cleaned topic."""
    raw = (text or "").strip()
    if not raw or not DEEP_RESEARCH_TRIGGER_PATTERN.search(raw):
        return None
    cleaned = DEEP_RESEARCH_TRIGGER_PATTERN.sub("", raw).strip(" :,-.?!")
    return cleaned or raw


async def run_agy_research(
    topic: str,
    timeout_sec: int = 180,
    root: Optional[Path] = None,
) -> CommandResult:
    """Run read-only web research via Antigravity CLI (`agy --mode plan`) and return findings."""
    cleaned = (topic or "").strip()
    if not cleaned:
        raise ValueError("Topik riset tidak boleh kosong.")

    agy_bin = find_agy_executable()
    if not agy_bin:
        raise FileNotFoundError(
            "Antigravity CLI (`agy`) tidak ditemukan di PATH atau `AppData\\Local\\agy\\bin\\agy.exe`."
        )

    timeout_sec = max(30, min(timeout_sec, 420))
    research_prompt = (
        "Kamu bertugas sebagai peneliti web read-only di belakang layar untuk Yukinoshita. "
        "JANGAN membaca, mengedit, atau menjalankan perintah terhadap file lokal di komputer. "
        "Lakukan riset web mendalam tentang topik berikut menggunakan pencarian web dari beberapa sumber tepercaya. "
        "Sajikan temuan faktual secara ringkas, objektif, dan terstruktur dalam bahasa Indonesia "
        "(sertakan angka, tanggal, atau perbandingan penting, lalu daftar 2-5 tautan sumber utama di bagian akhir).\n\n"
        f"Topik riset:\n{cleaned}"
    )

    base = get_workspace_root(root)
    cwd = base if base.exists() and base.is_dir() else Path.cwd()
    args = [
        agy_bin,
        "--dangerously-skip-permissions",
        "--mode",
        "plan",
        "--output-format",
        "text",
        "--print-timeout",
        f"{timeout_sec}s",
        f"--print={research_prompt}",
    ]
    return await _exec_subprocess(args, cwd=cwd, timeout_sec=timeout_sec + 15)


async def run_agy_build(
    task_prompt: str,
    project_rel_path: str = "",
    mode: str = "auto",
    timeout_sec: int = 480,
    root: Optional[Path] = None,
) -> CommandResult:
    """Delegate a coding/build task to Antigravity CLI (`agy --print`) inside a whitelisted project."""
    task = (task_prompt or "").strip()
    if not task:
        raise ValueError("Deskripsi tugas build tidak boleh kosong.")

    if mode not in VALID_AGY_MODES:
        raise ValueError(f"Mode tidak valid: `{mode}`. Pilih salah satu: {', '.join(VALID_AGY_MODES)}.")

    agy_bin = find_agy_executable()
    if not agy_bin:
        raise FileNotFoundError(
            "Antigravity CLI (`agy`) tidak ditemukan di PATH atau `AppData\\Local\\agy\\bin\\agy.exe`."
        )

    project_dir = resolve_workspace_path(project_rel_path, root=root)
    if not project_dir.exists() or not project_dir.is_dir():
        raise FileNotFoundError(f"Folder proyek tidak ditemukan: `{project_dir}`")

    timeout_sec = max(30, min(timeout_sec, 900))
    wrapped_prompt = (
        f"Kamu sedang dipanggil secara non-interaktif oleh Yukinoshita untuk owner di folder proyek `{project_dir}`. "
        "Kerjakan tugas berikut dengan rapi, batasi perubahan di dalam folder proyek ini, jalankan tes/build yang relevan "
        "untuk memverifikasi hasilnya, dan tutup dengan ringkasan singkat dalam bahasa Indonesia (file yang diubah, status tes/build, dan lokasi output jika ada).\n\n"
        f"Tugas owner:\n{task}"
    )

    args = [
        agy_bin,
        "--dangerously-skip-permissions",
        "--mode",
        mode,
        "--output-format",
        "text",
        "--print-timeout",
        f"{timeout_sec}s",
        "--add-dir",
        str(project_dir),
        f"--print={wrapped_prompt}",
    ]
    return await _exec_subprocess(args, cwd=project_dir, timeout_sec=timeout_sec + 15)


def _match_project_in_text(text: str, root: Optional[Path] = None) -> Optional[str]:
    lowered = text.lower()
    available = discover_projects(root)
    available_map = {p.lower(): p for p in available}

    # 1. Exact project folder name match (longest first so parent/child beats parent)
    for proj in sorted(available, key=len, reverse=True):
        if re.search(rf"(?<![\w\-/]){re.escape(proj.lower())}(?![\w\-/])", lowered):
            return proj

    # 2. Friendly aliases mapped to existing project folders
    for canonical, aliases in project_aliases():
        if canonical.lower() not in available_map:
            continue
        for alias in aliases:
            if re.search(rf"(?<![\w\-/]){re.escape(alias)}(?![\w\-/])", lowered):
                return available_map[canonical.lower()]

    return None


def parse_natural_pc_request(
    text: str,
    root: Optional[Path] = None,
) -> Optional[NaturalPcIntent]:
    """Parse natural owner DM text into a guarded PC/build intent, or None for normal chat."""
    raw = (text or "").strip()
    if not raw or raw.startswith("/"):
        return None
    if CASUAL_NON_COMMAND_PREFIXES.search(raw):
        return None

    lowered = raw.lower()

    # 0. agy CLI quota / weekly / daily usage check
    if re.search(
        r"\b(kuota|usage|limit)\b.*\b(agy|agent|weekly|daily|mingguan|harian|5\s*jam)\b"
        r"|\b(agy|agent)\b.*\b(kuota|usage|limit|sisa)\b",
        lowered,
    ):
        return NaturalPcIntent(action="usage")

    # 1. PC status check
    if re.search(
        r"\b(cek|lihat|status|kondisi|info)\b.*\b(pc|komputer|laptop|cpu|ram|proses\s+pc)\b"
        r"|\b(pc|komputer|laptop)\s+(status|sehat|aman|gimana)\b",
        lowered,
    ):
        return NaturalPcIntent(action="status")

    # 2. Run PowerShell command (explicit verb + backticked command or 'perintah ...')
    cmd_bt = re.search(
        r"\b(?:jalankan|run|eksekusi)\s+(?:perintah\s+|cmd\s+|command\s+)?`([^`]+)`(?:\s+(?:di|pada|in)\s+([^\s`]+))?",
        raw,
        flags=re.IGNORECASE,
    )
    if cmd_bt:
        cmd_str = cmd_bt.group(1).strip()
        target_dir = (cmd_bt.group(2) or "").strip().strip("`.,")
        if not target_dir:
            target_dir = _match_project_in_text(raw, root=root) or ""
        return NaturalPcIntent(action="jalankan", target=target_dir, command=cmd_str)

    cmd_plain = re.match(
        r"^(?:tolong\s+)?(?:jalankan|run|eksekusi)\s+(?:perintah|cmd|powershell)\s+(.+)$",
        raw,
        flags=re.IGNORECASE,
    )
    if cmd_plain:
        return NaturalPcIntent(action="jalankan", target="", command=cmd_plain.group(1).strip())

    # 3. Read file or tail log
    read_match = re.search(
        r"\b(?:baca|bacain|lihat|cek|tampilkan)\s+(?:isi\s+)?(?:file|log|kode)\s+([^\s`\"']+)",
        raw,
        flags=re.IGNORECASE,
    )
    if read_match:
        target_file = read_match.group(1).strip(".,;:`\"'")
        is_tail = bool(re.search(r"\b(log|tail|terakhir|akhir)\b", lowered))
        return NaturalPcIntent(action="tail" if is_tail else "baca", target=target_file)

    # 4. List folder
    list_match = re.search(
        r"\b(?:lihat|cek|buka|list|daftar)\s+(?:isi\s+)?(?:folder|dir|direktori)(?:\s+([^\s`\"']+))?",
        raw,
        flags=re.IGNORECASE,
    )
    if list_match:
        target_dir = (list_match.group(1) or "").strip(".,;:`\"'")
        return NaturalPcIntent(action="list", target=target_dir)

    # 5. Heavy Build / Coding Agent or Project Inspection delegation
    matched_project = _match_project_in_text(raw, root=root)
    if matched_project:
        is_build = bool(BUILD_ACTION_VERB_PATTERN.search(raw))
        is_inspect = bool(INSPECT_ACTION_VERB_PATTERN.search(raw))
        if is_build or is_inspect:
            wants_plan = (
                (not is_build and is_inspect)
                or bool(re.search(r"\b(plan\s+only|rencana\s+saja|buat\s+rencana|bikin\s+plan)\b", lowered))
                or bool(re.match(r"^\s*plan\b", lowered))
            )
            return NaturalPcIntent(
                action="build",
                target=matched_project,
                task=raw,
                mode="plan" if wants_plan else "auto",
            )

    return None
