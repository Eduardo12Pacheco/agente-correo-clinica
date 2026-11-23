#!/usr/bin/env python
# ruff: noqa: E501 - SVG markup lines are intentionally long and generated verbatim.
"""Generate the project-native SVG hero and logo (D47, S73).

Pure Python string templates: no dependencies, no timestamps, no randomness.
Running the script twice writes byte-identical files, which the docs test and
the T23 acceptance command verify with ``git diff --exit-code``.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "docs" / "assets"

TOKENS = {
    "light": {
        "bg": "#F7F8FA",
        "surface": "#FFFFFF",
        "surface2": "#F1F3F6",
        "border": "#E3E6EB",
        "text": "#14181F",
        "muted": "#5B6472",
        "accent": "#0F766E",
        "accent_soft": "#E6F4F2",
    },
    "dark": {
        "bg": "#0E1116",
        "surface": "#151A21",
        "surface2": "#1B212A",
        "border": "#262D38",
        "text": "#E8EBF0",
        "muted": "#97A1B0",
        "accent": "#2DD4BF",
        "accent_soft": "#0F2E2B",
    },
}

CHIPS = ("Ingesta", "Seguridad", "Agente", "Aprobación")


def _leaf(cx: int, cy: int, size: int, fill: str) -> str:
    """A simple ceibo-leaf mark drawn as two symmetric arcs and a stem."""
    half = size / 2
    return (
        f'<g transform="translate({cx - half:.1f} {cy - half:.1f})">'
        f'<path d="M{half:.1f} 0 C{size * 0.18:.1f} {size * 0.12:.1f} '
        f"{size * 0.06:.1f} {size * 0.34:.1f} {size * 0.08:.1f} {size * 0.56:.1f} "
        f"C{size * 0.14:.1f} {size * 0.82:.1f} {size * 0.34:.1f} {size * 0.96:.1f} "
        f"{size * 0.5:.1f} {size} C{size * 0.5:.1f} {size * 0.66:.1f} "
        f"{size * 0.62:.1f} {size * 0.34:.1f} {size * 0.86:.1f} {size * 0.12:.1f} "
        f'C{size * 0.74:.1f} {size * 0.04:.1f} {size * 0.62:.1f} 0 {half:.1f} 0 Z" '
        f'fill="{fill}"/>'
        f'<path d="M{half:.1f} {size * 0.2:.1f} L{half:.1f} {size * 0.92:.1f}" '
        f'stroke="{fill}" stroke-width="{max(1.0, size * 0.045):.1f}" '
        f'stroke-linecap="round" opacity="0.55"/>'
        f"</g>"
    )


def _hero(theme: str) -> str:
    token = TOKENS[theme]
    chips: list[str] = []
    x = 384
    for index, label in enumerate(CHIPS):
        width = 118 + max(0, len(label) - 6) * 8
        chips.append(
            f'<g transform="translate({x} 238)">'
            f'<rect width="{width}" height="34" rx="17" fill="{token["surface2"]}" '
            f'stroke="{token["border"]}"/>'
            f'<circle cx="18" cy="17" r="4" fill="{token["accent"]}"/>'
            f'<text x="32" y="22" font-family="Inter, sans-serif" font-size="13" '
            f'font-weight="500" fill="{token["text"]}">{label}</text>'
            f'<text x="{width + 12}" y="22" font-family="JetBrains Mono, monospace" '
            f'font-size="11" fill="{token["muted"]}">{index + 1:02d}</text>'
            f"</g>"
        )
        x += width + 48
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="320" viewBox="0 0 1280 320" role="img" aria-labelledby="hero-title hero-desc" data-theme="{theme}">
  <title id="hero-title">agente-correo-clinica</title>
  <desc id="hero-desc">Agente de IA para el correo de Clínica Dental Ceibo: ingesta, seguridad, agente y aprobación.</desc>
  <rect width="1280" height="320" rx="16" fill="{token["bg"]}"/>
  <rect x="0.5" y="0.5" width="1279" height="319" rx="15.5" fill="none" stroke="{token["border"]}"/>
  <rect x="24" y="24" width="1232" height="272" rx="12" fill="{token["surface"]}" stroke="{token["border"]}"/>
  {_leaf(96, 88, 64, token["accent"])}
  <text x="176" y="72" font-family="Inter, sans-serif" font-size="12" font-weight="500" letter-spacing="2.4" fill="{token["muted"]}">CLÍNICA DENTAL CEIBO · RECEPCIÓN CORREO</text>
  <text x="176" y="118" font-family="Inter, sans-serif" font-size="44" font-weight="600" fill="{token["text"]}">agente-correo-clinica</text>
  <text x="176" y="154" font-family="Inter, sans-serif" font-size="18" font-weight="400" fill="{token["muted"]}">Correo entrante analizado, verificado y respondido con controles deterministas.</text>
  <g font-family="Inter, sans-serif">
    {"".join(chips)}
  </g>
  <g transform="translate(1100 58)">
    <rect width="96" height="28" rx="14" fill="{token["accent_soft"]}"/>
    <text x="48" y="19" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="11" fill="{token["accent"]}">v0.1.0</text>
  </g>
</svg>
'''


def _logo() -> str:
    token = TOKENS["light"]
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64" role="img" aria-label="Ceibo Dental">
  <title>Ceibo Dental</title>
  <rect width="64" height="64" rx="14" fill="{token["surface"]}" stroke="{token["border"]}"/>
  {_leaf(32, 32, 40, token["accent"])}
</svg>
'''


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    (ASSETS / "hero-light.svg").write_text(_hero("light"), encoding="utf-8")
    (ASSETS / "hero-dark.svg").write_text(_hero("dark"), encoding="utf-8")
    (ASSETS / "logo.svg").write_text(_logo(), encoding="utf-8")
    print("Wrote docs/assets/hero-light.svg, docs/assets/hero-dark.svg and docs/assets/logo.svg")


if __name__ == "__main__":
    main()
