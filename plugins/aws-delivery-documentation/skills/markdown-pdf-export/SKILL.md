---
name: markdown-pdf-export
description: This skill should be used when the user asks to "deliver a PDF", "export to PDF", "générer un PDF", "copie PDF", or needs a printable A4 PDF of a Markdown delivery document (mkdocs Material syntax with content tabs, tables, and code blocks).
---

# Markdown to PDF export

Render a Markdown document to an A4 PDF with `scripts/md-to-pdf.py`.

## Workflow

1. Install the dependencies in a virtual environment inside the working directory (never system-wide):

    ```bash
    python3 -m venv .pdfenv
    .pdfenv/bin/pip install -q markdown pymdown-extensions weasyprint pypdfium2
    ```

2. Render:

    ```bash
    .pdfenv/bin/python <skill-dir>/scripts/md-to-pdf.py guide.md guide.pdf --footer "<short title>"
    ```

    The front matter `title` becomes the heading and `description` the subtitle; `--subtitle` overrides it, for example to add a version or issue reference.

3. Check the result before delivering it. Render the pages to images and look at them, at least those with tables and code blocks:

    ```bash
    .pdfenv/bin/python -c "import pypdfium2 as p; d=p.PdfDocument('guide.pdf'); print(len(d)); [d[i].render(scale=1.3).to_pil().save(f'page-{i+1}.png') for i in range(len(d))]"
    ```

4. Deliver the PDF, then delete the virtual environment and the page images.

## Rules

- mkdocs content tabs (`=== "Label"`) are rendered one after the other with their label, since a PDF cannot switch tabs. Mention it in the hand-off.
- Fix layout problems in the Markdown source, then render again. Never edit the PDF.
- Keep the Markdown as the source of truth: deliver both files when the source changed.
