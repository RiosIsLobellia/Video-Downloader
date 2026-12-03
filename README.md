# Nocturne

Downloader de vídeos com janela pequena e tema escuro. Baixa de YouTube, Instagram, X e de [todos os sites que o yt-dlp suporta](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md), e pode baixar só um trecho do vídeo.

## Rodar

Precisa de Python 3, do [ffmpeg](https://ffmpeg.org) no PATH e da fonte [Ghosthey](https://www.1001fonts.com/ghosthey-font.html) instalada (sem ela o título usa a fonte padrão).

```
pip install -r requirements.txt
python app.py
```

1. Cole o link e clique em **ANALISAR**.
2. Opcional: marque **cortar trecho** e preencha início e fim (`1:30`, `90` ou `1:02:03`).
3. Clique em **BAIXAR**. O arquivo vai para a pasta Downloads.

Teste: `python test_app.py`
