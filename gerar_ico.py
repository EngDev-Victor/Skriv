"""Gera a logo do Skriv e converte para `assets/Skriv.ico`.

Se existir `assets/Skriv_logo.*` (PNG/JPG/WebP), usa essa imagem. Caso
contrário, desenha a marca vetorial definida em `assets/skriv-logo.svg`
diretamente com Pillow — sem depender de serviços externos.

Pillow é usado **apenas no build**; o app não depende dele em runtime.
Sem Pillow, o script apenas avisa e não quebra a geração do instalador.
"""

from __future__ import annotations

import sys
from pathlib import Path

EXTENSOES = {".png", ".jpg", ".jpeg", ".webp"}
TAMANHOS = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]


def desenhar_logo():
    """Desenha a marca em 1024px com anti-aliasing por supersampling."""
    from PIL import Image, ImageDraw

    imagem = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
    d = ImageDraw.Draw(imagem)

    d.rounded_rectangle((0, 0, 1023, 1023), radius=220, fill="#262624")
    d.rounded_rectangle((300, 230, 724, 794), radius=70, fill="#FAF9F5")

    # Onda sonora sobre a folha: laterais escuras, centro âmbar.
    d.rounded_rectangle((382, 390, 428, 570), radius=23, fill="#262624")
    d.rounded_rectangle((489, 330, 535, 630), radius=23, fill="#E0A458")
    d.rounded_rectangle((596, 370, 642, 590), radius=23, fill="#262624")

    # Linhas de texto discretas.
    d.rounded_rectangle((360, 690, 664, 714), radius=12, fill="#D8D4C8")
    d.rounded_rectangle((360, 736, 580, 760), radius=12, fill="#E6E2D8")

    return imagem.resize((256, 256), Image.LANCZOS)


def main() -> int:
    try:
        from PIL import Image
    except ImportError:
        print("Pillow não encontrado. Para gerar o ícone: pip install pillow")
        return 0

    if len(sys.argv) > 1:
        origem = Path(sys.argv[1])
    else:
        origem = next(
            (p for p in Path("assets").glob("Skriv_logo.*") if p.suffix.lower() in EXTENSOES),
            None,
        )

    if origem is not None and origem.exists():
        imagem = Image.open(origem).convert("RGBA")
        lado = min(imagem.size)
        esquerda = (imagem.width - lado) // 2
        superior = (imagem.height - lado) // 2
        imagem = imagem.crop((esquerda, superior, esquerda + lado, superior + lado))
        imagem = imagem.resize((256, 256), Image.LANCZOS)
        print(f"Usando imagem: {origem}")
    else:
        imagem = desenhar_logo()
        print("Usando logo vetorial embutida (assets/skriv-logo.svg).")

    destino_png = Path("assets") / "Skriv_logo.png"
    destino_ico = Path("assets") / "Skriv.ico"
    destino_png.parent.mkdir(parents=True, exist_ok=True)

    imagem.save(destino_png)
    imagem.save(destino_ico, format="ICO", sizes=TAMANHOS)
    print(f"PNG: {destino_png}")
    print(f"Ícone: {destino_ico}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
