from __future__ import annotations

import urllib.request
from pathlib import Path

FONTS_DIR = Path(__file__).resolve().parent.parent / "src" / "realui" / "static" / "fonts"

# Sources officielles Fontsource / jsDelivr (polices Variable WOFF2 sous licence SIL OFL)
FONT_SOURCES: dict[str, list[str]] = {
    "Inter-Variable.woff2": [
        "https://cdn.jsdelivr.net/fontsource/fonts/inter:vf@latest/latin-wght-normal.woff2",
        "https://cdn.jsdelivr.net/npm/@fontsource-variable/inter/files/inter-latin-wght-normal.woff2",
    ],
    "RobotoFlex-Variable.woff2": [
        "https://cdn.jsdelivr.net/fontsource/fonts/roboto-flex:vf@latest/latin-wght-normal.woff2",
        "https://cdn.jsdelivr.net/npm/@fontsource-variable/roboto-flex/files/roboto-flex-latin-wght-normal.woff2",
    ],
    "CascadiaMono-Variable.woff2": [
        "https://cdn.jsdelivr.net/fontsource/fonts/cascadia-mono:vf@latest/latin-wght-normal.woff2",
        "https://cdn.jsdelivr.net/npm/@fontsource/cascadia-mono/files/cascadia-mono-latin-400-normal.woff2",
    ],
}

LICENSES_TEXT = """Real UI — Polices embarquées localement
========================================

Les fichiers .woff2 présents dans ce dossier sont redistribués sous licence
SIL Open Font License 1.1 (OFL-1.1), libre pour tout usage open-source et commercial :

- Inter (Rasmus Andersson) — SIL OFL 1.1
- Roboto Flex (Google / Font Bureau) — SIL OFL 1.1
- Cascadia Mono (Microsoft) — SIL OFL 1.1
"""


def download_all() -> None:
    """Télécharge les 3 polices stars en .woff2 dans src/realui/static/fonts/."""
    FONTS_DIR.mkdir(parents=True, exist_ok=True)
    (FONTS_DIR / "LICENSES.txt").write_text(LICENSES_TEXT, encoding="utf-8")

    for filename, urls in FONT_SOURCES.items():
        dest = FONTS_DIR / filename
        downloaded = False
        for url in urls:
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "RealUI-FontFetcher/1.0"})
                with urllib.request.urlopen(req, timeout=20) as resp:
                    data = resp.read()
                dest.write_bytes(data)
                kb = len(data) / 1024
                print(f"[OK] {filename} ({kb:.1f} Ko)")
                downloaded = True
                break
            except Exception as err:
                print(f"[Info] Essai suivant pour {filename} ({err})")
        if not downloaded:
            print(f"[Attention] Impossible de télécharger {filename}. Real UI utilisera le repli système.")


if __name__ == "__main__":
    download_all()