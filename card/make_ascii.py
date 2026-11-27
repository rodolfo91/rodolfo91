#!/usr/bin/env python3
"""
(Opcional) Regera a arte ASCII a partir de uma foto — use se trocar a foto do perfil.

    pip install pillow
    python card/make_ascii.py foto.jpg

Gera card/ascii_dark.txt (pele clara = caracteres densos, para fundo escuro) e
card/ascii_light.txt (invertido, para fundo claro). Depois rode build_card.py.

Ajuste o recorte/elipses abaixo conforme a posição do rosto na foto
(coordenadas normalizadas 0..1 da imagem quadrada).
"""
import sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent

CFG = dict(
    x0=0.04, x1=0.74, y0=0.01, y1=0.97,   # recorte (esq, dir, topo, base)
    rows=38, cols=48,                      # tamanho da arte
    ramp=" .:-=+*#%@",                     # do mais claro ao mais denso
    eq_mix=0.65,                           # 0 = contraste linear, 1 = equalizado
    bg_l=125, bg_s=16,                     # fundo claro e pouco saturado vira espaço
    ellipses=[                             # máscara: cabeça + ombros (cx, cy, rx, ry, borda)
        (0.385, 0.40, 0.28, 0.42, 0.10),
        (0.40, 0.87, 0.32, 0.14, 0.15),
    ],
    seed=5,
)


def cells(img, c):
    W, H = img.size
    px = img.load()
    out = []
    for r in range(c["rows"]):
        for q in range(c["cols"]):
            ax = int((c["x0"] + q / c["cols"] * (c["x1"] - c["x0"])) * W)
            bx = int((c["x0"] + (q + 1) / c["cols"] * (c["x1"] - c["x0"])) * W)
            ay = int((c["y0"] + r / c["rows"] * (c["y1"] - c["y0"])) * H)
            by = int((c["y0"] + (r + 1) / c["rows"] * (c["y1"] - c["y0"])) * H)
            L = S = n = 0
            for y in range(ay, max(by, ay + 1)):
                for x in range(ax, max(bx, ax + 1)):
                    R, G, B = px[x, y][:3]
                    L += 0.299 * R + 0.587 * G + 0.114 * B
                    mx, mn = max(R, G, B), min(R, G, B)
                    S += (mx - mn) / mx if mx else 0
                    n += 1
            L, S = L / n, S / n * 100
            nx = c["x0"] + (q + 0.5) / c["cols"] * (c["x1"] - c["x0"])
            ny = c["y0"] + (r + 0.5) / c["rows"] * (c["y1"] - c["y0"])
            m = 0.0
            for cx, cy, rx, ry, f in c["ellipses"]:
                d = (((nx - cx) / rx) ** 2 + ((ny - cy) / ry) ** 2) ** 0.5
                m = max(m, 1.0 if d < 1 - f else (1 + f - d) / (2 * f) if d < 1 + f else 0.0)
            bg = (S <= c["bg_s"] and L >= c["bg_l"]) or L >= 235
            out.append((L, 0.0 if bg else m))
    return out


def render(data, c, invert):
    seed = c["seed"]

    def rnd():
        nonlocal seed
        seed = (seed * 16807) % 2147483647
        return seed / 2147483647

    inside = sorted(L for L, m in data if m > 0.5)
    lo, hi = inside[int(len(inside) * 0.02)], inside[int(len(inside) * 0.98)]
    ramp = c["ramp"]

    def rank(v):
        import bisect
        return bisect.bisect_left(inside, v) / len(inside)

    lines = []
    for r in range(c["rows"]):
        line = ""
        for q in range(c["cols"]):
            L, m = data[r * c["cols"] + q]
            if m <= 0 or rnd() > m:
                line += " "
                continue
            lin = min(1.0, max(0.0, (L - lo) / (hi - lo)))
            v = c["eq_mix"] * rank(L) + (1 - c["eq_mix"]) * lin
            if invert:
                v = 1 - v
            k = min(len(ramp) - 1, max(1, int(v * (len(ramp) - 1) + 0.5)))
            line += ramp[k]
        lines.append(line.rstrip())
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return "\n".join(lines) + "\n"


def main():
    if len(sys.argv) < 2:
        sys.exit("uso: python card/make_ascii.py <foto>")
    img = Image.open(sys.argv[1]).convert("RGB")
    side = min(img.size)  # recorte quadrado central, como o avatar do GitHub
    left, top = (img.width - side) // 2, (img.height - side) // 2
    img = img.crop((left, top, left + side, top + side)).resize((400, 400), Image.LANCZOS)
    data = cells(img, CFG)
    (HERE / "ascii_dark.txt").write_text(render(data, CFG, invert=False), encoding="utf-8")
    (HERE / "ascii_light.txt").write_text(render(data, CFG, invert=True), encoding="utf-8")
    print("OK -> card/ascii_dark.txt, card/ascii_light.txt")


if __name__ == "__main__":
    main()
