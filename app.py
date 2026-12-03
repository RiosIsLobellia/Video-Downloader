"""Nocturne: downloader de vídeos (YouTube, Instagram, X e tudo que o yt-dlp suporta)."""
import os
import threading
import tkinter as tk

import customtkinter as ctk
import yt_dlp
from yt_dlp.utils import download_range_func

# monocromático gótico: preto puro, grafite, osso; azul frio e rosa-sangue só para sinais
INK, CRYPT, ASH, SMOKE = "#000000", "#0d0d0f", "#1a1a1e", "#2c2c32"
BONE, GREY, FROST, WARN = "#ece9e4", "#8b8893", "#8b9bcc", "#c9546b"
WHOLE, PART = "Vídeo inteiro", "Só um trecho"
CROSSES = 12
ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
OUT_DIR = os.path.join(os.path.expanduser("~"), "Downloads")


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


def ydl_opts(section=None, hook=None):
    """section = (inicio, fim) em segundos para baixar só esse trecho."""
    name = "%(title).80s"
    opts = {
        "quiet": True, "no_warnings": True, "noplaylist": True,
        "format": "bv*+ba/b", "merge_output_format": "mp4",
        "progress_hooks": [hook] if hook else [],
    }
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
    opts["outtmpl"] = os.path.join(OUT_DIR, name + ".%(ext)s")
    return opts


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


class App:
    def __init__(self, root):
        self.root, self.info, self.sweep_job = root, None, None
        root.title("Nocturne")
        root.configure(fg_color=INK)
        root.geometry("560x610")
        root.resizable(False, False)

        def serif(size, slant="roman", weight="normal"):
            return ctk.CTkFont(family="Palatino Linotype", size=size, slant=slant, weight=weight)

        text, small, italic = serif(14), serif(12), serif(13, "italic")
        self.text_font = text

        page = ctk.CTkFrame(root, fg_color="transparent")
        page.pack(fill="both", expand=True, padx=26, pady=(14, 16))

        ctk.CTkLabel(page, text="Nocturne", text_color=BONE, font=ctk.CTkFont(family="ghosthey", size=52)).pack()
        ctk.CTkLabel(page, text="·   ─────────   ✶   ─────────   ·", text_color="#4a4850", font=small).pack()
        ctk.CTkLabel(page, text="baixe vídeos inteiros, ou só o trecho que importa", text_color=GREY,
                     font=italic).pack(pady=(2, 16))

        def card():
            c = ctk.CTkFrame(page, fg_color=CRYPT, corner_radius=12, border_width=1, border_color=SMOKE)
            c.pack(fill="x", pady=(0, 10))
            inner = ctk.CTkFrame(c, fg_color="transparent")
            inner.pack(fill="x", padx=16, pady=14)
            return inner

        link = card()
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
        self.title_lbl = ctk.CTkLabel(meta, text="Nenhum vídeo analisado ainda.", text_color=GREY, font=italic,
                                      anchor="w", justify="left", wraplength=390)
        self.title_lbl.pack(side="left", fill="x", expand=True)

        trim = card()
        self.mode = ctk.CTkSegmentedButton(trim, values=[WHOLE, PART], command=lambda v: self.toggle_trim(),
                                           height=34, corner_radius=6, font=text, fg_color=ASH,
                                           selected_color="#3a3a42", selected_hover_color="#46464f",
                                           unselected_color=ASH, unselected_hover_color=SMOKE,
                                           text_color=BONE, text_color_disabled=GREY)
        self.mode.set(WHOLE)
        self.mode.pack(fill="x")
        times = ctk.CTkFrame(trim, fg_color="transparent")
        times.pack(fill="x", pady=(12, 0))
        ctk.CTkLabel(times, text="de", text_color=GREY, font=italic).pack(side="left")
        self.start = self.entry(times, text, width=84, justify="center")
        self.start.pack(side="left", padx=(8, 14))
        ctk.CTkLabel(times, text="até", text_color=GREY, font=italic).pack(side="left")
        self.end = self.entry(times, text, width=84, justify="center")
        self.end.pack(side="left", padx=8)
        self.span_lbl = ctk.CTkLabel(times, text="", text_color=FROST, font=italic)
        self.span_lbl.pack(side="right")
        for field in (self.start, self.end):
            field.bind("<KeyRelease>", lambda e: self.update_span())

        # barra de progresso: uma fileira de cruzes que acendem
        self.lit = tk.PhotoImage(file=os.path.join(ASSETS, "cross_lit.png"))
        self.dim = tk.PhotoImage(file=os.path.join(ASSETS, "cross_dim.png"))
        w, gap = self.lit.width(), 7
        self.bar = tk.Canvas(page, bg=INK, highlightthickness=0, height=self.lit.height(),
                             width=CROSSES * w + (CROSSES - 1) * gap)
        self.bar.pack(pady=(8, 12))
        self.crosses = [self.bar.create_image(i * (w + gap), 0, image=self.dim, anchor="nw") for i in range(CROSSES)]

        self.btn_dl = ctk.CTkButton(page, text="Baixar", command=self.download, height=46, corner_radius=8,
                                    font=serif(17, weight="bold"), fg_color=BONE, hover_color="#c4c0c9",
                                    text_color=INK, text_color_disabled=GREY)
        self.btn_dl.pack(fill="x")
        self.status = ctk.CTkLabel(page, text="", text_color=GREY, font=italic, wraplength=500)
        self.status.pack(pady=(10, 0))
        self.set_ready(False)

    def entry(self, parent, font, **kw):
        return ctk.CTkEntry(parent, height=38, corner_radius=6, font=font, fg_color=ASH, border_width=1,
                            border_color=SMOKE, text_color=BONE, placeholder_text_color=GREY, **kw)

    def ui(self, fn, *a, **k):  # devolve o trabalho da thread pro loop do tkinter
        self.root.after(0, lambda: fn(*a, **k))

    def say(self, text, color=GREY):
        self.status.configure(text=text, text_color=color)

    # cruzes
    def progress(self, frac):
        n = lit_count(frac)
        for i, c in enumerate(self.crosses):
            self.bar.itemconfigure(c, image=self.lit if i < n else self.dim)

    def sweep(self, step=0):  # corte sem progresso conhecido: uma cruz acesa vai e volta
        pos = step % (2 * CROSSES - 2)
        pos = pos if pos < CROSSES else 2 * CROSSES - 2 - pos
        for i, c in enumerate(self.crosses):
            self.bar.itemconfigure(c, image=self.lit if i == pos else self.dim)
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
        self.title_lbl.configure(text=info.get("title", "Sem título"), text_color=BONE, font=self.text_font)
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
        if self.mode.get() == PART:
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
        threading.Thread(target=self._download, args=(self.info["webpage_url"], section), daemon=True).start()

    def _download(self, url, section):
        try:
            opts = ydl_opts(section, self.on_progress)
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)
                # o yt-dlp pula arquivos que já existem; escolhemos um nome livre antes
                opts["outtmpl"] = unique_path(ydl.prepare_filename(info)).replace("%", "%%")
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.process_ie_result(info, download=True)
            path = info["requested_downloads"][0]["filepath"]
            self.ui(self.done, path)
        except Exception as e:
            self.ui(self.fail, e)

    def on_progress(self, d):
        total = d.get("total_bytes") or d.get("total_bytes_estimate")
        if d["status"] == "downloading" and total and not self.sweep_job:
            self.ui(self.progress, d["downloaded_bytes"] / total)

    def done(self, path):
        self.stop_sweep()
        self.progress(1)
        self.busy(False)
        self.say(f"Salvo em Downloads: {os.path.basename(path)}", BONE)


if __name__ == "__main__":
    ctk.set_appearance_mode("dark")
    root = ctk.CTk()
    App(root)
    root.mainloop()
