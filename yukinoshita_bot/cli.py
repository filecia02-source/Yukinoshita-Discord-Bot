import asyncio
import inspect
import io
import os
import re
import sys
from pathlib import Path
from google.genai import types

from . import bot

# Pastikan terminal Windows mendukung karakter Unicode & emoji
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

IMAGE_MIME_MAP = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".bmp": "image/bmp",
}


def resolve_user_id() -> int:
    """Mengambil User ID milikmu secara otomatis agar sinkron dengan data Discord."""
    env_owner = os.getenv("OWNER_ID", "").strip()
    if env_owner.isdigit():
        return int(env_owner)

    for path in (bot.MEMORY_FILE, bot.PLANS_FILE):
        data = bot.load_json(path, {})
        if isinstance(data, dict):
            for uid_key in data.keys():
                if str(uid_key).isdigit():
                    return int(uid_key)
    return 0


USER_ID = resolve_user_id()
DISPLAY_NAME = "Reza"


def _check_wants_plan_update(prompt_text: str) -> bool:
    sig = inspect.signature(bot.wants_plan_update)
    if len(sig.parameters) >= 2:
        return bot.wants_plan_update(USER_ID, prompt_text)
    return bot.wants_plan_update(prompt_text)


def extract_local_files(raw_text: str) -> tuple[str, list[Path], list[str]]:
    """
    Mendeteksi lampiran file lokal dari:
    - @"C:\\path\\ke file.png" atau @'path/file.py'
    - @bot.py atau @folder/file.json
    - Drag-and-drop path Windows ("C:\\Users\\...\\error.png" atau C:\\...\\bot.py)
    """
    found_paths: list[Path] = []
    warnings: list[str] = []
    cleaned_text = raw_text

    def _try_register(raw_candidate: str, full_match: str, strict_file_intent: bool) -> None:
        nonlocal cleaned_text
        candidate_str = raw_candidate.strip().strip("\"'")
        if not candidate_str:
            return

        p = Path(candidate_str).expanduser()
        if not p.is_absolute():
            p_cwd = Path.cwd() / p
            p_base = bot.BASE_DIR / p
            if p_cwd.is_file():
                p = p_cwd.resolve()
            elif p_base.is_file():
                p = p_base.resolve()
        else:
            p = p.resolve()

        if p.is_file():
            if p not in found_paths:
                found_paths.append(p)
            cleaned_text = cleaned_text.replace(full_match, f" `{p.name}` ", 1)
        elif strict_file_intent:
            looks_like_path = (
                "/" in candidate_str
                or "\\" in candidate_str
                or bool(Path(candidate_str).suffix)
            )
            if looks_like_path:
                warnings.append(f"File tidak ditemukan: `{candidate_str}`")

    # 1. Pola @"path dengan spasi" atau @'path dengan spasi'
    for m in list(re.finditer(r'@(["\'])(.+?)\1', cleaned_text)):
        _try_register(m.group(2), m.group(0), strict_file_intent=True)

    # 2. Pola @path_tanpa_spasi (misal: @bot.py atau @C:\za\bot.py)
    for m in list(re.finditer(r'(?:(?<=^)|(?<=\s))@([^\s"\']+)', cleaned_text)):
        _try_register(m.group(1), m.group(0), strict_file_intent=True)

    # 3. Pola drag-and-drop path Windows tanpa awalan @ ("C:\..." atau C:\...)
    for m in list(re.finditer(r'(["\'])([A-Za-z]:\\.+?)\1', cleaned_text)):
        _try_register(m.group(2), m.group(0), strict_file_intent=False)

    for m in list(re.finditer(r'(?:(?<=^)|(?<=\s))([A-Za-z]:\\[^\s"\']+)', cleaned_text)):
        _try_register(m.group(1), m.group(0), strict_file_intent=False)

    cleaned_text = re.sub(r"\s+", " ", cleaned_text).strip()
    return cleaned_text, found_paths, warnings


def build_file_parts(file_paths: list[Path]) -> list[types.Part]:
    parts: list[types.Part] = []
    for fpath in file_paths:
        ext = fpath.suffix.lower()
        try:
            raw_bytes = fpath.read_bytes()
        except Exception as e:
            parts.append(types.Part.from_text(text=f"\n[Gagal membaca `{fpath.name}`: {e}]"))
            continue

        if ext in IMAGE_MIME_MAP:
            parts.append(
                types.Part.from_bytes(data=raw_bytes, mime_type=IMAGE_MIME_MAP[ext])
            )
        elif ext == ".pdf":
            extracted_pdf = ""
            try:
                import pypdf  # type: ignore
                reader = pypdf.PdfReader(io.BytesIO(raw_bytes))
                pages_text = [p.extract_text() or "" for p in reader.pages[:15]]
                extracted_pdf = "\n".join(pages_text).strip()[:bot.MAX_FILE_CHARS]
            except Exception:
                extracted_pdf = ""

            if extracted_pdf:
                parts.append(
                    types.Part.from_text(
                        text=f"\n[Isi Dokumen PDF `{fpath.name}`]:\n{extracted_pdf}"
                    )
                )
            else:
                parts.append(
                    types.Part.from_bytes(data=raw_bytes, mime_type="application/pdf")
                )
        else:
            decoded = raw_bytes.decode("utf-8", errors="replace")[:bot.MAX_FILE_CHARS]
            parts.append(
                types.Part.from_text(
                    text=f"\n[Isi File Lokal `{fpath.name}`]:\n```\n{decoded}\n```"
                )
            )
    return parts


async def ask_yukinon_cli(
    prompt_text: str,
    file_paths: list[Path],
    history: list[dict[str, str]],
) -> str:
    if not bot.AI_CLIENTS and bot.CLAUDE_CLIENT is None:
        raise RuntimeError(bot.NO_AI_MESSAGE)

    research_ctx = await bot.fetch_urls_context(prompt_text) if bot.extract_urls(prompt_text) else ""
    wants_search = bot.needs_web_search(prompt_text)

    enable_memory_tag = bot.wants_memory_save(prompt_text)
    enable_plan_tag = _check_wants_plan_update(prompt_text)

    base_contents: list[types.Content] = []
    for turn in history:
        base_contents.append(
            types.Content(
                role=turn["role"],
                parts=[types.Part.from_text(text=turn["text"])],
            )
        )

    current_parts: list[types.Part] = [types.Part.from_text(text=prompt_text)]
    if file_paths:
        current_parts.extend(build_file_parts(file_paths))

    base_contents.append(types.Content(role="user", parts=current_parts))

    full_text = ""
    printed_len = 0
    succeeded = False
    attempt_notes: list[str] = []
    grounding_sources: list[tuple[str, str]] = []
    fallback_search_checked = False
    effective_research_ctx = research_ctx

    print("\nYukinoshita: ", end="", flush=True)

    targets = (
        bot._iter_candidate_targets(gemini_only=True) + bot._iter_candidate_targets(gemini_only=False)
        if wants_search
        else bot._iter_candidate_targets()
    )

    for key_idx, client, model_name in targets:
        is_gemma = model_name.lower().startswith("gemma-")
        if wants_search and is_gemma and not fallback_search_checked:
            fallback_search_checked = True
            if not effective_research_ctx:
                effective_research_ctx = await bot.build_deep_research_context(prompt_text)

        req_contents, req_config = bot.prepare_payload(
            model_name,
            base_contents,
            user_id=USER_ID,
            user_display_name=DISPLAY_NAME,
            research_context=effective_research_ctx,
            enable_memory_tag=enable_memory_tag,
            enable_plan_tag=enable_plan_tag,
            enable_google_search=wants_search,
        )
        for attempt in range(2):
            try:
                stream = await asyncio.wait_for(
                    client.aio.models.generate_content_stream(
                        model=model_name,
                        contents=req_contents,
                        config=req_config,
                    ),
                    timeout=30.0,
                )

                async for chunk in stream:
                    bot._collect_grounding_sources(chunk, grounding_sources)
                    if not chunk.text:
                        continue
                    full_text += chunk.text

                    visible = (
                        full_text.split("[SIMPAN_MEMORI]")[0]
                        .split("[UPDATE_PLAN]")[0]
                    )
                    last_bracket = visible.rfind("[")
                    if last_bracket != -1 and "]" not in visible[last_bracket:]:
                        safe_to_print = visible[:last_bracket]
                    else:
                        safe_to_print = visible

                    if len(safe_to_print) > printed_len:
                        print(safe_to_print[printed_len:], end="", flush=True)
                        printed_len = len(safe_to_print)

                succeeded = True
                break
            except Exception as e:
                err_str = str(e)
                if ("503" in err_str or "UNAVAILABLE" in err_str) and printed_len == 0 and attempt == 0:
                    full_text = ""
                    grounding_sources.clear()
                    await asyncio.sleep(1.5)
                    continue
                if printed_len == 0:
                    bot._record_failure_cooldown(key_idx, model_name, e)
                    attempt_notes.append(
                        f"{model_name} ({bot.key_label(key_idx)}): {bot.summarize_short_error(e)}"
                    )
                    full_text = ""
                    grounding_sources.clear()
                    break
                raise e

        if succeeded:
            break

    if not succeeded:
        print()
        raise RuntimeError("Semua model gagal merespons:\n" + "\n".join(f"- {n}" for n in attempt_notes[-5:]))

    cleaned_text, saved_notes, plan_logs = bot.extract_and_apply_tags(USER_ID, full_text)

    if len(cleaned_text) > printed_len:
        print(cleaned_text[printed_len:], end="", flush=True)
    print()

    if grounding_sources:
        print("\n[Sumber Referensi]")
        for title, uri in grounding_sources[:5]:
            print(f"  • {title}: {uri}")

    if saved_notes:
        print("\n[Memori Permanen Tersimpan]")
        for note in saved_notes:
            print(f"  • {note}")

    if plan_logs:
        print("\n[Plan Diperbarui]")
        for log in plan_logs:
            print(f"  • {log}")

    return cleaned_text


async def main() -> None:
    history: list[dict[str, str]] = []
    print("=" * 62)
    print(f"Yukinoshita Terminal Mode | User ID: {USER_ID}")
    print(f"Model Utama: {bot.FALLBACK_MODELS[0] if bot.FALLBACK_MODELS else '-'}")
    print("Perintah: /plan | /laporan | /memori | /reset | /exit")
    print("Lampiran: @bot.py | @\"C:\\path\\screenshot.png\" | Drag & Drop")
    print("=" * 62)

    while True:
        try:
            user_input = await asyncio.to_thread(input, "\nReza: ")
        except (EOFError, KeyboardInterrupt):
            print("\nMenutup sesi terminal.")
            break

        text = user_input.strip()
        if not text:
            continue

        lower = text.lower()
        if lower in ("/exit", "/keluar", "exit", "quit"):
            print("Yukinoshita: Baiklah. Pastikan pekerjaanmu hari ini tidak terbengkalai.")
            break

        if lower == "/plan":
            print(f"\n{bot.format_plan_display(USER_ID, bot.today_str())}")
            continue

        if lower == "/laporan":
            report = bot.build_d2d_report_text(USER_ID, DISPLAY_NAME)
            print(f"\n{report or 'Belum ada tugas yang selesai hari ini.'}")
            continue

        if lower == "/memori":
            mems = bot.get_user_memories(USER_ID)
            if not mems:
                print("\nMemori permanen masih kosong.")
            else:
                print("\n[Memori Permanen]")
                for idx, m in enumerate(mems, start=1):
                    print(f"  {idx}. {m}")
            continue

        if lower == "/reset":
            history.clear()
            print("\nRiwayat percakapan sesi terminal ini sudah di-reset.")
            continue

        clean_prompt, attached_files, file_warnings = extract_local_files(text)
        for warn in file_warnings:
            print(f"[Peringatan] {warn}")

        if attached_files:
            names = ", ".join(f.name for f in attached_files)
            print(f"[Lampiran Terbaca: {names}]")
            if not clean_prompt:
                clean_prompt = f"Tolong periksa dan analisis file {names} ini."

        # Jalur instan 0-token (hanya jika tidak ada lampiran file)
        if not attached_files:
            instant_reply = bot.try_instant_plan_update(USER_ID, clean_prompt)
            if instant_reply:
                print(f"\nYukinoshita:\n{instant_reply}")
                continue

        try:
            reply = await ask_yukinon_cli(clean_prompt, attached_files, history)
            history_note = clean_prompt
            if attached_files:
                history_note += f" [File: {', '.join(f.name for f in attached_files)}]"
            history.append({"role": "user", "text": history_note})
            history.append({"role": "model", "text": reply})
            if len(history) > bot.MAX_HISTORY * 2:
                history = history[-(bot.MAX_HISTORY * 2):]
        except Exception as e:
            print(f"\n[Error] {e}")


if __name__ == "__main__":
    bot.prepare_data_dir()
    asyncio.run(main())