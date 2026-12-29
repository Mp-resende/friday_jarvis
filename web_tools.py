import os
import logging
import asyncio
from tools._lk import function_tool, RunContext

_playwright_context = None
_browser = None
_page = None

async def _get_page():
    global _playwright_context, _browser, _page
    if _page is not None:
        try:
            # Verifica se a página ainda está viva (browser fechado externamente)
            await _page.evaluate("1")
            return _page
        except Exception:
            # Página morta — reinicializa tudo
            logging.warning("Playwright page is dead, reinitializing browser.")
            _playwright_context = None
            _browser = None
            _page = None

    from playwright.async_api import async_playwright
    _playwright_context = await async_playwright().start()
    _browser = await _playwright_context.chromium.launch(headless=False)
    _page = await _browser.new_page()
    return _page

@function_tool()
async def open_browser(context: RunContext, url: str) -> str: # type: ignore
    """
    Abre o navegador e navega até a URL especificada.
    Use sempre que o usuário pedir para entrar em um site.
    Ex: open_browser(url="https://www.google.com")
    """
    try:
        page = await _get_page()
        await page.goto(url, wait_until="domcontentloaded", timeout=15000)
        title = await page.title()
        logging.info(f"Navegador aberto em: {url}")
        return f"Acesse o site '{title}' com sucesso."
    except Exception as e:
        logging.error(f"Erro ao abrir navegador: {e}")
        return f"Falha ao acessar o site: {str(e)}"

@function_tool()
async def read_webpage_text(context: RunContext) -> str: # type: ignore
    """
    Lê e extrai todo o texto visível da página atual aberta no navegador.
    Use isso para ler notícias, dados ou artigos que acabou de abrir.
    """
    try:
        page = await _get_page()
        text = await page.evaluate("document.body.innerText")
        # Limita para não estourar o contexto do modelo (3000 tokens ≈ 12000 chars)
        limit = 6000
        result = text[:limit]
        if len(text) > limit:
            result += "\n... [Texto truncado — peaça para continuar se precisar de mais]"
        return result
    except Exception as e:
        return f"Erro ao ler página: {str(e)}"

@function_tool()
async def click_web_element(context: RunContext, text_to_click: str) -> str: # type: ignore
    """
    Clica em um elemento na tela que contenha exatamente o texto informado.
    Pode ser um botão, um link, ou uma aba.
    """
    try:
        page = await _get_page()
        # Busca o primeiro elemento que contenha esse texto
        element = page.get_by_text(text_to_click, exact=False).first
        await element.click(timeout=3000)
        return f"Cliquei com sucesso em '{text_to_click}'."
    except Exception as e:
        return f"Não encontrei o botão ou texto '{text_to_click}' na tela para clicar."

@function_tool()
async def type_web_text(context: RunContext, text: str) -> str: # type: ignore
    """
    Digita um texto na página (simulando teclado) e aperta Enter.
    Use logo após clicar em uma barra de pesquisa.
    """
    try:
        page = await _get_page()
        await page.keyboard.type(text)
        await page.keyboard.press("Enter")
        await page.wait_for_load_state("domcontentloaded", timeout=8000)
        return f"Digitei '{text}' e apertei Enter."
    except Exception as e:
        return f"Erro ao digitar: {str(e)}"

@function_tool()
async def close_browser(context: RunContext) -> str: # type: ignore
    """
    Fecha o navegador e limpa os recursos.
    """
    global _playwright_context, _browser, _page
    try:
        if _browser:
            await _browser.close()
        if _playwright_context:
            await _playwright_context.stop()
        
        _playwright_context = None
        _browser = None
        _page = None
        return "Navegador fechado com sucesso."
    except Exception as e:
        return f"Erro ao fechar o navegador: {str(e)}"


@function_tool()
async def browser_tab_control(
    context: RunContext,  # type: ignore
    action: str,
    value: str = "") -> str:
    """
    Controla abas do navegador aberto pelo Jarvis.

    Actions disponíveis:
    - 'list'        — Lista todas as abas com índice, título e URL.
    - 'switch'      — Muda para a aba cujo título ou URL contenha 'value'.
    - 'new_tab'     — Abre nova aba. Se 'value' for uma URL, navega para ela.
    - 'close_tab'   — Fecha a aba cujo título ou URL contenha 'value'.
    - 'current_url' — Retorna o título e URL da aba atual.
    - 'screenshot'  — Tira screenshot da aba atual e envia via Telegram.
    - 'scroll_down' — Rola a página para baixo.
    - 'scroll_up'   — Rola a página para cima.
    - 'go_back'     — Volta uma página no histórico do navegador.
    - 'go_forward'  — Avança uma página no histórico do navegador.
    """
    global _page
    try:
        page = await _get_page()

        if action == "list":
            all_pages = page.context.pages
            if not all_pages:
                return "Nenhuma aba aberta no momento."
            lines = []
            for i, p in enumerate(all_pages):
                try:
                    title = await p.title()
                except Exception:
                    title = "(sem título)"
                url = p.url
                marker = " ← atual" if p == _page else ""
                lines.append(f"[{i}] {title[:45]} — {url[:70]}{marker}")
            return "Abas abertas:\n" + "\n".join(lines)

        elif action == "switch":
            if not value:
                return "Informe 'value' com parte do título ou URL para onde mudar."
            all_pages = page.context.pages
            for p in all_pages:
                try:
                    title = await p.title()
                except Exception:
                    title = ""
                url = p.url
                if value.lower() in title.lower() or value.lower() in url.lower():
                    _page = p
                    await p.bring_to_front()
                    return f"Mudei para a aba '{title}'."
            return f"Nenhuma aba com '{value}' no título ou URL."

        elif action == "new_tab":
            new_tab = await page.context.new_page()
            _page = new_tab
            if value and (value.startswith("http://") or value.startswith("https://")):
                await new_tab.goto(value)
                await asyncio.sleep(2)
                title = await new_tab.title()
                return f"Nova aba aberta em '{title}'."
            await new_tab.bring_to_front()
            return "Nova aba em branco aberta."

        elif action == "close_tab":
            if not value:
                return "Informe 'value' com parte do título ou URL da aba a fechar."
            all_pages = page.context.pages
            for p in all_pages:
                try:
                    title = await p.title()
                except Exception:
                    title = ""
                url = p.url
                if value.lower() in title.lower() or value.lower() in url.lower():
                    closed_title = title or url
                    await p.close()
                    # Se fechou a aba atual, muda para a primeira disponível
                    remaining = [rp for rp in page.context.pages if not rp.is_closed()]
                    _page = remaining[0] if remaining else None
                    return f"Aba '{closed_title}' fechada."
            return f"Nenhuma aba com '{value}' encontrada."

        elif action == "current_url":
            title = await page.title()
            return f"Aba atual: '{title}'\nURL: {page.url}"

        elif action == "screenshot":
            token = os.getenv("TELEGRAM_BOT_TOKEN")
            chat_id = os.getenv("TELEGRAM_CHAT_ID")
            screenshot_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_tab_screenshot.png")
            await page.screenshot(path=screenshot_path, full_page=False)
            if token and chat_id:
                import requests as req
                url_api = f"https://api.telegram.org/bot{token}/sendPhoto"
                title = await page.title()
                with open(screenshot_path, "rb") as photo:
                    req.post(url_api, data={"chat_id": chat_id, "caption": f"📸 {title}"}, files={"photo": photo})
                os.remove(screenshot_path)
                return "Screenshot da aba enviado via Telegram."
            return f"Screenshot salvo em: {screenshot_path}"

        elif action == "scroll_down":
            await page.evaluate("window.scrollBy(0, Math.round(window.innerHeight * 0.8))")
            return "Rolei a página para baixo."

        elif action == "scroll_up":
            await page.evaluate("window.scrollBy(0, -Math.round(window.innerHeight * 0.8))")
            return "Rolei a página para cima."

        elif action == "go_back":
            await page.go_back()
            await asyncio.sleep(1)
            title = await page.title()
            return f"Voltei para '{title}'."

        elif action == "go_forward":
            await page.go_forward()
            await asyncio.sleep(1)
            title = await page.title()
            return f"Avancei para '{title}'."

        else:
            return (f"Ação '{action}' não reconhecida. "
                    "Use: list, switch, new_tab, close_tab, current_url, "
                    "screenshot, scroll_down, scroll_up, go_back, go_forward.")

    except Exception as e:
        logging.error(f"browser_tab_control error: {e}")
        return f"Erro no controle de abas: {str(e)}"
