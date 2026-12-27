from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "showcase" / "index.html"


class ShowcaseParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tags: list[str] = []
        self.links: list[tuple[str, dict[str, str | None]]] = []
        self.errors: list[str] = []
        self.title_seen = False
        self.lang_seen = False
        self.main_seen = False
        self.external_scripts = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag not in {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}:
            self.tags.append(tag)
        if tag == "html" and values.get("lang") == "pt-BR":
            self.lang_seen = True
        if tag == "title":
            self.title_seen = True
        if tag == "main":
            self.main_seen = True
        if tag == "a":
            self.links.append((values.get("href") or "", values))
        if tag == "script":
            self.external_scripts += 1
            self.errors.append("A vitrine deve permanecer sem JavaScript.")
        if tag in {"form", "input", "button", "iframe"}:
            self.errors.append(f"Elemento não permitido na vitrine pública: <{tag}>.")


def main() -> int:
    if not PAGE.is_file():
        print("ERRO: showcase/index.html não encontrado.")
        return 1

    source = PAGE.read_text(encoding="utf-8")
    parser = ShowcaseParser()
    parser.feed(source)
    parser.close()

    if not parser.lang_seen:
        parser.errors.append("O documento precisa declarar lang=pt-BR.")
    if not parser.title_seen or "<title>" not in source:
        parser.errors.append("Título HTML ausente.")
    if not parser.main_seen:
        parser.errors.append("Elemento main ausente.")
    if 'name="description"' not in source:
        parser.errors.append("Meta description ausente.")
    if "Content-Security-Policy" not in source:
        parser.errors.append("Política CSP via meta ausente.")
    if re.search(r"https?://(?:localhost|127\\.0\\.0\\.1)", source, re.I):
        parser.errors.append("Referência a endpoint local encontrada.")
    if re.search(r"(?:/api/v1|VITE_API_BASE_URL)", source, re.I):
        parser.errors.append("A vitrine não deve apontar para a API da aplicação.")
    if "DADOS ILUSTRATIVOS" not in source or "Não representa rentabilidade" not in source:
        parser.errors.append("A visualização precisa estar claramente identificada como ilustrativa.")

    for href, attrs in parser.links:
        if href.startswith(("https://", "mailto:", "#")):
            if href.startswith("https://") and attrs.get("target") == "_blank":
                rel = set((attrs.get("rel") or "").lower().split())
                if not {"noopener", "noreferrer"}.issubset(rel):
                    parser.errors.append(f"Link externo sem noopener/noreferrer: {href}")
            continue
        if href and not (ROOT / "showcase" / href).exists():
            parser.errors.append(f"Destino local não encontrado: {href}")

    if parser.errors:
        for error in parser.errors:
            print(f"ERRO: {error}")
        return 1

    print("OK: vitrine estática validada; sem scripts, formulários ou dependência da API.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
