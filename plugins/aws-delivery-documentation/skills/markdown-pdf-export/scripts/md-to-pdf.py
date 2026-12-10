#!/usr/bin/env python3
"""Render a Markdown document (mkdocs Material flavour) to an A4 PDF.

Usage: md-to-pdf.py <input.md> [output.pdf] [--footer "text"] [--subtitle "text"]

Requires: pip install markdown pymdown-extensions weasyprint
The YAML front matter `title` and `description` become the document heading.
mkdocs content tabs (=== "Label") are rendered one after the other with their label,
since a PDF cannot switch tabs.
"""
import argparse
import html
import re
import sys

try:
    import markdown
    import weasyprint
except ImportError:
    sys.exit("Missing dependencies: pip install markdown pymdown-extensions weasyprint")

CSS = """
@page { size: A4; margin: 18mm 16mm;
  @bottom-center { content: "%(footer)s  |  page " counter(page) " / " counter(pages);
    font-size: 8pt; color: #666; font-family: "DejaVu Sans", sans-serif; } }
body { font-family: "DejaVu Sans", sans-serif; font-size: 9.5pt; line-height: 1.45; color: #1d1d1f; }
h1 { font-size: 20pt; color: #0b3d6e; margin: 0 0 2mm; }
.sub { color: #555; margin: 0 0 6mm; }
h2 { font-size: 14pt; color: #0b3d6e; border-bottom: 1.5px solid #0b3d6e; padding-bottom: 1mm;
  margin-top: 8mm; page-break-after: avoid; }
h3 { font-size: 11pt; color: #0b3d6e; page-break-after: avoid; }
table { border-collapse: collapse; width: 100%%; margin: 3mm 0; font-size: 8.5pt; page-break-inside: avoid; }
th, td { border: 1px solid #c8ccd2; padding: 1.5mm 2mm; text-align: left; vertical-align: top; }
th { background: #e8eef5; }
code { font-family: "DejaVu Sans Mono", monospace; font-size: 8.3pt; background: #f1f3f5; padding: 0 1px; }
pre { background: #f6f8fa; border: 1px solid #d8dde3; border-left: 3px solid #0b3d6e; padding: 2.5mm;
  white-space: pre-wrap; word-wrap: break-word; page-break-inside: avoid; }
pre code { background: none; padding: 0; }
blockquote { border-left: 3px solid #e0a800; background: #fff8e1; margin: 3mm 0; padding: 1.5mm 3mm; }
p.tab { font-weight: bold; color: #0b3d6e; margin: 4mm 0 1mm; font-size: 9pt; }
p.tab::before { content: "\\25B8  "; }
a { color: #0b5cad; text-decoration: none; }
"""


def split_front_matter(src):
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", src, re.S)
    if not m:
        return {}, src
    meta = {}
    for line in m.group(1).splitlines():
        kv = re.match(r"^(\w+):\s*(.*)$", line)
        if kv:
            meta[kv.group(1)] = kv.group(2).strip().strip('"')
    return meta, m.group(2)


def flatten_tabs(body):
    out, lines, i = [], body.split("\n"), 0
    while i < len(lines):
        m = re.match(r'^=== "(.*)"\s*$', lines[i])
        if not m:
            out.append(lines[i])
            i += 1
            continue
        out.append('\n<p class="tab">%s</p>\n' % html.escape(m.group(1)))
        i += 1
        while i < len(lines) and (lines[i].startswith("    ") or lines[i].strip() == ""):
            if lines[i].strip() == "" and i + 1 < len(lines) and not lines[i + 1].startswith("    "):
                break
            out.append(lines[i][4:])
            i += 1
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("output", nargs="?")
    ap.add_argument("--footer", default=None)
    ap.add_argument("--subtitle", default=None)
    a = ap.parse_args()
    out = a.output or re.sub(r"\.md$", "", a.input) + ".pdf"
    meta, body = split_front_matter(open(a.input, encoding="utf-8").read())
    title = meta.get("title", "")
    sub = a.subtitle or meta.get("description", "")
    footer = (a.footer or title).replace("\\", "\\\\").replace('"', '\\"')
    html_body = markdown.markdown(
        flatten_tabs(body),
        extensions=["tables", "fenced_code", "toc", "pymdownx.superfences", "sane_lists"],
    )
    doc = (
        '<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>%s</title><style>%s</style></head>'
        '<body><h1>%s</h1><p class="sub">%s</p>%s</body></html>'
        % (html.escape(title), CSS % {"footer": footer}, html.escape(title), html.escape(sub), html_body)
    )
    weasyprint.HTML(string=doc).write_pdf(out)
    print(out)


if __name__ == "__main__":
    main()
