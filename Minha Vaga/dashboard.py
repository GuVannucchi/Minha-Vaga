"""Painel desktop do Minha Vaga com interface HTML/CSS via pywebview."""
import sys
import threading
import webbrowser
from pathlib import Path

import webview

from exemplos import demo_scan
from minha_vaga import load_profile, scan
import conta

BASE = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
ASSETS = Path(getattr(sys, "_MEIPASS", BASE))
THEME_PREF = Path.home() / ".minha_vaga_tema"
THEME_BG = {"Branco": "#ffffff", "Preto": "#050505"}
# Cores da moldura nativa do Windows 11 (barra de título e borda da janela).
THEME_CAPTION = {"Branco": "#ffffff", "Preto": "#050505"}
THEME_FRAME = {"Branco": "#ffffff", "Preto": "#161618"}
THEME_CAPTION_TEXT = {"Branco": "#16181d", "Preto": "#f5f5f6"}


def _colorref(hex_color: str) -> int:
    """Converte #rrggbb para o COLORREF (0x00BBGGRR) usado pela API do Windows."""
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return r | (g << 8) | (b << 16)


def refresh_window_frame(hwnd: int) -> None:
    """Força o Windows a repintar a barra de título e a borda na hora.

    Sem isso, a nova cor só aparece quando a janela perde e recupera o foco
    (alt+tab) ou é minimizada e restaurada.
    """
    import ctypes
    user32 = ctypes.windll.user32
    user32.GetForegroundWindow.restype = ctypes.c_void_p
    handle = ctypes.c_void_p(hwnd)
    # SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED
    user32.SetWindowPos(handle, None, 0, 0, 0, 0, 0x0002 | 0x0001 | 0x0004 | 0x0010 | 0x0020)
    # Alterna o estado ativo da moldura (WM_NCACTIVATE) e devolve ao estado real.
    active = 1 if user32.GetForegroundWindow() == hwnd else 0
    user32.SendMessageW(handle, 0x0086, 0, 0)
    user32.SendMessageW(handle, 0x0086, active, 0)
    # RDW_INVALIDATE | RDW_UPDATENOW | RDW_FRAME | RDW_ALLCHILDREN
    user32.RedrawWindow(handle, None, None, 0x0001 | 0x0100 | 0x0400 | 0x0080)


def apply_window_theme(window, theme_name: str) -> None:
    if sys.platform != "win32" or window is None:
        return
    hwnd = 0
    try:
        import ctypes
        native = getattr(window, "native", None)
        if native is None:
            return
        hwnd = int(native.Handle.ToInt64()) if hasattr(native.Handle, "ToInt64") else int(native.Handle.ToInt32())
        dark = ctypes.c_int(1 if theme_name == "Preto" else 0)
        for attr in (20, 19):
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(dark), ctypes.sizeof(dark))
        # Windows 11: barra de título e borda na cor do app (34 = borda, 35 = legenda, 36 = texto).
        # Em versões antigas do Windows o atributo é ignorado e nada muda.
        for attr, color in (
            (35, THEME_CAPTION[theme_name]),
            (34, THEME_FRAME[theme_name]),
            (36, THEME_CAPTION_TEXT[theme_name]),
        ):
            value = ctypes.c_uint(_colorref(color))
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(value), ctypes.sizeof(value))
    except Exception:
        pass
    if hwnd:
        try:
            refresh_window_frame(hwnd)
        except Exception:
            pass


def read_theme() -> str:
    try:
        saved = THEME_PREF.read_text(encoding="utf-8").strip()
    except OSError:
        saved = "Branco"
    return saved if saved in THEME_BG else "Branco"


class Bridge:
    """Ponte thread-safe entre a interface WebView e o backend Python."""

    def __init__(self, initial_theme: str):
        self._lock = threading.Lock()
        self._theme = initial_theme
        self._window = None
        self._seq = 0
        self._started = False
        self._state = {
            "busy": False,
            "searched": False,
            "status": "Preparando a busca dos e-mails não lidos.",
            "scope": "Aguardando",
            "scanned": 0,
            "error": "",
            "rows": [],
        }

    def _snapshot(self) -> dict:
        return {
            "seq": self._seq,
            "busy": self._state["busy"],
            "searched": self._state["searched"],
            "status": self._state["status"],
            "scope": self._state["scope"],
            "scanned": self._state["scanned"],
            "error": self._state["error"],
            "rows": list(self._state["rows"]),
        }

    def init(self) -> dict:
        # A tela de entrada escolhe quando iniciar uma consulta real.
        with self._lock:
            return {"theme": self._theme, "snapshot": self._snapshot(), "demo": "--demo" in sys.argv}

    def account_email(self):
        return load_profile(BASE)

    def configure_account(self, address, password, disconnect=False):
        with self._lock:
            if self._state["busy"]:
                return {"error": "Aguarde a conclusão da busca para trocar de conta."}
            try:
                if disconnect:
                    conta.persist(BASE, "desconectado", "")
                    email = ""
                else:
                    email = conta.connect(BASE, address, password)
            except ValueError as exc:
                return {"error": str(exc)}
            except Exception:
                return {"error": "Falha na conexão ou ao salvar no Windows. Tente novamente."}
            self._state.update(rows=[], scanned=0, searched=False, error="", scope="Aguardando",
                               status="Conta conectada. Escolha um período e clique em Buscar e-mails." if email else "Conta desconectada.")
            self._seq += 1
            return {"email": email, "snapshot": self._snapshot()}

    def get_state(self) -> dict:
        with self._lock:
            return self._snapshot()

    def set_theme(self, name: str) -> str:
        chosen = name if name in THEME_BG else "Branco"
        with self._lock:
            self._theme = chosen
            win = self._window
        apply_window_theme(win, chosen)
        try:
            THEME_PREF.write_text(chosen, encoding="utf-8")
        except OSError:
            pass
        return chosen

    def open_url(self, url: str) -> bool:
        target = (url or "").strip()
        if not (target.startswith("https://") or target.startswith("http://")):
            return False
        return bool(webbrowser.open(target))

    def run_demo(self, days: int, include_read: bool) -> dict:
        with self._lock:
            if self._state["busy"]:
                self._state["status"] = "Aguarde o fim da busca para iniciar a demonstração."
                self._seq += 1
                return self._snapshot()

        rows, scanned = demo_scan(int(days), bool(include_read))
        rows = sorted(rows, key=lambda r: r.get("data", ""), reverse=True)
        with self._lock:
            self._state.update({
                "busy": False,
                "searched": True,
                "status": f"Demonstração · {scanned} exemplos analisados · {len(rows)} relevantes",
                "scope": "Demonstração",
                "scanned": scanned,
                "error": "",
                "rows": rows,
            })
            self._seq += 1
            return self._snapshot()

    def start_scan(self, days: int, include_read: bool, automatic: bool = False) -> dict:
        days_int = int(days) if days is not None else 1
        unread = bool(automatic) or not bool(include_read)
        days_arg = None if automatic else days_int
        scope = "Novidades" if automatic else ("Hoje" if days_int == 1 else f"{days_int} dias")

        with self._lock:
            if self._state["busy"]:
                return self._snapshot()
            self._state.update({
                "busy": True,
                "status": "Conectando ao Gmail…",
                "scope": scope,
                "scanned": 0,
                "error": "",
                "rows": [],
            })
            self._seq += 1
            snap = self._snapshot()

        def on_progress(folder: str):
            with self._lock:
                self._state["status"] = f"Consultando {folder}"

        def on_match(row: dict):
            with self._lock:
                self._state["rows"].append(row)
                self._seq += 1

        def worker():
            try:
                if not load_profile(BASE):
                    raise ValueError("Abra Minha conta e conecte seu Gmail.")
                rows, scanned = scan(
                    days_arg,
                    0,
                    "ALL",
                    mark_read=bool(automatic),
                    unread_only=unread,
                    review=True,
                    progress=on_progress,
                    on_match=on_match,
                )
                rows = sorted(rows, key=lambda r: r.get("data", ""), reverse=True)
                with self._lock:
                    self._state.update({
                        "busy": False,
                        "searched": True,
                        "status": f"{scope} · E-mails analisados: {scanned} · Relevantes: {len(rows)}",
                        "scanned": scanned,
                        "error": "",
                        "rows": rows,
                    })
                    self._seq += 1
            except Exception as exc:
                with self._lock:
                    self._state.update({
                        "busy": False,
                        "status": f"Falha na busca: {exc}",
                        "error": str(exc),
                    })
                    self._seq += 1

        threading.Thread(target=worker, daemon=True).start()
        return snap


def main():
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass

    if sys.platform == "win32":
        import ctypes
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("minha.vaga.ai.dashboard")
        except (AttributeError, OSError):
            pass

    theme = read_theme()
    bridge = Bridge(theme)
    entry = ASSETS / "ui" / "index.html"
    icon = ASSETS / "minha-vaga.ico"

    window = webview.create_window(
        "Minha Vaga",
        url=str(entry),
        js_api=bridge,
        width=1260,
        height=840,
        min_size=(900, 620),
        background_color=THEME_BG[theme],
        text_select=True,
    )
    bridge._window = window
    if window is not None:
        def on_shown():
            apply_window_theme(window, bridge._theme)
            threading.Timer(0.4, lambda: apply_window_theme(window, bridge._theme)).start()

        window.events.shown += on_shown
    webview.start(http_server=True, icon=str(icon) if icon.is_file() else None)


if __name__ == "__main__":
    main()
