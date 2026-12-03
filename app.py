"""Nocturne: downloader de vídeos (YouTube, Instagram, X e tudo que o yt-dlp suporta)."""
import os
import threading
import tkinter as tk
from tkinter import ttk

import yt_dlp
from yt_dlp.utils import download_range_func

BG, PANEL, FG, MUTED, BLOOD, BLOOD_HI = "#0a0a0c", "#141418", "#d8d4dc", "#6b6570", "#8a0018", "#c4002a"
FONT = ("Consolas", 10)
OUT_DIR = os.path.join(os.path.expanduser("~"), "Downloads")


def parse_time(text):
    """'90', '1:30' ou '1:02:03' -> segundos."""
    parts = text.strip().split(":")
    if not 1 <= len(parts) <= 3 or not all(p.strip().isdigit() for p in parts):
        raise ValueError(f"tempo inválido: {text!r} (use 1:30 ou 90)")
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


def dark_titlebar(root):
    try:
        import ctypes
        root.update()
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(ctypes.c_int(1)), 4)
    except Exception:
        pass  # só existe no Windows 10+; fora dele a barra fica padrão


class App:
    def __init__(self, root):
        self.root, self.info = root, None
        root.title("Nocturne")
        root.configure(bg=BG)
        root.geometry("520x340")
        root.resizable(False, False)
        dark_titlebar(root)

        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Blood.Horizontal.TProgressbar", troughcolor=PANEL, background=BLOOD_HI,
                        bordercolor=BG, lightcolor=BLOOD_HI, darkcolor=BLOOD, thickness=6)

        tk.Label(root, text="✝  N O C T U R N E  ✝", bg=BG, fg=BLOOD_HI,
                 font=("Georgia", 20, "italic")).pack(pady=(18, 0))
        tk.Label(root, text="arranque vídeos das sombras da rede", bg=BG, fg=MUTED,
                 font=("Consolas", 9)).pack()

        row = tk.Frame(root, bg=BG)
        row.pack(fill="x", padx=24, pady=(16, 6))
        self.url = self.entry(row)
        self.url.pack(side="left", fill="x", expand=True, ipady=6)
        self.url.bind("<Return>", lambda e: self.analyze())
        self.btn_analyze = self.button(row, "ANALISAR", self.analyze)
        self.btn_analyze.pack(side="right", padx=(8, 0))

        self.title_lbl = tk.Label(root, text="cole um link e invoque.", bg=BG, fg=MUTED, font=("Consolas", 9),
                                  anchor="w", justify="left", wraplength=470)
        self.title_lbl.pack(fill="x", padx=24)

        trim = tk.Frame(root, bg=BG)
        trim.pack(fill="x", padx=24, pady=10)
        self.do_trim = tk.BooleanVar()
        self.chk = tk.Checkbutton(trim, text="cortar trecho", variable=self.do_trim, command=self.toggle_trim,
                                  bg=BG, fg=FG, selectcolor=PANEL, activebackground=BG,
                                  activeforeground=BLOOD_HI, disabledforeground="#3a3540", font=FONT)
        self.chk.pack(side="left")
        self.end = self.entry(trim, width=9)
        self.end.pack(side="right", ipady=3)
        tk.Label(trim, text="até", bg=BG, fg=MUTED, font=FONT).pack(side="right", padx=6)
        self.start = self.entry(trim, width=9)
        self.start.pack(side="right", ipady=3)
        tk.Label(trim, text="de", bg=BG, fg=MUTED, font=FONT).pack(side="right", padx=6)

        self.bar = ttk.Progressbar(root, style="Blood.Horizontal.TProgressbar", maximum=100)
        self.bar.pack(fill="x", padx=24, pady=(6, 12))
        self.btn_dl = self.button(root, "BAIXAR", self.download)
        self.btn_dl.pack()
        self.status = tk.Label(root, text="", bg=BG, fg=MUTED, font=("Consolas", 9), wraplength=470)
        self.status.pack(pady=(10, 0))
        self.set_ready(False)

    # widgets no estilo da casa
    def entry(self, parent, **kw):
        return tk.Entry(parent, bg=PANEL, fg=FG, insertbackground=BLOOD_HI, relief="flat", font=FONT,
                        highlightthickness=1, highlightbackground="#2a2530", highlightcolor=BLOOD_HI,
                        disabledbackground="#0f0f12", disabledforeground="#3a3540", **kw)

    def button(self, parent, text, cmd):
        return tk.Button(parent, text=text, command=cmd, bg=BLOOD, fg=FG, activebackground=BLOOD_HI,
                         activeforeground="white", disabledforeground="#4a4048", relief="flat", bd=0,
                         font=("Consolas", 10, "bold"), padx=14, pady=4, cursor="hand2")

    def ui(self, fn, *a, **k):  # devolve o trabalho da thread pro loop do tkinter
        self.root.after(0, lambda: fn(*a, **k))

    def say(self, text, color=MUTED):
        self.status.config(text=text, fg=color)

    def set_ready(self, ready):
        can_trim = ready and bool(self.info and self.info.get("duration"))
        self.btn_dl.config(state="normal" if ready else "disabled")
        self.chk.config(state="normal" if can_trim else "disabled")
        if not can_trim:
            self.do_trim.set(False)
        self.toggle_trim()

    def toggle_trim(self):
        state = "normal" if self.do_trim.get() else "disabled"
        self.start.config(state=state)
        self.end.config(state=state)

    def busy(self, on):
        self.btn_analyze.config(state="disabled" if on else "normal")
        self.btn_dl.config(state="disabled" if on or not self.info else "normal")

    # analisar link
    def analyze(self):
        url = self.url.get().strip()
        if not url:
            return
        self.info = None
        self.set_ready(False)
        self.busy(True)
        self.say("invocando...")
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
        self.title_lbl.config(text=f"{info.get('title', '?')}  ·  {fmt_time(dur) if dur else 'duração desconhecida'}",
                              fg=FG)
        for field, value in ((self.start, "0:00"), (self.end, fmt_time(dur) if dur else "")):
            field.config(state="normal")
            field.delete(0, "end")
            field.insert(0, value)
        self.set_ready(True)
        self.busy(False)
        self.say("link válido. escolha o trecho ou baixe inteiro.")

    def fail(self, err):
        self.busy(False)
        self.bar.stop()
        self.bar.config(mode="determinate", value=0)
        self.say(str(err).replace("ERROR: ", "").splitlines()[0][:180], BLOOD_HI)

    # baixar
    def download(self):
        section = None
        if self.do_trim.get():
            try:
                a, b = parse_time(self.start.get()), parse_time(self.end.get())
            except ValueError as e:
                return self.say(str(e), BLOOD_HI)
            if not 0 <= a < b <= self.info["duration"]:
                return self.say(f"o trecho precisa ficar entre 0:00 e {fmt_time(self.info['duration'])}, "
                                "com o fim depois do início.", BLOOD_HI)
            section = (a, b)
            self.bar.config(mode="indeterminate")  # o ffmpeg não informa progresso do corte
            self.bar.start(12)
        else:
            self.bar.config(mode="determinate", value=0)
        self.busy(True)
        self.say("cortando..." if section else "baixando...")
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
            self.ui(self.bar.config, value=d["downloaded_bytes"] / total * 100)

    def done(self, path):
        self.bar.stop()
        self.bar.config(mode="determinate", value=100)
        self.busy(False)
        self.say(f"salvo em Downloads: {os.path.basename(path)}", FG)


if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()
