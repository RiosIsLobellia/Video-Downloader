"""Nocturne: downloader de vídeos (YouTube, Instagram, X e tudo que o yt-dlp suporta)."""
import ctypes
import math
import os
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
from ctypes import wintypes

import customtkinter as ctk
import yt_dlp
from PIL import Image, ImageDraw, ImageFont
from yt_dlp.utils import download_range_func

# monocromático gótico: preto puro, grafite, osso; azul frio e rosa-sangue só para sinais
INK, CRYPT, ASH, SMOKE = "#000000", "#0d0d0f", "#1a1a1e", "#2c2c32"
BONE, GREY, FROST, WARN = "#ece9e4", "#aaa7b1", "#8fa6e8", "#e0657e"
WHOLE, PART = "Vídeo inteiro", "Só um trecho"
VIDEO, GIF = "Vídeo", "GIFs"  # abas do rodapé
GIF_FPS, GIF_WIDTH = 15, 480  # GIF fica pesado rápido: 15 quadros/s e no máximo 480 px de largura
CROSSES = 12
W, H = 560, 700  # tamanho fixo da janela
FPS = 60  # animação; o quadro sai sempre logo depois de um refresh do monitor (ver next_frame)
RAIN_COUNT, RAIN_SUB = 14, 4  # cruzes caindo no fundo; quadros de 1/4 de pixel de cada uma
# quadros de cada animação, pensados para 60 fps (tools/make_assets.py gera as imagens com esses números)
TITLE_FRAMES, SPARK_LEVELS = 170, 20  # onda do título (1 px por quadro, ~2,8 s) e estágios de cada brilho
TAB_FLAP, TAB_SHINE, TAB_FADE = 34, 34, 17  # ornamento das abas: asas, reflexo, apagar
FOLD_STEPS = 25  # gaveta que fecha/abre o painel de corte (~0,4 s)
VERSION = "1.1.1"
ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
FONTS = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
OUT_DIR = os.path.join(os.path.expanduser("~"), "Downloads")
# no executável o ffmpeg vai junto, ao lado do Nocturne.exe; rodando pelo código usa o do sistema
_BUNDLED = os.path.join(os.path.dirname(sys.executable), "ffmpeg.exe")
FFMPEG = _BUNDLED if getattr(sys, "frozen", False) and os.path.exists(_BUNDLED) else "ffmpeg"


def parse_time(text):
    """'90', '1:30' ou '1:02:03' -> segundos."""
    parts = text.strip().split(":")
    if not 1 <= len(parts) <= 3 or not all(p.strip().isdigit() for p in parts):
        raise ValueError(f"Tempo inválido: {text!r}. Use 1:30 ou 90.")
    total = 0
    for p in parts:
        total = total * 60 + int(p)
    return total


def fmt_time(sec):
    sec = int(sec)
    h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
    return f"{h}:{m:02}:{s:02}" if h else f"{m}:{s:02}"


def ydl_opts(section=None, hook=None, gif=False, out_dir=None):
    """section = (inicio, fim) em segundos para baixar só esse trecho.
    gif=True baixa só a imagem (sem áudio, até 720p) para depois virar GIF."""
    name = "%(title).80s"
    opts = {
        "quiet": True, "no_warnings": True, "noplaylist": True, "noprogress": True,
        "format": "bv*[height<=720]/bv*/b" if gif else "bv*+ba/b", "merge_output_format": "mp4",
        "progress_hooks": [hook] if hook else [],
    }
    if FFMPEG != "ffmpeg":
        opts["ffmpeg_location"] = FFMPEG
    if section:
        a, b = section
        opts["download_ranges"] = download_range_func(None, [(a, b)])
        opts["force_keyframes_at_cuts"] = True  # corte exato no segundo, ao custo de re-encodar as bordas
        # o ffmpeg lê direto da rede enquanto re-encoda; se o servidor derrubar a conexão (comum no áudio),
        # sem isso ele trata a queda como fim do arquivo e o resto do trecho sai mudo
        opts["external_downloader_args"] = {"ffmpeg_i": [
            "-reconnect", "1", "-reconnect_on_network_error", "1", "-reconnect_streamed", "1",
            "-reconnect_delay_max", "10"]}
        name += f" [{a}s-{b}s]"
    opts["outtmpl"] = os.path.join(out_dir or OUT_DIR, name + ".%(ext)s")
    return opts


def to_gif(src, dst):
    """Converte vídeo em GIF com paleta própria (sem ela as cores ficam granuladas)."""
    if src.lower().endswith(".gif"):  # o site já entregou um GIF de verdade
        return shutil.move(src, dst)
    vf = (f"fps={GIF_FPS},scale='min({GIF_WIDTH},iw)':-1:flags=lanczos,split[a][b];"
          "[a]palettegen=stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4")
    done = subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", src, "-vf", vf, dst],
                          capture_output=True, text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if done.returncode:
        raise RuntimeError(f"Não foi possível converter para GIF: {done.stderr.strip()[:150]}")


def unique_path(path):
    """'video.mp4' -> 'video (1).mp4', 'video (2).mp4'... se já existir."""
    base, ext = os.path.splitext(path)
    n = 0
    while os.path.exists(path):
        n += 1
        path = f"{base} ({n}){ext}"
    return path


def lit_count(frac):
    """Quantas cruzes acender para uma fração de 0 a 1."""
    return max(0, min(CROSSES, int(frac * CROSSES + 1e-9)))


def ease(t):
    """Suaviza começo e fim de um movimento (t de 0 a 1)."""
    return t * t * (3 - 2 * t)


def fold_layout(openness, full_h, gap):
    """Altura do painel e deslocamento do que está abaixo dele, para abertura de 0 (fechado) a 1 (aberto)."""
    return max(1, round(full_h * openness)), -round(gap * (1 - openness))


def fall_speed(height):
    """Pixels por segundo: as maiores (mais perto) descem mais rápido."""
    return 10.7 if height >= 100 else 5.3 if height >= 78 else 3.6


def vsync():
    """(instante do último refresh do monitor, intervalo entre refreshes) em segundos do time.perf_counter,
    lidos do compositor do Windows; None se não der para ler."""
    buf = ctypes.create_string_buffer(292)  # DWM_TIMING_INFO
    struct.pack_into("<I", buf, 0, len(buf))
    try:
        if ctypes.windll.dwmapi.DwmGetCompositionTimingInfo(None, buf):
            return None
        hz = ctypes.c_int64()
        ctypes.windll.kernel32.QueryPerformanceFrequency(ctypes.byref(hz))
    except (AttributeError, OSError):
        return None
    period, vblank = struct.unpack_from("<Q", buf, 12)[0], struct.unpack_from("<Q", buf, 28)[0]
    return (vblank / hz.value, period / hz.value) if period else None


def next_frame(prev, now, sync, offset=0.001):
    """Quando desenhar o próximo quadro. Com timer comum o quadro cai em pontos diferentes entre dois refreshes
    e às vezes fica na tela um refresh a mais (tranco). Aqui ele sai sempre `offset` depois de um refresh,
    a cada N refreshes: 60 Hz -> todo refresh, 144 Hz -> 1 em 2 (72 fps), 180 Hz -> 1 em 3 (60 fps)."""
    if not sync:
        return max(now, prev + 1 / FPS)
    vblank, period = sync
    ideal = prev + max(1, round(1 / (period * FPS))) * period
    if ideal >= now:
        n = round((ideal - offset - vblank) / period)
    else:  # atrasou (janela arrastada, PC ocupado): segue do próximo refresh
        n = math.ceil((now - offset - vblank) / period)
    return vblank + n * period + offset


def spark_level(step):
    """Estágio do brilho ao longo da vida: cresce até o máximo e some; None quando acabou."""
    step = int(step)
    level = step if step < SPARK_LEVELS else 2 * SPARK_LEVELS - 1 - step
    return level if level >= 0 else None


def touch(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


# ---- cena: o fundo animado é desenhado pelo Pillow e entregue direto ao Windows ----
# O canvas do Tk redesenhava a janela inteira (título, ornamentos, textos) a cada cruz que se mexia;
# aqui só os retângulos que mudaram são recompostos, então tudo pode andar a 60 fps gastando pouco.

def load(name):
    """PNG de assets/ com os canais na ordem do Windows (azul primeiro), pronto para o GDI."""
    r, g, b, a = Image.open(os.path.join(ASSETS, name)).convert("RGBA").split()
    return Image.merge("RGBA", (b, g, r, a))


def bgra(color):
    return int(color[5:7], 16), int(color[3:5], 16), int(color[1:3], 16), 255


def font(size, bold=False, file=None):
    return ImageFont.truetype(os.path.join(FONTS, file or ("segoeuib.ttf" if bold else "segoeui.ttf")), size)


def wrap(text, fnt, width):
    lines = []
    for para in text.split("\n"):
        line = ""
        for word in para.split(" "):
            longer = f"{line} {word}".strip()
            if line and fnt.getlength(longer) > width:
                lines.append(line)
                line = word
            else:
                line = longer
        lines.append(line)
    return "\n".join(lines)


def text_image(text, fnt, color, width=None):
    """Texto centralizado em imagem transparente; o topo da imagem é o topo da linha (como anchor 'n' no Tk)."""
    if width:
        text = wrap(text, fnt, width)
    if not text.strip():
        return Image.new("RGBA", (1, 1))
    left, _, right, bottom = ImageDraw.Draw(Image.new("L", (1, 1))).multiline_textbbox(
        (0, 0), text, font=fnt, align="center", spacing=3)
    mask = Image.new("L", (right - left + 2, bottom + 2))
    ImageDraw.Draw(mask).multiline_text((1 - left, 0), text, font=fnt, fill=255, align="center", spacing=3)
    img = Image.new("RGBA", mask.size, bgra(color))
    img.putalpha(mask)
    return img


class Layer:
    """Uma imagem da cena: o recorte (sx, sy, w, h) de uma folha de quadros, desenhado em (x, y)."""
    __slots__ = ("img", "x", "y", "w", "h", "sx", "sy")

    def __init__(self, img, x, y, w=None, h=None, sx=0, sy=0):
        self.img, self.x, self.y, self.sx, self.sy = img, int(x), int(y), sx, sy
        self.w, self.h = w or img.width, h or img.height

    @property
    def box(self):
        return self.x, self.y, self.x + self.w, self.y + self.h


class Screen:
    """Copia imagens prontas para a janela com o GDI do Windows. Os componentes (cards, botões) são janelas
    filhas: o Windows recorta o desenho em volta deles, então o fundo nunca passa por cima."""

    def __init__(self, hwnd):
        self.hwnd, self.user, self.gdi = hwnd, ctypes.windll.user32, ctypes.windll.gdi32
        self.user.GetDC.restype = wintypes.HDC
        self.user.GetDC.argtypes = [wintypes.HWND]
        self.user.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
        self.gdi.SetDIBitsToDevice.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.DWORD,
                                               wintypes.DWORD, ctypes.c_int, ctypes.c_int, wintypes.UINT,
                                               wintypes.UINT, ctypes.c_char_p, ctypes.c_char_p, wintypes.UINT]
        self.header = ctypes.create_string_buffer(44)  # BITMAPINFO de 32 bits

    def draw(self, tiles):
        dc = self.user.GetDC(self.hwnd)
        for x, y, img in tiles:
            # altura negativa: linhas de cima para baixo, como o Pillow guarda
            struct.pack_into("<IiiHHI", self.header, 0, 40, img.width, -img.height, 1, 32, 0)
            self.gdi.SetDIBitsToDevice(dc, x, y, img.width, img.height, 0, 0, 0, img.height, img.tobytes(),
                                       self.header, 0)
        self.user.ReleaseDC(self.hwnd, dc)


def scale_frames(sheet, n, s, vertical=True):
    """Redimensiona uma folha de n quadros quadro a quadro (sem um quadro vazar no vizinho)."""
    if s == 1:
        return sheet
    w, h = (sheet.width, sheet.height // n) if vertical else (sheet.width // n, sheet.height)
    nw, nh = max(1, round(w * s)), max(1, round(h * s))
    out = Image.new("RGBA", (nw, nh * n) if vertical else (nw * n, nh))
    for i in range(n):
        box = (0, i * h, w, (i + 1) * h) if vertical else (i * w, 0, (i + 1) * w, h)
        out.paste(sheet.crop(box).resize((nw, nh), Image.LANCZOS), (0, i * nh) if vertical else (i * nw, 0))
    return out


def work_area(hwnd):
    """Área útil (sem a barra de tarefas) do monitor onde a janela está, em pixels reais."""
    info = ctypes.create_string_buffer(40)  # MONITORINFO
    struct.pack_into("<I", info, 0, 40)
    user = ctypes.windll.user32
    user.MonitorFromWindow.restype = wintypes.HMONITOR
    user.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
    user.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.c_char_p]
    user.GetMonitorInfoW(user.MonitorFromWindow(hwnd, 2), info)  # MONITOR_DEFAULTTONEAREST
    return struct.unpack_from("<4i", info, 20)  # rcWork: esquerda, topo, direita, base


def fit_factor(dpi, work_w, work_h):
    """Quanto encolher a janela (além da escala do Windows) para ela caber no monitor; em passos de 5%."""
    f = min(1.0, (work_h - 48 * dpi) / (H * dpi), (work_w - 16 * dpi) / (W * dpi))  # 48: barra de título + folga
    return max(0.5, math.floor(f * 20 + 1e-9) / 20)


def place(widget, **kw):
    """place do Tk em pixels reais: o layout aqui já vem multiplicado pela escala (o do ctk recusa largura/altura)."""
    tk.Place.place_configure(widget, **kw)


class App:
    def __init__(self, root):
        self.root, self.info, self.sweep_job, self.sparks = root, None, None, []
        self.layers, self.dirty = [], []  # cena em ordem de pintura; retângulos a redesenhar no próximo quadro
        root.title("Nocturne")
        root.configure(fg_color=INK)
        root.geometry(f"{W}x{H}")
        root.resizable(False, False)
        root.iconbitmap(os.path.join(ASSETS, "icon.ico"))

        def sans(size, weight="normal"):
            return ctk.CTkFont(family="Segoe UI Variable Text", size=size, weight=weight)

        text, soft = sans(14), sans(13)

        # a janela inteira é um frame SEM fundo: o Tk nunca pinta nada nele, então nada apaga a cena que
        # desenhamos por baixo dos componentes (um canvas repintava de preto ao mudar de tamanho, de cursor...)
        self.view = view = tk.Frame(root, bg="")
        view.pack(fill="both", expand=True)

        # imagens na escala 100%; relayout() gera as versões na escala da tela
        self.base = {"title": {VIDEO: load("title_frames.png"), GIF: load("title_frames_red.png")},
                     "spark": load("sparkle_frames.png"), "lit": load("cross_lit.png"), "dim": load("cross_dim.png"),
                     "tab": {VIDEO: load("tab_blue.png"), GIF: load("tab_red.png")}, "rain": {}}
        for f in sorted(os.listdir(os.path.join(ASSETS, "rain"))):
            sheet = load(os.path.join("rain", f))
            self.base["rain"].setdefault(sheet.height // RAIN_SUB, []).append(sheet)
        # chuva em coordenadas da janela a 100%: [px/s, y exato, x, camada (altura a 100%), cor, quadro desenhado]
        # as menores (mais longe) vêm primeiro: quando se cruzam, a mais perto fica na frente
        self.rain = [[fall_speed(fh), random.uniform(-80, H), random.randrange(W), fh,
                      random.randrange(len(self.base["rain"][fh])), None]
                     for fh in sorted(random.choice(list(self.base["rain"])) for _ in range(RAIN_COUNT))]

        def card():
            c = ctk.CTkFrame(view, fg_color=CRYPT, bg_color=INK, corner_radius=12, border_width=1,
                             border_color=SMOKE)
            inner = ctk.CTkFrame(c, fg_color="transparent")
            inner.pack(fill="x", padx=16, pady=14)
            return c, inner

        self.link_card, link = card()
        row = ctk.CTkFrame(link, fg_color="transparent")
        row.pack(fill="x")
        self.url = self.entry(row, text, placeholder_text="Cole o link do vídeo")
        self.url.pack(side="left", fill="x", expand=True)
        self.url.bind("<Return>", lambda e: self.analyze())
        self.btn_analyze = ctk.CTkButton(row, text="Analisar", command=self.analyze, width=100, height=38,
                                         corner_radius=6, font=text, fg_color=ASH, hover_color=SMOKE,
                                         border_width=1, border_color=SMOKE, text_color=BONE,
                                         text_color_disabled=GREY)
        self.btn_analyze.pack(side="right", padx=(10, 0))
        meta = ctk.CTkFrame(link, fg_color="transparent")
        meta.pack(fill="x", pady=(12, 0))
        self.dur_lbl = ctk.CTkLabel(meta, text="", text_color=FROST, font=text)
        self.dur_lbl.pack(side="right", anchor="n", padx=(12, 0))
        self.title_lbl = ctk.CTkLabel(meta, text="Nenhum vídeo analisado ainda.", text_color=GREY, font=soft,
                                      anchor="w", justify="left", wraplength=390)
        self.title_lbl.pack(side="left", fill="x", expand=True)

        self.trim_card, trim = card()
        self.mode = ctk.CTkSegmentedButton(trim, values=[WHOLE, PART], command=lambda v: self.toggle_trim(),
                                           height=34, corner_radius=6, font=text, fg_color=ASH,
                                           selected_color="#3a3a42", selected_hover_color="#46464f",
                                           unselected_color=ASH, unselected_hover_color=SMOKE,
                                           text_color=BONE, text_color_disabled=GREY)
        self.mode.set(WHOLE)
        self.mode.pack(fill="x")
        times = ctk.CTkFrame(trim, fg_color="transparent")
        times.pack(fill="x", pady=(12, 0))
        ctk.CTkLabel(times, text="de", text_color=GREY, font=soft).pack(side="left")
        self.start = self.entry(times, text, width=84, justify="center")
        self.start.pack(side="left", padx=(8, 14))
        ctk.CTkLabel(times, text="até", text_color=GREY, font=soft).pack(side="left")
        self.end = self.entry(times, text, width=84, justify="center")
        self.end.pack(side="left", padx=8)
        self.span_lbl = ctk.CTkLabel(times, text="", text_color=FROST, font=soft)
        self.span_lbl.pack(side="right")
        for field in (self.start, self.end):
            field.bind("<KeyRelease>", lambda e: self.update_span())

        self.btn_dl = ctk.CTkButton(view, text="Baixar", command=self.download, height=46, corner_radius=8,
                                    font=sans(16, "bold"), fg_color=BONE, bg_color=INK, hover_color="#c4c0c9",
                                    text_color=INK, text_color_disabled=GREY)

        self.kind, self.tabs_locked, self.hover = VIDEO, False, None
        # a aba inicial bate as asas e acende; o quadro atual de cada ornamento e a fila do que falta tocar
        self.tab_anim = {VIDEO: list(range(TAB_FLAP + TAB_SHINE)), GIF: []}
        self.orn_frame = {VIDEO: 0, GIF: TAB_FLAP + TAB_SHINE + TAB_FADE - 1}  # último quadro: fantasma
        self.trim_open, self.fold_t, self.openness = True, None, 1.0
        self.title_i, self.status_text, self.status_color, self.bar_state = 0, "", GREY, ("fill", 0)
        self.scale, self.scaled, self.size = None, {}, (1, 1)
        view.bind("<Button-1>", self.on_tab_click)
        view.bind("<Motion>", self.on_tab_hover)
        # parte da janela reapareceu (estava coberta, minimizada...): repinta logo depois do Tk
        view.bind("<Expose>", lambda e: (self.dirty.append((e.x, e.y, e.x + e.width, e.y + e.height)),
                                         self.root.after_idle(self.flush)))
        view.bind("<Configure>", self.on_resize)
        self.screen = Screen(view.winfo_id())
        self.relayout()
        self.set_ready(False)
        self.frame_pending, self.last_when, self.checked_at = False, time.perf_counter(), 0.0
        root.after(50, self.fit_screen, True)
        threading.Thread(target=self.pace, daemon=True).start()

    def entry(self, parent, font, **kw):
        return ctk.CTkEntry(parent, height=38, corner_radius=6, font=font, fg_color=ASH, border_width=1,
                            border_color=SMOKE, text_color=BONE, placeholder_text_color=GREY, **kw)

    def ui(self, fn, *a, **k):  # devolve o trabalho da thread pro loop do tkinter
        self.root.after(0, lambda: fn(*a, **k))

    # escala: a janela é desenhada a 560x700 vezes a escala do monitor (125%, 150%...) e encolhe se não couber
    def fit_screen(self, center=False):
        """Ajusta a escala extra do ctk para a janela caber no monitor atual (monitor pequeno -> tudo menor)."""
        dpi = ctk.ScalingTracker.get_window_dpi_scaling(self.root)
        left, top, right, bottom = work_area(self.root.winfo_id())
        f = fit_factor(dpi, right - left, bottom - top)
        if f != ctk.ScalingTracker.widget_scaling:
            ctk.set_widget_scaling(f)
            ctk.set_window_scaling(f)
        if center:  # na abertura: centraliza no monitor (posição em pixels reais, sem a escala do ctk)
            self.root.update_idletasks()
            w, h = self.root.winfo_width(), self.root.winfo_height()
            x, y = left + max(0, (right - left - w) // 2), top + max(0, (bottom - top - h - 32) // 2)
            tk.Wm.wm_geometry(self.root, f"+{x}+{y}")

    def relayout(self):
        """Monta a cena e posiciona os componentes na escala atual. Roda na abertura e quando a escala muda
        (janela levada para outro monitor). Posições na janela a 100% multiplicadas por s."""
        s = self.scale = ctk.ScalingTracker.get_widget_scaling(self.root)

        def P(v):
            return int(round(v * s))

        self.P = P
        sc = self.scaled.get(s)
        if sc is None:  # imagens na escala da tela; guardadas para ir e voltar entre monitores sem refazer
            b = self.base
            sc = self.scaled[s] = {
                "title": {k: scale_frames(v, TITLE_FRAMES, s) for k, v in b["title"].items()},
                "tab": {k: scale_frames(v, TAB_FLAP + TAB_SHINE + TAB_FADE, s) for k, v in b["tab"].items()},
                "spark": scale_frames(b["spark"], SPARK_LEVELS, s, vertical=False),
                "rain": {fh: [scale_frames(sh, RAIN_SUB, s) for sh in sheets] for fh, sheets in b["rain"].items()},
                "lit": scale_frames(b["lit"], 1, s), "dim": scale_frames(b["dim"], 1, s)}
        self.sc, cx, layers = sc, P(W / 2), []
        self.sparks = []
        for drop in self.rain:
            sheet = sc["rain"][drop[3]][drop[4]]
            fh = sheet.height // RAIN_SUB
            drop[5] = None  # força redesenho na nova escala
            layers.append(Layer(sheet, 0, 0, h=fh))
        self.rain_layers = layers[:]

        # título holográfico: quadros prontos da onda, com brilhos nascendo e morrendo em volta
        tsheet = sc["title"][self.kind]
        tw, th = tsheet.width, tsheet.height // TITLE_FRAMES
        self.title_h = th
        self.title = Layer(tsheet, cx - tw // 2, P(18), h=th, sy=self.title_i * th)
        layers.append(self.title)
        cy, m = P(18) + th // 2, P(16)  # m: margem em volta das letras dentro de cada quadro
        self.text_box = (cx - tw / 2 + m, cy - th / 2 + m, cx + tw / 2 - m, cy + th / 2 - m)
        y = P(18) + th + P(4)
        for img, top in ((text_image("·   ─────────   ✶   ─────────   ·", font(P(12), file="seguisym.ttf"),
                                     "#55535c"), y),
                         (text_image("Baixe vídeos inteiros, ou só o trecho que importa.", font(P(16)), GREY),
                          y + P(24))):
            layers.append(Layer(img, cx - img.width // 2, top))
        y += P(70)

        # componentes empilhados; o painel do corte some na aba GIFs e o que está abaixo dele sobe junto
        card_w = P(W - 52)
        for widget in (self.link_card, self.trim_card, self.btn_dl):
            widget.update_idletasks()
        place(self.link_card, x=cx, y=y, anchor="n", width=card_w)
        y += self.link_card.winfo_reqheight() + P(10)
        self.trim_top, self.trim_h = y, self.trim_card.winfo_reqheight()
        y += self.trim_h + P(18)
        self.fold_gap = y - self.trim_top

        # barra de progresso: uma fileira de cruzes que acendem; cada estado é uma imagem montada aqui
        lit, dim = sc["lit"], sc["dim"]
        cw, gap = lit.width, P(7)

        def bar(is_lit):
            img = Image.new("RGBA", (CROSSES * cw + (CROSSES - 1) * gap, lit.height))
            for i in range(CROSSES):
                img.paste(lit if is_lit(i) else dim, (i * (cw + gap), 0))
            return img

        self.bar_fill = [bar(lambda i, n=n: i < n) for n in range(CROSSES + 1)]  # 0 a 12 acesas
        self.bar_sweep = [bar(lambda i, p=p: i == p) for p in range(CROSSES)]  # só a cruz p acesa
        self.bar_img = (self.bar_fill if self.bar_state[0] == "fill" else self.bar_sweep)[self.bar_state[1]]
        self.bar_y = y
        self.bar = Layer(self.bar_img, cx - self.bar_img.width // 2, y)
        layers.append(self.bar)
        y += lit.height + P(12)
        self.btn_y = y
        place(self.btn_dl, x=cx, y=y, anchor="n", width=card_w)
        y += self.btn_dl.winfo_reqheight() + P(12)
        self.status_y, self.status_font = y, font(P(13))
        self.status = Layer(Image.new("RGBA", (1, 1)), cx, y)
        layers.append(self.status)

        # abas do rodapé: nome + ornamento cromado; a escolhida acende na cor do título
        self.orn, self.tab_lbl, self.tab_x, self.tab_color, self.tab_hit = {}, {}, {}, {}, {}
        self.tab_font = font(P(15), bold=True)
        for i, kind in enumerate((VIDEO, GIF)):
            sheet = sc["tab"][kind]
            self.tab_h = sheet.height // (TAB_FLAP + TAB_SHINE + TAB_FADE)
            x = P(W / 2 + (W - 52) / 4 * (-1 if i == 0 else 1))  # centro de cada metade
            self.tab_x[kind] = x
            self.tab_lbl[kind] = Layer(Image.new("RGBA", (1, 1)), x, P(H - 76))
            self.orn[kind] = Layer(sheet, x - sheet.width // 2, P(H - 36) - self.tab_h // 2, h=self.tab_h,
                                   sy=self.orn_frame[kind] * self.tab_h)
            layers += [self.tab_lbl[kind], self.orn[kind]]
            self.tab_hit[kind] = (x - P(110), P(H - 96), x + P(110), P(H - 4))

        self.layers = layers
        self.say(self.status_text, self.status_color)
        self.paint_tab_labels()
        self.apply_fold()
        self.dirty = [(0, 0) + self.size]

    def on_resize(self, e):
        self.size = (e.width, e.height)
        self.dirty.append((0, 0, e.width, e.height))
        self.root.after_idle(self.flush)

    # cena
    def put(self, layer, **changes):
        """Muda uma camada e marca para redesenho onde ela estava e onde ficou."""
        old = layer.box
        for k, v in changes.items():
            setattr(layer, k, v)
        new = layer.box
        if touch(old, new):  # andou pouco: um retângulo só
            self.dirty.append((min(old[0], new[0]), min(old[1], new[1]), max(old[2], new[2]), max(old[3], new[3])))
        else:  # pulou longe (cruz que volta ao topo): dois pequenos, não um do tamanho da janela
            self.dirty += [old, new]

    def flush(self):
        rects, self.dirty = self.dirty, []
        if not rects or self.root.state() == "iconic":
            return
        w, h = self.size
        tiles = []
        for r in rects:
            x0, y0, x1, y1 = max(0, r[0]), max(0, r[1]), min(w, r[2]), min(h, r[3])
            if x0 >= x1 or y0 >= y1:
                continue
            tile = Image.new("RGBA", (x1 - x0, y1 - y0), (0, 0, 0, 255))
            for layer in self.layers:
                lx0, ly0, lx1, ly1 = layer.box
                ix0, iy0, ix1, iy1 = max(x0, lx0), max(y0, ly0), min(x1, lx1), min(y1, ly1)
                if ix0 < ix1 and iy0 < iy1:
                    sx, sy = layer.sx - lx0, layer.sy - ly0
                    # o fundo do quadro é sempre opaco: colar com a própria transparência como máscara dá o mesmo
                    # resultado do alpha_composite e é ~30% mais rápido
                    part = layer.img.crop((sx + ix0, sy + iy0, sx + ix1, sy + iy1))
                    tile.paste(part, (ix0 - x0, iy0 - y0), part)
            tiles.append((x0, y0, tile))
        self.screen.draw(tiles)

    def say(self, text, color=GREY):
        self.status_text, self.status_color = text, color
        img = text_image(text, self.status_font, color, width=self.P(W - 60))
        self.put(self.status, img=img, w=img.width, h=img.height, x=self.P(W / 2) - img.width // 2)

    # animação: uma thread acorda o Tk logo depois de cada refresh do monitor (~60 fps).
    # Timer do Tk não serve: no Windows ele anda de 15,6 em 15,6 ms (tranco) e, com timeBeginPeriod(1),
    # o loop do Tcl passa a gastar ~3% de CPU parado. O time.sleep do Python usa timer de alta resolução.
    def pace(self):
        when, sync, sync_at = time.perf_counter(), None, -9.0
        while True:
            now = time.perf_counter()
            if now - sync_at > 1:  # o relógio do monitor escorrega devagar: relê uma vez por segundo
                sync, sync_at = vsync(), now
            when = next_frame(when, now, sync)
            time.sleep(max(0.0, when - time.perf_counter()))
            if self.frame_pending:  # o quadro anterior ainda não rodou (PC ocupado): pula este
                continue
            self.frame_pending = True
            try:
                self.root.after(0, self.tick, when)
            except RuntimeError:  # o mainloop ainda não começou (ou já acabou)
                self.frame_pending = False
                time.sleep(0.05)
            except tk.TclError:  # janela fechada
                return

    def tick(self, when):
        self.frame_pending = False
        if when - self.checked_at > 0.5:  # janela mudou de monitor? o ctk ajusta a escala; a cena acompanha
            self.checked_at = when
            self.fit_screen()
            if ctk.ScalingTracker.get_widget_scaling(self.root) != self.scale:
                self.relayout()
        # a chuva anda pelo relógio dos quadros (não pelo do timer, que oscila): passo sempre igual
        dt, self.last_when = min(0.1, when - self.last_when), when
        self.title_i = (self.title_i + 1) % TITLE_FRAMES
        self.put(self.title, sy=self.title_i * self.title_h)
        self.fold_step()
        for kind, queue in self.tab_anim.items():
            if queue:
                self.orn_frame[kind] = queue.pop(0)
                self.put(self.orn[kind], sy=self.orn_frame[kind] * self.tab_h)
        cell = self.sc["spark"].height
        for spark in self.sparks[:]:
            spark[1] += 0.35  # cada brilho vive ~2 s
            level = spark_level(spark[1])
            if level is None:
                self.dirty.append(spark[0].box)
                self.layers.remove(spark[0])
                self.sparks.remove(spark)
            else:
                self.put(spark[0], sx=level * cell)
        s = self.scale
        for drop, layer in zip(self.rain, self.rain_layers):
            drop[1] += drop[0] * dt
            if drop[1] > H + 60:  # saiu por baixo: volta por cima, com outra cor e coluna
                drop[1], drop[2] = -60, random.randrange(W)
                drop[4] = random.randrange(len(self.sc["rain"][drop[3]]))
                layer.img = self.sc["rain"][drop[3]][drop[4]]
            q = math.floor(drop[1] * s * RAIN_SUB)
            if q != drop[5]:  # só redesenha quando a posição em 1/4 de pixel muda
                drop[5] = q
                self.put(layer, sy=(q % RAIN_SUB) * layer.h, x=round(drop[2] * s) - layer.w // 2,
                         y=q // RAIN_SUB - layer.h // 2)
        if len(self.sparks) < 2 and random.random() < 0.009:
            sx, sy = self.spark_spot()
            spark = Layer(self.sc["spark"], sx - cell // 2, sy - cell // 2, w=cell, h=cell)
            self.layers.insert(self.layers.index(self.title) + 1, spark)
            self.dirty.append(spark.box)
            self.sparks.append([spark, 0])
        if when % 2 < 0.017:  # rede de segurança: a cada ~2 s repinta tudo (custa ~5 ms)
            self.dirty.append((0, 0) + self.size)
        self.root.after_idle(self.flush)

    def spark_spot(self):  # um ponto na borda das letras: em cima, embaixo ou nas pontas
        left, top, right, bottom = self.text_box
        if random.random() < 0.75:
            return random.uniform(left, right), random.choice((top, bottom)) + random.uniform(-8, 8)
        return random.choice((left, right)) + random.uniform(-6, 6), random.uniform(top, bottom)

    # cruzes
    def show_bar(self, kind, n):
        self.bar_state = (kind, n)
        img = (self.bar_fill if kind == "fill" else self.bar_sweep)[n]
        if img is not self.bar_img:  # só redesenha quando o estado muda de verdade
            self.bar_img = img
            self.put(self.bar, img=img)

    def progress(self, frac):
        self.show_bar("fill", lit_count(frac))

    def sweep(self, step=0):  # corte sem progresso conhecido: uma cruz acesa vai e volta
        pos = step % (2 * CROSSES - 2)
        self.show_bar("sweep", pos if pos < CROSSES else 2 * CROSSES - 2 - pos)
        self.sweep_job = self.root.after(120, self.sweep, step + 1)

    def stop_sweep(self):
        if self.sweep_job:
            self.root.after_cancel(self.sweep_job)
            self.sweep_job = None

    def set_ready(self, ready):
        can_trim = ready and bool(self.info and self.info.get("duration"))
        self.enable_dl(ready)
        if not can_trim:
            self.mode.set(WHOLE)
        self.mode.configure(state="normal" if can_trim else "disabled")
        self.toggle_trim()

    def toggle_trim(self):
        on = self.mode.get() == PART
        for field in (self.start, self.end):
            field.configure(state="normal" if on else "disabled", text_color=BONE if on else GREY)
        self.update_span()

    def update_span(self):
        try:
            a, b = parse_time(self.start.get()), parse_time(self.end.get())
            ok = self.mode.get() == PART and a < b
        except ValueError:
            ok = False
        self.span_lbl.configure(text=f"trecho de {fmt_time(b - a)}" if ok else "")

    def busy(self, on):
        self.btn_analyze.configure(state="disabled" if on else "normal")
        self.tabs_locked = on  # trocar de aba no meio mudaria o resultado
        self.paint_tab_labels()
        self.enable_dl(not on and bool(self.info))

    def enable_dl(self, on):  # o CTkButton não apaga a cor sozinho quando desativado
        self.btn_dl.configure(state="normal" if on else "disabled", fg_color=BONE if on else ASH)

    # analisar link
    def analyze(self):
        url = self.url.get().strip()
        if not url:
            return self.say("Cole um link no campo acima para analisar.", WARN)
        self.info = None
        self.set_ready(False)
        self.busy(True)
        self.say("Analisando o link…")
        threading.Thread(target=self._analyze, args=(url,), daemon=True).start()

    def _analyze(self, url):
        try:
            with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, "noplaylist": True}) as ydl:
                self.ui(self.analyzed, ydl.extract_info(url, download=False))
        except Exception as e:
            self.ui(self.fail, e)

    def analyzed(self, info):
        self.info = info
        dur = info.get("duration")
        self.title_lbl.configure(text=info.get("title", "Sem título"), text_color=BONE)
        self.dur_lbl.configure(text=fmt_time(dur) if dur else "ao vivo")
        for field, value in ((self.start, "0:00"), (self.end, fmt_time(dur) if dur else "")):
            field.configure(state="normal")
            field.delete(0, "end")
            field.insert(0, value)
        self.set_ready(True)
        self.busy(False)
        self.progress(0)
        self.say("Link válido. Baixe o vídeo inteiro ou escolha um trecho.")

    def fail(self, err):
        self.busy(False)
        self.stop_sweep()
        self.progress(0)
        self.say(str(err).replace("ERROR: ", "").splitlines()[0][:180], WARN)

    # baixar
    def download(self):
        section = None
        if self.kind == VIDEO and self.mode.get() == PART:
            try:
                a, b = parse_time(self.start.get()), parse_time(self.end.get())
            except ValueError as e:
                return self.say(str(e), WARN)
            if not 0 <= a < b <= self.info["duration"]:
                return self.say(f"O trecho precisa ficar entre 0:00 e {fmt_time(self.info['duration'])}, "
                                "com o fim depois do início.", WARN)
            section = (a, b)
            self.sweep()  # o ffmpeg não informa progresso do corte
        else:
            self.progress(0)
        self.busy(True)
        self.say("Baixando e cortando o trecho…" if section else "Baixando…")
        threading.Thread(target=self._download, args=(self.info["webpage_url"], section, self.kind == GIF),
                         daemon=True).start()

    def _download(self, url, section, gif):
        tmp = tempfile.mkdtemp(prefix="nocturne-") if gif else None  # o vídeo do GIF é só intermediário
        try:
            opts = ydl_opts(section, self.on_progress, gif=gif, out_dir=tmp)
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)
                # o yt-dlp pula arquivos que já existem; escolhemos um nome livre antes
                opts["outtmpl"] = unique_path(ydl.prepare_filename(info)).replace("%", "%%")
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.process_ie_result(info, download=True)
            path = info["requested_downloads"][0]["filepath"]
            if gif:
                self.ui(self.say, "Convertendo para GIF…")
                gif_path = unique_path(os.path.join(OUT_DIR, os.path.splitext(os.path.basename(path))[0] + ".gif"))
                to_gif(path, gif_path)
                path = gif_path
            self.ui(self.done, path)
        except Exception as e:
            self.ui(self.fail, e)
        finally:
            if tmp:
                shutil.rmtree(tmp, ignore_errors=True)

    def switch_kind(self, kind):
        if kind == self.kind:
            return
        old, self.kind = self.kind, kind
        # a nova aba bate as asas e acende; a anterior apaga até virar fantasma
        self.tab_anim[kind] = list(range(TAB_FLAP + TAB_SHINE))
        self.tab_anim[old] = list(range(TAB_FLAP + TAB_SHINE, TAB_FLAP + TAB_SHINE + TAB_FADE))
        self.paint_tab_labels()
        self.put(self.title, img=self.sc["title"][kind])
        self.btn_dl.configure(text="Baixar GIF" if kind == GIF else "Baixar")
        # GIF sai sempre do vídeo inteiro: o painel de corte fecha como gaveta (e reabre em Vídeo)
        self.trim_open = kind == VIDEO
        # trocar no meio da animação inverte a partir de onde está, sem pulo
        self.fold_t = 0 if self.fold_t is None else 1 - self.fold_t

    def fold_step(self):
        if self.fold_t is None:
            return
        self.fold_t = min(1.0, self.fold_t + 1 / FOLD_STEPS)
        e = ease(self.fold_t)
        self.openness = e if self.trim_open else 1 - e
        self.apply_fold()
        if self.fold_t >= 1:
            self.fold_t = None

    def apply_fold(self):
        h, shift = fold_layout(self.openness, self.trim_h, self.fold_gap)
        if self.openness > 0:
            place(self.trim_card, x=self.P(W / 2), y=self.trim_top, anchor="n", width=self.P(W - 52), height=h)
        else:
            tk.Place.place_forget(self.trim_card)
        place(self.btn_dl, y=self.btn_y + shift)
        self.put(self.bar, y=self.bar_y + shift)
        self.put(self.status, y=self.status_y + shift)
        # onde o painel e o botão estavam aparece o fundo: essa faixa toda é repintada
        self.dirty.append((0, self.trim_top, self.size[0], self.P(H - 100)))

    def paint_tab_labels(self):
        for kind, layer in self.tab_lbl.items():
            if kind == self.kind:
                color = BONE
            elif self.tabs_locked:
                color = "#55535c"
            else:
                color = "#d6d3dc" if kind == self.hover else GREY
            if self.tab_color.get(kind) != color:
                self.tab_color[kind] = color
                img = text_image(kind, self.tab_font, color)
                self.put(layer, img=img, w=img.width, h=img.height, x=self.tab_x[kind] - img.width // 2,
                         y=self.P(H - 76) - img.height // 2)

    def tab_at(self, event):
        for kind, (x0, y0, x1, y1) in self.tab_hit.items():
            if x0 <= event.x <= x1 and y0 <= event.y <= y1:
                return kind
        return None

    def on_tab_click(self, event):
        kind = self.tab_at(event)
        if kind and not self.tabs_locked:
            self.switch_kind(kind)

    def on_tab_hover(self, event):
        kind = self.tab_at(event)
        if kind != self.hover:
            self.hover = kind
            self.view.configure(cursor="hand2" if kind and not self.tabs_locked else "")
            self.paint_tab_labels()

    def on_progress(self, d):
        total = d.get("total_bytes") or d.get("total_bytes_estimate")
        if d["status"] == "downloading" and total and not self.sweep_job:
            self.ui(self.progress, d["downloaded_bytes"] / total)

    def done(self, path):
        self.stop_sweep()
        self.progress(1)
        self.busy(False)
        self.say(f"Salvo em Downloads: {os.path.basename(path)}", BONE)


def selftest(report):
    """Nocturne.exe --selftest <arquivo>: baixa vídeo inteiro, um trecho e um GIF só com o que vem no pacote.
    Roda no build (build.ps1) para provar que o executável funciona antes de publicar."""
    global OUT_DIR
    OUT_DIR = tempfile.mkdtemp(prefix="nocturne-test-")
    url, lines = "https://www.youtube.com/watch?v=jNQXAC9IVRw", [f"Nocturne {VERSION}", f"ffmpeg: {FFMPEG}"]
    try:
        for label, section in (("inteiro", None), ("trecho", (5, 10))):
            with yt_dlp.YoutubeDL(ydl_opts(section)) as ydl:
                path = ydl.extract_info(url)["requested_downloads"][0]["filepath"]
            lines.append(f"{label}: {os.path.basename(path)} ({os.path.getsize(path)} bytes)")
        to_gif(path, path + ".gif")
        lines.append(f"gif: {os.path.getsize(path + '.gif')} bytes")
        lines.append("OK")
    except Exception as e:
        lines.append(f"ERRO: {e!r}")
    finally:
        shutil.rmtree(OUT_DIR, ignore_errors=True)
    with open(report, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


if __name__ == "__main__":
    if sys.stdout is None:  # executável sem console: yt-dlp e ffmpeg ainda tentam escrever na saída
        sys.stdout = sys.stderr = open(os.devnull, "w")
    if len(sys.argv) == 3 and sys.argv[1] == "--selftest":
        sys.exit(selftest(sys.argv[2]))
    # sem isso o Windows agrupa a janela com o python.exe e mostra o ícone do Python na barra de tarefas
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("nocturne.downloader")
    ctk.set_appearance_mode("dark")
    root = ctk.CTk()
    App(root)
    root.mainloop()
