import os
import ast
import shutil
import logging
from io import BytesIO
from tools._lk import function_tool, RunContext
from tools.base import (
    _get_genai_client,
    _get_llm_model_with_fallback,
    resolve_path
)

# --- Edição de código: escopo restrito, confirmação do usuário (confirmations.py) e backup ---
_EDITABLE_EXTENSIONS = {".py", ".js", ".ts", ".json", ".md", ".txt", ".html", ".css", ".sql"}


def _editable_path(filename):
    """Resolve o arquivo (restrito às pastas Jarvis/Analise-Quant) e valida a extensão."""
    filepath = resolve_path(filename)
    if not filepath:
        return None, f"File '{filename}' not found in Jarvis or Analise-Quant folders."
    name = os.path.basename(filepath).lower()
    if name == ".env" or os.path.splitext(name)[1] not in _EDITABLE_EXTENSIONS:
        return None, f"Editing '{filename}' is not allowed, sir."
    return filepath, None


def _check_python(filepath, content):
    """Retorna uma mensagem de erro se o .py resultante não compilar; senão None."""
    if filepath.lower().endswith(".py"):
        try:
            ast.parse(content)
        except SyntaxError as e:
            return f"The resulting code would have a syntax error (line {e.lineno}): {e.msg}. Nothing was changed."
    return None


def _write_with_backup(filepath, content):
    shutil.copy2(filepath, filepath + ".bak")
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(content)


def _screenshot_image(region: dict | None = None):
    import pyautogui
    from PIL import Image, ImageGrab

    if isinstance(region, dict):
        # 1. Coordenadas físicas absolutas (multi-monitor + DPI Windows via Electron dipToScreenRect)
        phys = region.get("phys_rect")
        if isinstance(phys, dict) and all(k in phys for k in ("x", "y", "width", "height")):
            x, y, w, h = int(phys["x"]), int(phys["y"]), int(phys["width"]), int(phys["height"])
            if w > 5 and h > 5:
                try:
                    return ImageGrab.grab(bbox=(x, y, x + w, y + h), all_screens=True)
                except Exception:
                    pass

        # 2. Coordenadas normalizadas [0..1] relativas à tela inteira
        if all(k in region for k in ("nx", "ny", "nw", "nh")):
            full = pyautogui.screenshot()
            fw, fh = full.size
            x1 = max(0, min(fw - 1, int(float(region["nx"]) * fw)))
            y1 = max(0, min(fh - 1, int(float(region["ny"]) * fh)))
            x2 = max(x1 + 5, min(fw, int((float(region["nx"]) + float(region["nw"])) * fw)))
            y2 = max(y1 + 5, min(fh, int((float(region["ny"]) + float(region["nh"])) * fh)))
            cropped = full.crop((x1, y1, x2, y2))
            full.close()
            return cropped

        # 3. Coordenadas em pixels (x, y, width, height)
        if all(k in region for k in ("x", "y", "width", "height")):
            x, y, w, h = int(region["x"]), int(region["y"]), int(region["width"]), int(region["height"])
            if w > 5 and h > 5:
                full = pyautogui.screenshot()
                cropped = full.crop((max(0, x), max(0, y), min(full.width, x + w), min(full.height, y + h)))
                full.close()
                return cropped

    buf = BytesIO()
    pyautogui.screenshot().save(buf, format="PNG")
    buf.seek(0)
    return Image.open(buf)


def _analyze_screenshot(
    query: str,
    region: dict | None = None,
    audio_base64: str = "",
    audio_mime: str = "audio/webm",
) -> str:
    """Tira um print (ou recorte Draw-to-Focus) e pergunta ao Gemini Vision (síncrono)."""
    import base64
    from google.genai import types as gt
    from api_manager import is_quota_error, rotate_google_key

    img = _screenshot_image(region=region)
    try:
        scope_note = " desta região selecionada da tela" if region else " da tela"
        if audio_base64:
            prompt = (
                f"O usuário selecionou esta área{scope_note} e gravou uma pergunta por áudio. "
                "Ouça o áudio, analise a imagem e responda em português de forma clara e precisa."
            )
            raw_b64 = audio_base64.split(",", 1)[1] if "," in audio_base64 else audio_base64
            mime = (audio_mime or "audio/webm").split(";")[0].strip()
            contents = [prompt, img, gt.Part.from_bytes(data=base64.b64decode(raw_b64), mime_type=mime)]
        else:
            q = (query or "").strip() or "Descreva o que está visível."
            prompt = (
                f"O usuário está perguntando sobre{scope_note}: '{q}'. "
                "Analise a imagem com atenção e responda de forma curta e precisa em português."
            )
            contents = [prompt, img]

        import cost_tracker
        for attempt in range(2):
            try:
                with cost_tracker.task("visão"):
                    resp = _get_genai_client().models.generate_content(model=_get_llm_model_with_fallback(), contents=contents)
                return resp.text or "Não consegui interpretar a tela."
            except Exception as e:
                if attempt == 0 and is_quota_error(e) and rotate_google_key("screenshot vision quota"):
                    continue
                raise
    except Exception as e:
        logging.error(f"Erro na análise de tela: {e}")
        return f"Falha ao analisar a tela: {e}"
    finally:
        img.close()


def _ocr_screen(region: dict | None = None) -> str:
    from api_manager import is_quota_error, rotate_google_key
    img = _screenshot_image(region=region)
    try:
        import cost_tracker
        for attempt in range(2):
            try:
                with cost_tracker.task("visão"):
                    resp = _get_genai_client().models.generate_content(
                        model=_get_llm_model_with_fallback(),
                        contents=["Extract and return ALL visible text from this screenshot exactly as it appears. "
                                  "Do not summarize or interpret — return only the raw text.", img],
                    )
                return resp.text or ""
            except Exception as e:
                if attempt == 0 and is_quota_error(e) and rotate_google_key("ocr quota"):
                    continue
                raise
    except Exception as e:
        logging.error(f"Erro no OCR da tela: {e}")
        return f"Falha no OCR da tela: {e}"
    finally:
        img.close()


@function_tool()
async def analyze_screen(
    context: RunContext,  # type: ignore
    query: str,
    region_json: str = "") -> str:
    """
    Take a screenshot (or a cropped region if region_json is given) and analyze it with Gemini Vision to answer a question about what's on the screen.
    """
    import asyncio
    import json
    try:
        region = json.loads(region_json) if region_json and region_json.strip().startswith("{") else None
        return await asyncio.to_thread(_analyze_screenshot, query, region)
    except Exception as e:
        logging.error(f"Vision error: {e}")
        return f"Sir, I had trouble seeing the screen. Error: {str(e)}"


@function_tool()
async def extract_text_from_screen(context: RunContext, region_json: str = "") -> str:  # type: ignore
    """
    Take a screenshot (or cropped region) and extract all visible text from it using Gemini Vision.
    """
    import asyncio
    import json
    try:
        region = json.loads(region_json) if region_json and region_json.strip().startswith("{") else None
        return await asyncio.to_thread(_ocr_screen, region)
    except Exception as e:
        logging.error(f"OCR error: {e}")
        return f"Text extraction failed: {str(e)}"


def _summarize_file(filepath: str) -> str:
    try:
        resolved = resolve_path(os.path.basename(filepath))
        if resolved:
            filepath = resolved
        elif not os.path.exists(filepath):
            return f"File '{filepath}' not found, sir."

        ext = os.path.splitext(filepath)[1].lower()
        text = ""

        if ext == ".pdf":
            try:
                from pypdf import PdfReader
            except ImportError:
                return "pypdf is not installed. Run: pip install pypdf"
            reader = PdfReader(filepath)
            pages_text = []
            for page in reader.pages:
                pages_text.append(page.extract_text() or "")
            text = "\n".join(pages_text)
        elif ext in (".txt", ".md", ".py", ".json", ".csv"):
            with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
                text = f.read()
        else:
            return f"Unsupported file type '{ext}', sir. Supported: .pdf, .txt, .md, .py, .json, .csv"

        if not text.strip():
            return "The document appears to be empty or unreadable, sir."

        chunk = text[:12000]
        truncated = len(text) > 12000

        from api_manager import is_quota_error, rotate_google_key, get_groq_api_key
        client = _get_genai_client()
        prompt = (
            f"Summarize the following document concisely in Portuguese. "
            f"Highlight the key points, conclusions, or data.\n\n{chunk}"
        )
        model = _get_llm_model_with_fallback()
        summary = None
        for attempt in range(2):
            try:
                import cost_tracker
                with cost_tracker.task("documentos"):
                    response = client.models.generate_content(model=model, contents=prompt)
                summary = response.text
                break
            except Exception as e:
                if attempt == 0 and is_quota_error(e) and rotate_google_key("doc summary quota"):
                    client = _get_genai_client()
                    continue
                if get_groq_api_key():
                    try:
                        from groq_client import call_groq_chat
                        groq_res = call_groq_chat(
                            messages=[{"role": "user", "content": prompt}],
                            system_instruction="Você é um assistente conciso e analítico.",
                        )
                        summary = groq_res["reply"]
                        break
                    except Exception:
                        pass
                raise
        if not summary:
            return "Não foi possível gerar o resumo do documento."
        if truncated:
            summary += "\n\n_(Note: document was truncated to first 12,000 characters.)_"
        return summary
    except Exception as e:
        logging.error(f"Document summary error: {e}")
        return f"Failed to summarize document: {str(e)}"



@function_tool()
async def summarize_document(
    context: RunContext,  # type: ignore
    filepath: str) -> str:
    """
    Read and summarize a document file using Gemini. Supports: .pdf, .txt, .md, .py, .json, .csv
    """
    import asyncio
    return await asyncio.to_thread(_summarize_file, filepath)


@function_tool()
async def read_code_file(
    context: RunContext, # type: ignore
    filename: str) -> str:
    """
    Read a Python code file to analyze or modify it.
    """
    try:
        filepath, err = _editable_path(filename)  # mesmas regras da edição: nada de .env ou bancos
        if err:
            return err

        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()

        lines = content.split('\n')
        numbered_content = '\n'.join(f"{i+1:4d} | {line}" for i, line in enumerate(lines))
        return f"File: {filename}\n\n{numbered_content}"
    except Exception as e:
        return f"Error reading '{filename}': {str(e)}"

def apply_code_change(p: dict) -> str:
    """Aplica uma edição já confirmada pelo usuário (chamada só por confirmations.resolve)."""
    filepath, err = _editable_path(p["path"])
    if err:
        return err
    with open(filepath, "rb") as f:
        before = f.read()
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()
    if p.get("append"):
        new_content = content.rstrip() + "\n\n\n" + p["append"].strip() + "\n"
    elif content.count(p["old"]) != 1:
        return "O arquivo mudou desde o pedido. Nada foi alterado."
    else:
        new_content = content.replace(p["old"], p["new"], 1)
    err = _check_python(filepath, new_content)
    if err:
        return err
    _write_with_backup(filepath, new_content)
    import action_log
    action_log.record("edição de arquivo", filepath, "modificado", undo=action_log.file_undo(filepath, before))
    return f"{os.path.basename(filepath)} modificado (backup em {os.path.basename(filepath)}.bak)."


@function_tool()
async def modify_code_file(
    context: RunContext, # type: ignore
    filename: str,
    old_code: str,
    new_code: str) -> str:
    """
    Prepare a code edit. The file only changes after the user taps Confirm on the dashboard or Telegram.
    old_code must match the file exactly and appear only once.
    """
    try:
        import asyncio
        import confirmations
        filepath, err = _editable_path(filename)
        if err:
            return err
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()
        found = content.count(old_code) if old_code else 0
        if found != 1:
            return f"old_code appears {found} time(s) in '{filename}'; it must appear exactly once."
        err = _check_python(filepath, content.replace(old_code, new_code, 1))
        if err:
            return err
        return await asyncio.to_thread(
            confirmations.request, "code", f"Editar {filepath}\n\n--- SAI\n{old_code}\n\n+++ ENTRA\n{new_code}",
            {"path": filepath, "old": old_code, "new": new_code})
    except Exception as e:
        return f"Error preparing modification in '{filename}': {str(e)}"


@function_tool()
async def add_function_to_file(
    context: RunContext, # type: ignore
    filename: str,
    function_code: str) -> str:
    """
    Prepare adding a function or class at the end of a Python file. It is only written after the user
    taps Confirm on the dashboard or Telegram.
    """
    try:
        import asyncio
        import confirmations
        filepath, err = _editable_path(filename)
        if err:
            return err
        if not filepath.lower().endswith(".py"):
            return "add_function_to_file only supports Python files, sir."
        try:
            tree = ast.parse(function_code.strip())
        except SyntaxError as e:
            return f"The provided code has a syntax error (line {e.lineno}): {e.msg}. Nothing was changed."
        if not tree.body or not all(
            isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) for n in tree.body
        ):
            return "Only function or class definitions can be added, sir."
        return await asyncio.to_thread(
            confirmations.request, "code", f"Adicionar ao fim de {filepath}\n\n{function_code.strip()}",
            {"path": filepath, "append": function_code})
    except Exception as e:
        return f"Error adding function to '{filename}': {str(e)}"

@function_tool()
async def get_file_summary(
    context: RunContext, # type: ignore
    filename: str) -> str:
    """
    Get a summary of functions and classes in a Python file.
    """
    try:
        filepath = resolve_path(filename)
        if not filepath:
            return f"File '{filename}' not found."

        with open(filepath, 'r', encoding='utf-8') as f:
            lines = f.readlines()

        functions = []
        classes = []

        for i, line in enumerate(lines, 1):
            if line.strip().startswith('def '):
                func_name = line.split('def ')[1].split('(')[0]
                functions.append(f"Line {i}: {func_name}()")
            elif line.strip().startswith('class '):
                class_name = line.split('class ')[1].split('(')[0].split(':')[0]
                classes.append(f"Line {i}: {class_name}")

        summary = f"File: {filename}\nTotal lines: {len(lines)}\n\n"
        if classes:
            summary += f"Classes ({len(classes)}):\n" + "\n".join(f"  {c}" for c in classes) + "\n\n"
        if functions:
            summary += f"Functions ({len(functions)}):\n" + "\n".join(f"  {f}" for f in functions)
        return summary
    except Exception as e:
        return f"Error analyzing '{filename}': {str(e)}"


# --- UI Automation local (sem uso de API externa) ---
_INTERACTIVE_CONTROL_TYPES = {
    "ButtonControl",
    "EditControl",
    "CheckBoxControl",
    "RadioButtonControl",
    "ComboBoxControl",
    "MenuItemControl",
    "TabItemControl",
    "HyperlinkControl",
    "ListItemControl",
    "SliderControl",
    "SplitButtonControl",
    "TreeItemControl",
}


def _find_uia_window(auto, window_title: str):
    """Retorna a janela alvo pelo título (substring) ou a janela em primeiro plano."""
    if window_title and window_title.strip():
        needle = window_title.strip().lower()
        root = auto.GetRootControl()
        for win in root.GetChildren():
            try:
                name = (win.Name or "").strip()
                if needle in name.lower():
                    return win
            except Exception:
                continue
        return None
    return auto.GetForegroundControl()


def _iter_uia_elements(root, max_depth: int = 8, max_visit: int = 600):
    """Percorre a árvore de UI Automation em BFS até max_depth."""
    from collections import deque
    queue = deque([(root, 0)])
    visited = 0
    while queue and visited < max_visit:
        ctrl, depth = queue.popleft()
        visited += 1
        yield ctrl
        if depth >= max_depth:
            continue
        try:
            for child in ctrl.GetChildren():
                queue.append((child, depth + 1))
        except Exception:
            continue


def _inspect_ui_sync(window_title: str, only_interactive: bool, max_elements: int) -> str:
    import uiautomation as auto

    limit = max(10, min(int(max_elements or 80), 200))
    with auto.UIAutomationInitializerInThread():
        win = _find_uia_window(auto, window_title)
        if not win:
            return f"Nenhuma janela encontrada para '{window_title}'."

        win_name = (win.Name or "Sem título").strip()
        lines = []
        for ctrl in _iter_uia_elements(win):
            if len(lines) >= limit:
                break
            try:
                ctype = ctrl.ControlTypeName or "Control"
                if only_interactive and ctype not in _INTERACTIVE_CONTROL_TYPES:
                    continue
                name = " ".join((ctrl.Name or "").split())
                if not name and ctype not in _INTERACTIVE_CONTROL_TYPES:
                    continue
                rect = ctrl.BoundingRectangle
                if not rect or rect.width() <= 0 or rect.height() <= 0:
                    continue
                cx = (rect.left + rect.right) // 2
                cy = (rect.top + rect.bottom) // 2
                short_type = ctype.removesuffix("Control")
                label = (name[:77] + "...") if len(name) > 80 else (name or "(sem rótulo)")
                lines.append(f"- [{short_type}] \"{label}\" @({cx}, {cy})")
            except Exception:
                continue

        if not lines:
            return f"Janela '{win_name}' encontrada, mas nenhum elemento visível foi retornado."
        header = f"Janela: \"{win_name}\" ({len(lines)} elementos):"
        return header + "\n" + "\n".join(lines)


def _click_ui_sync(element_name: str, control_type: str, window_title: str) -> str:
    import uiautomation as auto
    import pyautogui

    needle = (element_name or "").strip().lower()
    if not needle:
        return "Informe o nome do elemento para clicar."
    type_filter = (control_type or "").strip().lower()

    with auto.UIAutomationInitializerInThread():
        win = _find_uia_window(auto, window_title)
        if not win:
            return f"Nenhuma janela encontrada para '{window_title}'."

        for ctrl in _iter_uia_elements(win, max_depth=9, max_visit=800):
            try:
                ctype = ctrl.ControlTypeName or ""
                if type_filter and type_filter not in ctype.lower():
                    continue
                name = " ".join((ctrl.Name or "").split())
                if not name or needle not in name.lower():
                    continue
                rect = ctrl.BoundingRectangle
                if not rect or rect.width() <= 0 or rect.height() <= 0:
                    continue
                cx = (rect.left + rect.right) // 2
                cy = (rect.top + rect.bottom) // 2
                import confirmations
                if confirmations.on_confirm_window(cx, cy):
                    return confirmations.OWN_WINDOW
                pyautogui.click(cx, cy)
                return f"Cliquei em [{ctype.removesuffix('Control')}] \"{name}\" em ({cx}, {cy})."
            except Exception:
                continue

        return f"Elemento '{element_name}' não encontrado na janela '{win.Name or 'ativa'}'."


@function_tool()
async def inspect_screen_elements(
    context: RunContext,  # type: ignore
    window_title: str = "",
    only_interactive: bool = False,
    max_elements: int = 80,
) -> str:
    """
    Read the active window (or a window matching window_title) locally using Windows UI Automation,
    returning visible UI elements (buttons, inputs, tabs, texts) and their (x, y) center coordinates
    without calling any external vision API.
    """
    import asyncio
    try:
        return await asyncio.to_thread(_inspect_ui_sync, window_title, only_interactive, max_elements)
    except Exception as e:
        logging.error(f"UI Automation inspect error: {e}")
        return f"Falha ao inspecionar elementos da tela: {e}"


@function_tool()
async def click_ui_element(
    context: RunContext,  # type: ignore
    element_name: str,
    control_type: str = "",
    window_title: str = "",
) -> str:
    """
    Find a UI element by its visible name using Windows UI Automation (no external API)
    and click its center coordinates. Optionally filter by control_type (e.g. 'Button', 'Edit')
    or window_title.
    """
    import asyncio
    try:
        return await asyncio.to_thread(_click_ui_sync, element_name, control_type, window_title)
    except Exception as e:
        logging.error(f"UI Automation click error: {e}")
        return f"Falha ao clicar no elemento '{element_name}': {e}"
