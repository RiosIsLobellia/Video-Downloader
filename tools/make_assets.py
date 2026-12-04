"""Gera as imagens de assets/ a partir de assets/src e da fonte Ghosthey.

Só precisa rodar quando mudar a arte: pip install pillow; python tools/make_assets.py
O app em si não usa Pillow, só lê os PNGs prontos.
"""
import math
import os
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
from app import INK, RAIN_SUB, SPARK_LEVELS, TAB_FADE, TAB_FLAP, TAB_SHINE, TITLE_FRAMES, ease  # noqa: E402

ASSETS = os.path.join(ROOT, "assets")
SRC = os.path.join(ASSETS, "src")
FONT = os.path.join(os.environ["LOCALAPPDATA"], "Microsoft", "Windows", "Fonts", "ghosthey.regular.ttf")


def chrome_cross(height):
    """Cruz com o relevo cromado realçado, recortada na altura pedida."""
    im = Image.open(os.path.join(SRC, "cross.png")).convert("RGBA")
    im = im.crop(im.getbbox())
    im = im.resize((round(im.width * height / im.height), height), Image.LANCZOS)
    # o relevo original é cinza 205-245 sobre branco; abrir esse intervalo deixa o contorno visível
    lut = lambda v: max(60, min(255, round(60 + (v - 205) * 195 / 50)))  # noqa: E731
    r, g, b, a = im.split()
    return Image.merge("RGBA", (r.point(lut), g.point(lut), b.point(lut), a))


def with_glow(im, pad, radius, color, strength):
    canvas = Image.new("RGBA", (im.width + pad * 2, im.height + pad * 2))
    canvas.paste(im, (pad, pad))
    glow = Image.new("RGBA", canvas.size, color + (0,))
    glow.putalpha(canvas.getchannel("A").filter(ImageFilter.GaussianBlur(radius)).point(lambda a: a * strength))
    return Image.alpha_composite(glow, canvas)


def flatten(im, min_light=14):
    """Pré-mistura sobre o preto do fundo e deixa cada pixel 100% opaco ou 100% transparente.
    Usado só na chuva: cruzes que se mexem em todo quadro ficam mais baratas assim.
    Só fica opaco o pixel visivelmente mais claro que o preto: a franja quase preta do desfoque vira
    transparente, senão ela tapa o que passa atrás e aparece como borda preta."""
    flat = Image.new("RGBA", im.size, INK)
    flat.alpha_composite(im)
    light = flat.convert("RGB").split()
    brightest = ImageChops.lighter(ImageChops.lighter(light[0], light[1]), light[2])
    flat.putalpha(brightest.point(lambda v: 255 if v >= min_light else 0))
    return flat


def crosses():
    cross = chrome_cross(34)
    lit = with_glow(cross, 4, 2.2, (170, 190, 235), 0.55)
    dim = Image.new("RGBA", lit.size, (120, 120, 132, 0))
    dim.paste(cross, (4, 4))
    dim.putalpha(dim.getchannel("A").point(lambda a: a * 0.22))
    # sem flatten: a barra vira uma imagem só no app, então meia transparência custa pouco
    lit.save(os.path.join(ASSETS, "cross_lit.png"))
    dim.save(os.path.join(ASSETS, "cross_dim.png"))


def icon():
    size = 256
    bg = Image.new("RGBA", (size, size))
    ImageDraw.Draw(bg).rounded_rectangle((0, 0, size - 1, size - 1), radius=52, fill=INK)
    cross = with_glow(chrome_cross(196), 14, 7, (150, 200, 255), 0.7)
    bg.alpha_composite(cross, ((size - cross.width) // 2, (size - cross.height) // 2))
    bg.save(os.path.join(ASSETS, "icon.ico"), sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])


def lerp(c1, c2, t):
    return tuple(round(a + (b - a) * t) for a, b in zip(c1, c2))


TITLE_PALETTES = {  # arquivo: (branco, meio, cor forte) da onda
    "title_frames.png": ((246, 248, 255), (160, 214, 255), (46, 128, 255)),  # aba Vídeo: azul
    "title_frames_red.png": ((255, 246, 246), (255, 150, 160), (225, 24, 48)),  # aba GIFs: vermelho
}


def title(filename, palette):
    """Quadros empilhados na vertical: o texto com uma onda branco -> cor atravessando as letras."""
    font = ImageFont.truetype(FONT, 76)
    x0, y0, x1, y1 = font.getbbox("Nocturne")
    margin = 16
    w, h = x1 - x0 + margin * 2, y1 - y0 + margin * 2
    mask = Image.new("L", (w, h))
    ImageDraw.Draw(mask).text((margin - x0, margin - y0), "Nocturne", font=font, fill=255)
    glow_mask = mask.filter(ImageFilter.GaussianBlur(9)).point(lambda a: min(255, a * 1.4))

    white, ice, blue = palette
    wave = TITLE_FRAMES  # largura de uma onda em pixels: a onda anda 1 px por quadro e repete sem pulo
    tex = Image.new("RGB", (w + wave, h))
    px = tex.load()
    for y in range(h):
        bend = 0.9 * math.sin(2 * math.pi * y / (h * 0.85))  # curva a frente da onda: ela ondula na vertical
        for x in range(w + wave):
            v = 0.5 + 0.5 * math.sin(2 * math.pi * x / wave + bend)
            px[x, y] = lerp(white, ice, v / 0.5) if v < 0.5 else lerp(ice, blue, (v - 0.5) / 0.5)

    # transparente fora das letras e do halo: as cruzes do fundo passam por trás e aparecem entre as letras
    sheet = Image.new("RGBA", (w, h * TITLE_FRAMES))
    glow_alpha = glow_mask.point(lambda a: a * 0.6)
    for f in range(TITLE_FRAMES):
        off = round(wave * (1 - f / TITLE_FRAMES))
        colors = tex.crop((off, 0, off + w, h))
        glow = colors.point(lambda v: v * 0.55).convert("RGBA")
        glow.putalpha(glow_alpha)
        text = colors.convert("RGBA")
        text.putalpha(mask)
        sheet.paste(Image.alpha_composite(glow, text), (0, f * h))
    sheet.save(os.path.join(ASSETS, filename), optimize=True)


def sparkles():
    """Estágios lado a lado: do brilho quase invisível e pequeno até o máximo."""
    src = Image.open(os.path.join(SRC, "sparkle.png")).convert("RGBA")
    src = src.crop(src.getbbox())
    cell = 54
    sheet = Image.new("RGBA", (cell * SPARK_LEVELS, cell))
    for i in range(SPARK_LEVELS):
        t = (i + 1) / SPARK_LEVELS
        side = max(4, round(cell * (0.35 + 0.65 * t)))
        s = src.resize((side, side), Image.LANCZOS)
        r, g, b, a = s.split()
        tint = Image.merge("RGBA", (r.point(lambda v: v * 0.9), g.point(lambda v: v * 0.95), b, a))
        tint.putalpha(a.point(lambda v: min(255, v * 1.25 * t ** 1.3)))
        sheet.alpha_composite(tint, (i * cell + (cell - side) // 2, (cell - side) // 2))
    sheet.save(os.path.join(ASSETS, "sparkle_frames.png"))


RAIN_COLORS = [(214, 42, 42), (236, 79, 166), (24, 70, 200), (63, 169, 230), (240, 122, 26), (183, 155, 230),
               (245, 216, 28), (201, 201, 201), (142, 20, 48), (107, 212, 58), (192, 40, 138), (242, 179, 204)]


def rain():
    """Cruzes coloridas desfocadas para o fundo; as menores ficam mais borradas e apagadas (parecem mais longe)."""
    out = os.path.join(ASSETS, "rain")
    os.makedirs(out, exist_ok=True)
    depth = {92: (2.0, 0.42), 64: (3.0, 0.4), 44: (4.2, 0.36)}  # altura: (desfoque, opacidade)
    for i, color in enumerate(RAIN_COLORS):
        h = list(depth)[i % 3]
        blur, alpha = depth[h]
        cross = chrome_cross(h)
        r, _, _, a = cross.split()
        # o relevo cromado vira o "bordado" do patch: contorno mais escuro que o miolo
        tinted = Image.merge("RGB", [r.point(lambda v, c=c: round(c * (0.5 + 0.5 * v / 255))) for c in color])
        tinted.putalpha(a)
        pad = round(blur * 3)
        canvas = Image.new("RGBA", (tinted.width + pad * 2, tinted.height + pad * 2))
        canvas.paste(tinted, (pad, pad))
        canvas = canvas.filter(ImageFilter.GaussianBlur(blur))
        canvas.putalpha(canvas.getchannel("A").point(lambda v: v * alpha))
        # RAIN_SUB quadros empilhados, cada um 1/RAIN_SUB de pixel mais abaixo: a cruz lenta desliza
        # em vez de pular 1 px inteiro de cada vez (o Tk só desenha em pixels inteiros)
        w, h = canvas.width, canvas.height + 1
        sheet = Image.new("RGBA", (w, h * RAIN_SUB))
        for k in range(RAIN_SUB):
            shifted = canvas.transform((w, h), Image.AFFINE, (1, 0, 0, 0, 1, -k / RAIN_SUB), Image.BICUBIC)
            sheet.paste(flatten(shifted), (0, k * h))
        sheet.save(os.path.join(out, f"rain_{i:02}.png"))


def tab_frames():
    """Ornamento das abas. Para cada cor, quadros empilhados na vertical:
    TAB_FLAP (asas recolhem e abrem enquanto acendem) + TAB_SHINE (reflexo atravessa o cromo)
    + TAB_FADE (apaga até o fantasma cinza). O último quadro do reflexo é o estado aceso em repouso."""
    src = Image.open(os.path.join(SRC, "ornament.png")).convert("RGBA")
    src = src.crop(src.getbbox())
    ow = 170
    oh = round(src.height * ow / src.width)
    lit = src.resize((ow, oh), Image.LANCZOS)
    grey = lit.convert("LA").convert("RGBA")
    ghost = Image.merge("RGBA", (*grey.split()[:3], grey.getchannel("A").point(lambda a: a * 0.3)))
    pad = 12
    cw, ch = round(ow * 1.08) + pad * 2, oh + pad * 2

    def frame(scale, glow_color, bright, shine_x=None):
        w = max(2, round(ow * scale))
        base = Image.blend(ghost, lit, bright).resize((w, oh), Image.LANCZOS)
        if shine_x is not None:  # faixa de luz diagonal, só onde existe ornamento
            band = Image.new("L", (w, oh))
            ImageDraw.Draw(band).polygon([(shine_x, 0), (shine_x + 22, 0), (shine_x + 8, oh), (shine_x - 14, oh)],
                                         fill=255)
            band = ImageChops.multiply(band.filter(ImageFilter.GaussianBlur(5)), base.getchannel("A"))
            white = Image.new("RGBA", (w, oh), (255, 255, 255, 0))
            white.putalpha(band.point(lambda v: v * 0.85))
            base = Image.alpha_composite(base, white)
        cell = Image.new("RGBA", (cw, ch))
        x = (cw - w) // 2
        if bright > 0:
            g = Image.new("RGBA", (cw, ch), glow_color + (0,))
            halo = Image.new("L", (cw, ch))
            halo.paste(base.getchannel("A"), (x, pad))
            g.putalpha(halo.filter(ImageFilter.GaussianBlur(6)).point(lambda v: v * 0.75 * bright))
            cell = Image.alpha_composite(cell, g)
        cell.alpha_composite(base, (x, pad))
        return cell  # transparência de verdade: a chuva aparece através do halo e do fantasma

    def flap_scale(t):  # recolhe até 60%, abre além do normal (108%) e assenta
        if t < 0.35:
            return 1 - 0.4 * ease(t / 0.35)
        if t < 0.75:
            return 0.6 + 0.48 * ease((t - 0.35) / 0.4)
        return 1.08 - 0.08 * ease((t - 0.75) / 0.25)

    for name, color in (("tab_blue.png", (70, 140, 255)), ("tab_red.png", (235, 40, 70))):
        frames = []
        for i in range(TAB_FLAP):
            t = i / (TAB_FLAP - 1)
            frames.append(frame(flap_scale(t), color, ease(min(1, t * 1.3))))
        for i in range(TAB_SHINE):
            t = i / (TAB_SHINE - 1)
            # o último quadro deixa a faixa fora do ornamento: vira o estado aceso parado
            frames.append(frame(1, color, 1, -40 + t * (ow + 80)))
        for i in range(TAB_FADE):
            frames.append(frame(1, color, 1 - ease((i + 1) / TAB_FADE)))
        sheet = Image.new("RGBA", (cw, ch * len(frames)))
        for i, f in enumerate(frames):
            sheet.paste(f, (0, i * ch))
        sheet.save(os.path.join(ASSETS, name))


if __name__ == "__main__":
    tab_frames()
    rain()
    crosses()
    icon()
    for name, colors in TITLE_PALETTES.items():
        title(name, colors)
    sparkles()
    print("assets gerados")
