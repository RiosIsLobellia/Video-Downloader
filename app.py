"""Nocturne: downloader de vídeos (YouTube, Instagram, X e tudo que o yt-dlp suporta)."""
import os
import threading

import customtkinter as ctk
import yt_dlp
from yt_dlp.utils import download_range_func

# paleta tirada da noite azul-violeta: fundo quase preto puxado pro azul, brilho espectral dos olhos
VOID, DUSK, SHADE, EDGE = "#04050b", "#0b0e1c", "#141933", "#222a52"
BONE, MUTED, SPECTRAL, WARN = "#dde3f7", "#6c7398", "#5aa9ff", "#f2789a"
UMBRA, UMBRA_HI = "#4a2fa3", "#6343d1"
WHOLE, PART = "Vídeo inteiro", "Só um trecho"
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


class App:
    def __init__(self, root):
        self.root, self.info = root, None
        root.title("Nocturne")
        root.configure(fg_color=VOID)
        root.geometry("560x480")
        root.resizable(False, False)

        def font(family, size):
            return ctk.CTkFont(family=family, size=size)

        text, small = font("Segoe UI Variable Text", 13), font("Segoe UI Variable Text", 12)
        head = font("Bahnschrift SemiBold SemiConden", 14)

        page = ctk.CTkFrame(root, fg_color="transparent")
        page.pack(fill="both", expand=True, padx=26, pady=(20, 18))

        # o nome é a única peça ousada da tela; o resto fica quieto
        ctk.CTkLabel(page, text="N O C T U R N E", text_color=SPECTRAL,
                     font=font("Bahnschrift Light Condensed", 34)).pack(anchor="w")
        ctk.CTkLabel(page, text="Baixe vídeos do YouTube, Instagram, X e outros sites, inteiros ou só um trecho.",
                     text_color=MUTED, font=small).pack(anchor="w", pady=(0, 16))

        def card():
            c = ctk.CTkFrame(page, fg_color=DUSK, corner_radius=14, border_width=1, border_color=EDGE)
            c.pack(fill="x", pady=(0, 12))
            inner = ctk.CTkFrame(c, fg_color="transparent")
            inner.pack(fill="x", padx=16, pady=14)
            return inner

        link = card()
        row = ctk.CTkFrame(link, fg_color="transparent")
        row.pack(fill="x")
        self.url = self.entry(row, text, placeholder_text="Cole o link do vídeo")
        self.url.pack(side="left", fill="x", expand=True)
        self.url.bind("<Return>", lambda e: self.analyze())
        self.btn_analyze = ctk.CTkButton(row, text="Analisar", command=self.analyze, width=96, height=38,
                                         corner_radius=8, font=head, fg_color=SHADE, hover_color=EDGE,
                                         border_width=1, border_color=EDGE, text_color=BONE,
                                         text_color_disabled=MUTED)
        self.btn_analyze.pack(side="right", padx=(10, 0))
        meta = ctk.CTkFrame(link, fg_color="transparent")
        meta.pack(fill="x", pady=(12, 0))
        self.dur_lbl = ctk.CTkLabel(meta, text="", text_color=SPECTRAL, font=head)
        self.dur_lbl.pack(side="right", anchor="n", padx=(12, 0))
        self.title_lbl = ctk.CTkLabel(meta, text="Nenhum vídeo analisado ainda.", text_color=MUTED, font=text,
                                      anchor="w", justify="left", wraplength=380)
        self.title_lbl.pack(side="left", fill="x", expand=True)

        trim = card()
        self.mode = ctk.CTkSegmentedButton(trim, values=[WHOLE, PART], command=lambda v: self.toggle_trim(),
                                           height=34, corner_radius=8, font=text, fg_color=SHADE,
                                           selected_color=UMBRA, selected_hover_color=UMBRA_HI,
                                           unselected_color=SHADE, unselected_hover_color=EDGE,
                                           text_color=BONE, text_color_disabled=MUTED)
        self.mode.set(WHOLE)
        self.mode.pack(fill="x")
        times = ctk.CTkFrame(trim, fg_color="transparent")
        times.pack(fill="x", pady=(12, 0))
        ctk.CTkLabel(times, text="De", text_color=MUTED, font=text).pack(side="left")
        self.start = self.entry(times, text, width=84, justify="center")
        self.start.pack(side="left", padx=(8, 16))
        ctk.CTkLabel(times, text="até", text_color=MUTED, font=text).pack(side="left")
        self.end = self.entry(times, text, width=84, justify="center")
        self.end.pack(side="left", padx=8)
        self.span_lbl = ctk.CTkLabel(times, text="", text_color=MUTED, font=small)
        self.span_lbl.pack(side="right")
        for field in (self.start, self.end):
            field.bind("<KeyRelease>", lambda e: self.update_span())

        self.bar = ctk.CTkProgressBar(page, height=4, corner_radius=2, fg_color=SHADE, progress_color=SPECTRAL)
        self.bar.set(0)
        self.bar.pack(fill="x", pady=(6, 14))
        self.btn_dl = ctk.CTkButton(page, text="Baixar", command=self.download, height=46, corner_radius=10,
                                    font=font("Bahnschrift SemiBold", 16), fg_color=UMBRA, hover_color=UMBRA_HI,
                                    text_color=BONE, text_color_disabled="#8f86b8")
        self.btn_dl.pack(fill="x")
        self.status = ctk.CTkLabel(page, text="", text_color=MUTED, font=small, wraplength=500)
        self.status.pack(pady=(10, 0))
        self.set_ready(False)

    def entry(self, parent, font, **kw):
        return ctk.CTkEntry(parent, height=38, corner_radius=8, font=font, fg_color=SHADE, border_width=1,
                            border_color=EDGE, text_color=BONE, placeholder_text_color=MUTED, **kw)

    def ui(self, fn, *a, **k):  # devolve o trabalho da thread pro loop do tkinter
        self.root.after(0, lambda: fn(*a, **k))

    def say(self, text, color=MUTED):
        self.status.configure(text=text, text_color=color)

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
            field.configure(state="normal" if on else "disabled", text_color=BONE if on else MUTED)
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
        self.btn_dl.configure(state="normal" if on else "disabled", fg_color=UMBRA if on else SHADE)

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
        self.say("Link válido. Baixe o vídeo inteiro ou escolha um trecho.")

    def fail(self, err):
        self.busy(False)
        self.bar.stop()
        self.bar.configure(mode="determinate")
        self.bar.set(0)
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
            self.bar.configure(mode="indeterminate")  # o ffmpeg não informa progresso do corte
            self.bar.start()
        else:
            self.bar.configure(mode="determinate")
            self.bar.set(0)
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
        if d["status"] == "downloading" and total:
            self.ui(self.bar.set, d["downloaded_bytes"] / total)

    def done(self, path):
        self.bar.stop()
        self.bar.configure(mode="determinate")
        self.bar.set(1)
        self.busy(False)
        self.say(f"Salvo em Downloads: {os.path.basename(path)}", BONE)


if __name__ == "__main__":
    ctk.set_appearance_mode("dark")
    root = ctk.CTk()
    App(root)
    root.mainloop()
