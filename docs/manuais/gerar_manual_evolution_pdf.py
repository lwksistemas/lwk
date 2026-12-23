"""Gera o PDF do manual de criação do servidor Evolution API."""
from __future__ import annotations

import html
import re
from pathlib import Path

from weasyprint import HTML

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "evolution-criar-servidor.md"
OUT = ROOT / "Manual-criar-servidor-evolution.pdf"
CAPA_SUB = "Funcionamento, motivo do servidor separado e passo a passo de criação."
CABECALHO = "Evolution API — servidor separado"
RODAPE = "Manual de infraestrutura"
MARCA = "LWK Sistemas"

CSS = """
@page {
  size: A4;
  margin: 22mm 16mm 20mm 16mm;
  @top-left {
    content: "__MARCA__";
    font-family: "Liberation Sans", sans-serif;
    font-size: 9pt;
    color: #0B1F3A;
  }
  @top-right {
    content: "__CABECALHO__";
    font-family: "Liberation Sans", sans-serif;
    font-size: 9pt;
    color: #5b6570;
  }
  @bottom-left {
    content: "__RODAPE__";
    font-family: "Liberation Sans", sans-serif;
    font-size: 8.5pt;
    color: #5b6570;
  }
  @bottom-right {
    content: counter(page) " de " counter(pages);
    font-family: "Liberation Sans", sans-serif;
    font-size: 8.5pt;
    color: #5b6570;
  }
}
@page:first {
  margin-top: 18mm;
  @top-left { content: none; }
  @top-right { content: none; }
}
html, body {
  font-family: "Liberation Sans", sans-serif;
  font-size: 10.5pt;
  line-height: 1.45;
  color: #1e2933;
}
.capa {
  border-top: 6px solid #0B1F3A;
  padding-top: 18px;
  margin-bottom: 22px;
}
.capa .marca {
  color: #0B1F3A;
  font-size: 11pt;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  font-weight: 700;
}
.capa h1 {
  font-size: 22pt;
  line-height: 1.2;
  color: #0B1F3A;
  margin: 10px 0 8px;
}
.capa .sub {
  font-size: 12pt;
  color: #334155;
  margin: 0 0 12px;
}
.meta {
  background: #f4f7fb;
  border-left: 4px solid #0B1F3A;
  padding: 10px 12px;
  margin: 12px 0 18px;
}
h2 {
  font-size: 14.5pt;
  color: #0B1F3A;
  margin: 20px 0 8px;
  padding-bottom: 4px;
  border-bottom: 1.5px solid #d5dde6;
  break-after: avoid;
}
h3 {
  font-size: 12pt;
  color: #16375c;
  margin: 14px 0 6px;
  break-after: avoid;
}
p { margin: 0 0 8px; }
ul, ol { margin: 0 0 10px 18px; padding: 0; }
li { margin: 0 0 4px; }
strong { font-weight: 700; }
code {
  font-family: "Liberation Mono", monospace;
  font-size: 9pt;
  background: #f1f5f9;
  padding: 0 2px;
}
pre {
  font-family: "Liberation Mono", monospace;
  font-size: 8.4pt;
  line-height: 1.35;
  background: #0f172a;
  color: #e2e8f0;
  padding: 10px 12px;
  white-space: pre-wrap;
  word-break: break-word;
  margin: 8px 0 12px;
}
table {
  width: 100%;
  border-collapse: collapse;
  margin: 8px 0 14px;
  font-size: 9pt;
}
tr, thead { break-inside: avoid; }
th, td {
  border: 1px solid #d5dde6;
  padding: 5px 7px;
  vertical-align: top;
  text-align: left;
}
th {
  background: #0B1F3A;
  color: #fff;
  font-weight: 700;
}
tr:nth-child(even) td { background: #f8fafc; }
a { color: #0B1F3A; text-decoration: none; }
"""


def inline(text: str) -> str:
    text = html.escape(text)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    return text


def parse_table(lines: list[str]) -> str:
    rows = []
    for line in lines:
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        rows.append(cells)
    if len(rows) >= 2 and all(re.fullmatch(r":?-{3,}:?", c.replace(" ", "")) for c in rows[1]):
        header, body = rows[0], rows[2:]
    else:
        header, body = rows[0], rows[1:]
    out = ["<table><thead><tr>"]
    out.extend(f"<th>{inline(c)}</th>" for c in header)
    out.append("</tr></thead><tbody>")
    for row in body:
        out.append("<tr>")
        out.extend(f"<td>{inline(c)}</td>" for c in row)
        out.append("</tr>")
    out.append("</tbody></table>")
    return "".join(out)


def md_to_html(md: str) -> str:
    lines = md.splitlines()
    parts: list[str] = []
    i = 0
    first_h1 = True
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        if line.startswith("```"):
            fence = []
            i += 1
            while i < len(lines) and not lines[i].startswith("```"):
                fence.append(lines[i])
                i += 1
            i += 1
            parts.append("<pre>" + html.escape("\n".join(fence)) + "</pre>")
            continue
        if line.startswith("|"):
            table = []
            while i < len(lines) and lines[i].startswith("|"):
                table.append(lines[i])
                i += 1
            parts.append(parse_table(table))
            continue
        if line.startswith("# "):
            title = inline(line[2:].strip())
            if first_h1:
                parts.append(
                    '<section class="capa">'
                    f'<div class="marca">{html.escape(MARCA)}</div>'
                    f"<h1>{title}</h1>"
                    f'<p class="sub">{html.escape(CAPA_SUB)}</p>'
                    "</section>"
                )
                first_h1 = False
            else:
                parts.append(f"<h1>{title}</h1>")
            i += 1
            continue
        if line.startswith("## "):
            parts.append(f"<h2>{inline(line[3:].strip())}</h2>")
            i += 1
            continue
        if line.startswith("### "):
            parts.append(f"<h3>{inline(line[4:].strip())}</h3>")
            i += 1
            continue
        if re.match(r"^\d+\.\s", line):
            items = []
            while i < len(lines) and re.match(r"^\d+\.\s", lines[i]):
                items.append(re.sub(r"^\d+\.\s+", "", lines[i]))
                i += 1
            parts.append("<ol>" + "".join(f"<li>{inline(item)}</li>" for item in items) + "</ol>")
            continue
        if line.startswith("- "):
            items = []
            while i < len(lines) and lines[i].startswith("- "):
                items.append(lines[i][2:])
                i += 1
            parts.append("<ul>" + "".join(f"<li>{inline(item)}</li>" for item in items) + "</ul>")
            continue
        para = [line]
        i += 1
        while i < len(lines) and lines[i].strip() and not lines[i].startswith(("#", "|", "-", "```")) and not re.match(r"^\d+\.\s", lines[i]):
            para.append(lines[i])
            i += 1
        text = " ".join(p.strip() for p in para)
        cls = ' class="meta"' if text.startswith("Este manual") or text.startswith("Público:") else ""
        parts.append(f"<p{cls}>{inline(text)}</p>")
    return (
        "<!doctype html><html lang='pt-BR'><head><meta charset='utf-8'>"
        f"<style>{CSS.replace('__CABECALHO__', CABECALHO).replace('__RODAPE__', RODAPE).replace('__MARCA__', MARCA)}</style></head><body>{''.join(parts)}</body></html>"
    )


def build(src: Path = SRC, out: Path = OUT) -> Path:
    texto = src.read_text(encoding="utf-8").replace(
        " A versão em PDF é [Manual-criar-servidor-evolution.pdf](Manual-criar-servidor-evolution.pdf).",
        "",
    )
    html_doc = md_to_html(texto)
    HTML(string=html_doc, base_url=str(ROOT)).write_pdf(out)
    return out


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "php-mysql":
        SRC = ROOT / "evolution-criar-servidor-php-mysql.md"
        OUT = ROOT / "Manual-criar-servidor-evolution-php-mysql.pdf"
        CAPA_SUB = "Sistema PHP com MySQL: funcionamento, servidor separado e passo a passo de criação."
        CABECALHO = "Evolution API — PHP e MySQL"
        RODAPE = "Manual de infraestrutura PHP/MySQL"
        MARCA = "Sistema PHP e MySQL"
        print(build(SRC, OUT))
    else:
        print(build())
