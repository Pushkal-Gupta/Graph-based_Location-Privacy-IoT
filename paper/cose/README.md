# Computers & Security manuscript (Word)

| File | Purpose |
|---|---|
| `content.tex` | Text of the manuscript |
| `refs.bib` | References |
| `make_tables.py` | Tables of the manuscript and Tables S11–S13, from `evaluation/q1/results/` |
| `make_figures.py` | Figures 1–5 (Figure 1 needs the stored Porto mechanism and distance matrix in `evaluation/q1/`) |
| `make_supplement.py` | Text and CSV files of Supplementary material S1 |
| `build_docx.py` | Word manuscript (`--supp`: supplement) from `template.docx` |
| `make_bundle_docs.py` | Cover letter, title page, highlights, declaration, figure files |
| `export_pdf.sh` | PDF export through Microsoft Word |

Needs `python-docx`, `latex2mathml`, `lxml` and Microsoft Word (for its equation style sheet and the PDF export).

```bash
python make_tables.py && python make_figures.py && python make_supplement.py
python build_docx.py && python build_docx.py --supp && python make_bundle_docs.py
./export_pdf.sh build/*.docx
```
