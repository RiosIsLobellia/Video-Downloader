# Nocturne

Downloader de vídeos com janela pequena e tema escuro. Baixa de YouTube, Instagram, X e de [todos os sites que o yt-dlp suporta](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md), e pode baixar só um trecho do vídeo.

## Rodar

Precisa de Python 3 e do [ffmpeg](https://ffmpeg.org) no PATH.

As imagens de `assets/` (título animado, brilhos, cruzes, ícone) já vêm prontas. Para gerá-las de novo depois de mudar a arte em `assets/src`, instale `pillow` e a fonte [Ghosthey](https://www.1001fonts.com/ghosthey-font.html) e rode `python tools/make_assets.py`.

```
pip install -r requirements.txt
python app.py
```

1. Cole o link e clique em **ANALISAR**.
2. Opcional: marque **cortar trecho** e preencha início e fim (`1:30`, `90` ou `1:02:03`).
3. Clique em **Baixar**. O arquivo vai para a pasta Downloads.

Na aba **GIFs** (rodapé), o mesmo link vira um `.gif` de verdade (15 quadros/s, até 480 px de largura), com ou sem corte de trecho. Útil para os "GIFs" do X, que o site entrega como vídeo.

Teste: `python test_app.py`
