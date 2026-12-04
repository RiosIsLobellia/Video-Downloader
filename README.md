# Nocturne

Baixe vídeos e GIFs da internet numa janela pequena e escura. Funciona com YouTube, Instagram, X (Twitter), TikTok e [mais de mil sites](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md). Também dá para baixar só um trecho do vídeo.

![Nocturne](docs/screenshot.png)

## Instalar

Só para Windows 10 e 11. Não precisa instalar Python nem mais nada.

1. Na página de [**Releases**](https://github.com/RiosIsLobellia/Video-Downloader/releases/latest), baixe o arquivo `Nocturne-…-windows.zip`.
2. Clique com o botão direito no zip → **Extrair tudo…**
3. Abra a pasta extraída e dê dois cliques em **Nocturne.exe**.

Na primeira vez, o Windows pode mostrar *"O Windows protegeu o computador"*. Isso acontece porque o programa não tem assinatura digital paga. Para abrir, clique em **Mais informações → Executar assim mesmo**.

Deixe o `Nocturne.exe` junto com os outros arquivos da pasta: ele precisa deles. Se quiser abrir pelo menu Iniciar ou pela área de trabalho, crie um atalho (botão direito → **Mostrar mais opções → Criar atalho**).

## Como usar

1. Cole o link e clique em **Analisar**.
2. Opcional: escolha **Só um trecho** e preencha o início e o fim (`1:30`, `90` ou `1:02:03`).
3. Clique em **Baixar**. O arquivo vai para a pasta **Downloads**.

Na aba **GIFs**, lá embaixo, o link vira um `.gif` de verdade, sempre do vídeo inteiro (15 quadros/s, até 480 px de largura). Serve para os "GIFs" do X, que o site entrega como vídeo.

Se você baixar o mesmo vídeo duas vezes, o segundo arquivo ganha um `(1)` no nome em vez de substituir o primeiro.

## Para desenvolvedores

Rodar pelo código-fonte (precisa de Python 3 e do [ffmpeg](https://ffmpeg.org) no PATH):

```
pip install -r requirements.txt
python app.py
```

Testes: `python test_app.py`

Gerar o executável: `pip install pyinstaller` e depois `.\build.ps1`. Para um pacote menor, baixe o `ffmpeg-release-essentials.zip` de [gyan.dev](https://www.gyan.dev/ffmpeg/builds/) e coloque `bin\ffmpeg.exe` e `LICENSE` em `vendor\ffmpeg\`. Essa pasta fica fora do git. Sem ela, o script usa o ffmpeg do PATH. O script cria `dist\Nocturne-<versão>-windows.zip` com o ffmpeg incluído. Antes de compactar, ele baixa, corta e converte um vídeo de teste usando só o que está no pacote.

As imagens de `assets/` (título animado, brilhos, cruzes, ícone) já vêm prontas. Para gerá-las de novo depois de mudar a arte em `assets/src`, instale a fonte [Ghosthey](https://www.1001fonts.com/ghosthey-font.html) e rode `python tools/make_assets.py`.

## Créditos

- [yt-dlp](https://github.com/yt-dlp/yt-dlp) faz os downloads (Unlicense).
- [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter) é usado na interface (MIT).
- O [FFmpeg](https://ffmpeg.org) vai incluído no executável, na versão "essentials" de [gyan.dev](https://www.gyan.dev/ffmpeg/builds/). Ele é distribuído sob a licença GPL, que está em `FFMPEG-LICENSE.txt`. O código-fonte está em [ffmpeg.org](https://ffmpeg.org/download.html).
- A fonte do título é a [Ghosthey](https://www.1001fonts.com/ghosthey-font.html).
