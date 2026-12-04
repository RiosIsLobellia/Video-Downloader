"""Nocturne: downloader de vídeos (YouTube, Instagram, X e tudo que o yt-dlp suporta)."""
import ctypes
import os
import random
import shutil
import subprocess
import sys
import tempfile
import threading
import tkinter as tk

import customtkinter as ctk
import yt_dlp
from yt_dlp.utils import download_range_func

# monocromático gótico: preto puro, grafite, osso; azul frio e rosa-sangue só para sinais
INK, CRYPT, ASH, SMOKE = "#000000", "#0d0d0f", "#1a1a1e", "#2c2c32"
BONE, GREY, FROST, WARN = "#ece9e4", "#aaa7b1", "#8fa6e8", "#e0657e"
WHOLE, PART = "Vídeo inteiro", "Só um trecho"
VIDEO, GIF = "Vídeo", "GIFs"  # abas do rodapé
GIF_FPS, GIF_WIDTH = 15, 480  # GIF fica pesado rápido: 15 quadros/s e no máximo 480 px de largura
CROSSES = 12
W, H = 560, 700  # tamanho fixo da janela
RAIN_COUNT = 14  # cruzes coloridas caindo no fundo ao mesmo tempo
TITLE_FRAMES, SPARK_LEVELS = 60, 10  # quadros da onda do título e estágios de cada brilho (tools/make_assets.py)
TAB_FLAP, TAB_SHINE, TAB_FADE = 12, 12, 6  # quadros do ornamento das abas: asas, reflexo, apagar
FOLD_STEPS = 9  # quadros da gaveta que fecha/abre o painel de corte (~0,4 s)
VERSION = "1.0.0"
ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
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


def cut(sheet, x, y, w, h):
    """Recorta um quadro de uma imagem com vários quadros (o tkinter não expõe isso direto)."""
    img = tk.PhotoImage(width=w, height=h)
    img.tk.call(img, "copy", sheet, "-from", x, y, x + w, y + h, "-to", 0, 0)
    return img


def ease(t):
    """Suaviza começo e fim de um movimento (t de 0 a 1)."""
    return t * t * (3 - 2 * t)


def fold_layout(openness, full_h, gap):
    """Altura do painel e deslocamento do que está abaixo dele, para abertura de 0 (fechado) a 1 (aberto)."""
    return max(1, round(full_h * openness)), -round(gap * (1 - openness))


def fall_every(height):
    """A cada quantos quadros a cruz desce 1 px: as maiores (mais perto) descem mais rápido.
    Sempre 1 px inteiro num ritmo fixo: frações de pixel fazem a cruz andar e parar no arredondamento (tranco).
    Ritmos sempre pares: a chuva só anda nos quadros pares, e nos ímpares o Tk redesenha só o título
    em vez da janela inteira (o que mais gasta CPU)."""
    return 2 if height >= 100 else 4 if height >= 78 else 6


def spark_level(step):
    """Estágio do brilho ao longo da vida: cresce até o máximo e some; None quando acabou."""
    step = int(step)
    level = step if step < SPARK_LEVELS else 2 * SPARK_LEVELS - 1 - step
    return level if level >= 0 else None


class App:
    def __init__(self, root):
        self.root, self.info, self.sweep_job, self.sparks = root, None, None, []
        root.title("Nocturne")
        root.configure(fg_color=INK)
        root.geometry(f"{W}x{H}")
        root.resizable(False, False)
        root.iconbitmap(os.path.join(ASSETS, "icon.ico"))

        def sans(size, weight="normal"):
            return ctk.CTkFont(family="Segoe UI Variable Text", size=size, weight=weight)

        text, small, soft = sans(14), sans(12), sans(13)

        # a janela inteira é um canvas: só assim as cruzes do fundo passam por trás de tudo
        # (no Tk, cada label/frame cobriria o fundo com um retângulo opaco)
        # shortcut: posições em pixels assumem a escala de tela 100%; com 125%+ usar ScalingTracker do ctk
        self.bg = bg = tk.Canvas(root, bg=INK, highlightthickness=0)
        bg.pack(fill="both", expand=True)
        cx = W // 2

        # chuva de cruzes coloridas desfocadas, sempre descendo; criada primeiro para ficar no fundo
        rain_dir = os.path.join(ASSETS, "rain")
        self.rain_imgs = {}  # altura (camada de profundidade) -> imagens dessa camada
        for f in sorted(os.listdir(rain_dir)):
            img = tk.PhotoImage(file=os.path.join(rain_dir, f))
            self.rain_imgs.setdefault(img.height(), []).append(img)
        self.rain = []
        # as menores (mais longe) são criadas primeiro: quando se cruzam, a mais perto fica na frente
        for h in sorted(random.choice(list(self.rain_imgs)) for _ in range(RAIN_COUNT)):
            item = bg.create_image(random.randrange(W), random.randrange(-80, H),
                                   image=random.choice(self.rain_imgs[h]))
            # [item, ritmo, fase, camada]: a fase desencontra os passos para as cruzes não andarem em bloco
            self.rain.append([item, fall_every(h), random.choice((0, 2, 4)), h])  # fase par: só quadros pares

        # título holográfico: quadros prontos da onda, com brilhos nascendo e morrendo em volta
        self.title_sets = {}  # aba -> quadros da onda: azul em Vídeo, vermelha em GIFs
        for kind, name in ((VIDEO, "title_frames.png"), (GIF, "title_frames_red.png")):
            sheet = tk.PhotoImage(file=os.path.join(ASSETS, name))
            fw, fh = sheet.width(), sheet.height() // TITLE_FRAMES
            self.title_sets[kind] = [cut(sheet, 0, i * fh, fw, fh) for i in range(TITLE_FRAMES)]
        self.title_frames = self.title_sets[VIDEO]
        sp = tk.PhotoImage(file=os.path.join(ASSETS, "sparkle_frames.png"))
        self.spark_frames = [cut(sp, i * sp.height(), 0, sp.height(), sp.height()) for i in range(SPARK_LEVELS)]
        cy = 18 + fh // 2
        self.title_item = bg.create_image(cx, cy, image=self.title_frames[0])
        m = 16  # margem em volta das letras dentro de cada quadro
        self.text_box = (cx - fw / 2 + m, cy - fh / 2 + m, cx + fw / 2 - m, cy + fh / 2 - m)

        y = 18 + fh + 4
        bg.create_text(cx, y, text="·   ─────────   ✶   ─────────   ·", fill="#55535c", font=small, anchor="n")
        bg.create_text(cx, y + 24, text="Baixe vídeos inteiros, ou só o trecho que importa.", fill=GREY,
                       font=sans(16), anchor="n")
        self.y = y + 70

        def place(widget, gap, tags=()):  # empilha um componente no canvas e desce o cursor
            item = bg.create_window(cx, self.y, window=widget, anchor="n", width=W - 52, tags=tags)
            widget.update_idletasks()
            self.y += widget.winfo_reqheight() + gap
            return item

        def card():
            c = ctk.CTkFrame(bg, fg_color=CRYPT, bg_color=INK, corner_radius=12, border_width=1,
                             border_color=SMOKE)
            inner = ctk.CTkFrame(c, fg_color="transparent")
            inner.pack(fill="x", padx=16, pady=14)
            return c, inner

        link_card, link = card()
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
        place(link_card, 10)

        trim_card, trim = card()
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
        # o painel do corte some na aba GIFs; tudo abaixo dele leva a tag "below" para subir junto
        trim_top = self.y
        self.trim_win = place(trim_card, 18)
        self.trim_h, self.fold_gap = trim_card.winfo_reqheight(), self.y - trim_top
        self.trim_open, self.fold_t, self.below_shift = True, None, 0

        # barra de progresso: uma fileira de cruzes que acendem. Cada estado é UMA imagem montada aqui:
        # o Tk paga um custo fixo por imagem a cada redesenho, e 12 cruzes soltas eram o item mais caro da tela
        lit = tk.PhotoImage(file=os.path.join(ASSETS, "cross_lit.png"))
        dim = tk.PhotoImage(file=os.path.join(ASSETS, "cross_dim.png"))
        w, gap = lit.width(), 7

        def bar(is_lit):
            img = tk.PhotoImage(width=CROSSES * w + (CROSSES - 1) * gap, height=lit.height())
            for i in range(CROSSES):
                img.tk.call(img, "copy", lit if is_lit(i) else dim, "-to", i * (w + gap), 0)
            return img

        self.bar_fill = [bar(lambda i, n=n: i < n) for n in range(CROSSES + 1)]  # 0 a 12 acesas
        self.bar_sweep = [bar(lambda i, p=p: i == p) for p in range(CROSSES)]  # só a cruz p acesa
        self.bar = bg.create_image(cx, self.y, image=self.bar_fill[0], anchor="n", tags="below")
        self.bar_img = self.bar_fill[0]
        self.y += lit.height() + 12

        self.btn_dl = ctk.CTkButton(bg, text="Baixar", command=self.download, height=46, corner_radius=8,
                                    font=sans(16, "bold"), fg_color=BONE, bg_color=INK, hover_color="#c4c0c9",
                                    text_color=INK, text_color_disabled=GREY)
        place(self.btn_dl, 12, tags="below")
        self.status = bg.create_text(cx, self.y, text="", fill=GREY, font=soft, width=W - 60, anchor="n",
                                     justify="center", tags="below")

        # abas do rodapé: nome + ornamento cromado; a escolhida acende na cor do título
        n = TAB_FLAP + TAB_SHINE + TAB_FADE
        self.tab_frames, self.tab_items, self.tab_anim, self.tab_hit = {}, {}, {}, {}
        for i, (kind, name) in enumerate(((VIDEO, "tab_blue.png"), (GIF, "tab_red.png"))):
            sheet = tk.PhotoImage(file=os.path.join(ASSETS, name))
            tw, th = sheet.width(), sheet.height() // n
            self.tab_frames[kind] = [cut(sheet, 0, j * th, tw, th) for j in range(n)]
            x = cx + (W - 52) / 4 * (-1 if i == 0 else 1)  # centro de cada metade
            self.tab_items[kind] = (bg.create_text(x, H - 76, text=kind, font=sans(15, "bold"), fill=GREY),
                                    bg.create_image(x, H - 36, image=self.tab_frames[kind][-1]))  # -1: fantasma
            self.tab_hit[kind] = (x - 110, H - 96, x + 110, H - 4)
        self.kind, self.tabs_locked, self.hover = None, False, None
        bg.bind("<Button-1>", self.on_tab_click)
        bg.bind("<Motion>", self.on_tab_hover)
        self.switch_kind(VIDEO)
        self.set_ready(False)
        self.tick()

    def entry(self, parent, font, **kw):
        return ctk.CTkEntry(parent, height=38, corner_radius=6, font=font, fg_color=ASH, border_width=1,
                            border_color=SMOKE, text_color=BONE, placeholder_text_color=GREY, **kw)

    def ui(self, fn, *a, **k):  # devolve o trabalho da thread pro loop do tkinter
        self.root.after(0, lambda: fn(*a, **k))

    def say(self, text, color=GREY):
        self.bg.itemconfigure(self.status, text=text, fill=color)

    # título vivo: avança a onda e a vida de cada brilho a cada 40 ms
    def tick(self, frame=0):
        # título e chuva mudam só nos quadros pares, juntos: nos ímpares quase nada é redesenhado.
        # A onda pula de 2 em 2 quadros e mantém a velocidade; num degradê suave o salto não aparece.
        if frame % 2 == 0:
            self.bg.itemconfigure(self.title_item, image=self.title_frames[frame % TITLE_FRAMES])
        self.fold_step()
        for kind, queue in self.tab_anim.items():
            if queue:
                self.bg.itemconfigure(self.tab_items[kind][1], image=self.tab_frames[kind][queue.pop(0)])
        for spark in self.sparks[:]:
            spark[1] += 0.5  # meio estágio por quadro: cada brilho vive ~1,6 s
            level = spark_level(spark[1])
            if level is None:
                self.bg.delete(spark[0])
                self.sparks.remove(spark)
            else:
                self.bg.itemconfigure(spark[0], image=self.spark_frames[level])
        for drop in self.rain:
            if (frame + drop[2]) % drop[1]:
                continue  # não é a vez desta cruz: nada muda, nada é redesenhado
            self.bg.move(drop[0], 0, 1)
            if self.bg.coords(drop[0])[1] > H + 60:  # saiu por baixo: volta por cima, com outra cor e coluna
                self.bg.itemconfigure(drop[0], image=random.choice(self.rain_imgs[drop[3]]))
                self.bg.coords(drop[0], random.randrange(W), -60)
        if len(self.sparks) < 2 and random.random() < 0.025:
            self.sparks.append([self.bg.create_image(*self.spark_spot(), image=self.spark_frames[0]), 0])
        self.root.after(40, self.tick, frame + 1)

    def spark_spot(self):  # um ponto na borda das letras: em cima, embaixo ou nas pontas
        left, top, right, bottom = self.text_box
        if random.random() < 0.75:
            return random.uniform(left, right), random.choice((top, bottom)) + random.uniform(-8, 8)
        return random.choice((left, right)) + random.uniform(-6, 6), random.uniform(top, bottom)

    # cruzes
    def show_bar(self, img):
        if img is not self.bar_img:  # só redesenha quando o estado muda de verdade
            self.bar_img = img
            self.bg.itemconfigure(self.bar, image=img)

    def progress(self, frac):
        self.show_bar(self.bar_fill[lit_count(frac)])

    def sweep(self, step=0):  # corte sem progresso conhecido: uma cruz acesa vai e volta
        pos = step % (2 * CROSSES - 2)
        self.show_bar(self.bar_sweep[pos if pos < CROSSES else 2 * CROSSES - 2 - pos])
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
        if old:
            self.tab_anim[old] = list(range(TAB_FLAP + TAB_SHINE, TAB_FLAP + TAB_SHINE + TAB_FADE))
        self.paint_tab_labels()
        self.title_frames = self.title_sets[kind]
        self.btn_dl.configure(text="Baixar GIF" if kind == GIF else "Baixar")
        # GIF sai sempre do vídeo inteiro: o painel de corte fecha como gaveta (e reabre em Vídeo)
        self.trim_open = kind == VIDEO
        if old:  # trocar no meio da animação inverte a partir de onde está, sem pulo
            self.fold_t = 0 if self.fold_t is None else 1 - self.fold_t

    def fold_step(self):
        if self.fold_t is None:
            return
        self.fold_t = min(1.0, self.fold_t + 1 / FOLD_STEPS)
        e = ease(self.fold_t)
        openness = e if self.trim_open else 1 - e
        h, shift = fold_layout(openness, self.trim_h, self.fold_gap)
        self.bg.itemconfigure(self.trim_win, height=h, state="normal" if openness > 0 else "hidden")
        self.bg.move("below", 0, shift - self.below_shift)
        self.below_shift = shift
        if self.fold_t >= 1:
            self.fold_t = None

    def paint_tab_labels(self):
        for kind, (label, _) in self.tab_items.items():
            if kind == self.kind:
                color = BONE
            elif self.tabs_locked:
                color = "#55535c"
            else:
                color = "#d6d3dc" if kind == self.hover else GREY
            self.bg.itemconfigure(label, fill=color)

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
            self.bg.configure(cursor="hand2" if kind and not self.tabs_locked else "")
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
