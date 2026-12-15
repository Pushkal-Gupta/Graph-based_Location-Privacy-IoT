"""Build Word versions of the manuscript from paper.tex with pandoc.
Usage: python make_docx.py <out.docx> [--lineno]
Citations are numbered in the order of refs.tex (as in the PDF); figures
are rasterised to PNG because Word cannot embed PDF figures."""
import re, os, sys, shutil, subprocess, tempfile

SRC = os.path.dirname(os.path.abspath(__file__))
out = os.path.abspath(sys.argv[1]); lineno = "--lineno" in sys.argv
tmp = tempfile.mkdtemp()
for f in os.listdir(SRC):
    if f.endswith(".tex"): shutil.copy(os.path.join(SRC, f), tmp)
os.makedirs(os.path.join(tmp, "figures"))
for fig in os.listdir(os.path.join(SRC, "figures")):
    if fig.endswith(".pdf"):
        subprocess.run(["pdftoppm", "-png", "-r", "300", "-singlefile", os.path.join(SRC, "figures", fig),
                        os.path.join(tmp, "figures", fig[:-4])], check=True)

refs = open(os.path.join(SRC, "refs.tex")).read()
items = re.findall(r"\\bibitem\{([^}]+)\}\s*(.*?)(?=\\bibitem\{|\Z)", refs, re.S)
num = {k: i + 1 for i, (k, _) in enumerate(items)}

def cite(m):
    ns = sorted(num[k.strip()] for k in m.group(1).split(","))
    parts, i = [], 0
    while i < len(ns):
        j = i
        while j + 1 < len(ns) and ns[j + 1] == ns[j] + 1: j += 1
        parts.append(f"{ns[i]}--{ns[j]}" if j - i >= 2 else ", ".join(str(n) for n in ns[i:j + 1]))
        i = j + 1
    return "[" + ", ".join(parts) + "]"

s = open(os.path.join(tmp, "paper.tex")).read()
s = re.sub(r"~?\\cite\{([^}]+)\}", lambda m: "~" + cite(m), s)
s = re.sub(r"\\includegraphics\[([^]]*)\]\{([^}/.]+)\}", lambda m: r"\includegraphics[" + m.group(1) + "]{figures/" + m.group(2) + ".png}", s)

# front matter -> plain paragraphs
fm = s[s.index(r"\begin{frontmatter}"):s.index(r"\end{frontmatter}") + len(r"\end{frontmatter}")]
title = re.search(r"\\title\{(.*?)\}\n", fm).group(1)
abstract = re.search(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", fm, re.S).group(1).strip()
kw = re.search(r"\\begin\{keyword\}(.*?)\\end\{keyword\}", fm, re.S).group(1).strip().replace(r"\sep", ";")
front = (r"\begin{center}{\Large\textbf{" + title + r"}}\end{center}" + "\n\n"
         r"\begin{center}Pushkal Gupta\textsuperscript{a}, Syamasudha Veeragandham\textsuperscript{a,*}\end{center}" + "\n\n"
         r"\begin{center}\textsuperscript{a}School of Computer Science and Engineering, Vellore Institute of Technology, Vellore, 632014, Tamil Nadu, India\end{center}" + "\n\n"
         r"\begin{center}Email: pushkal.gupta2023@vitstudent.ac.in (Pushkal Gupta), syamasudha.v@vit.ac.in (Syamasudha Veeragandham)\end{center}" + "\n\n"
         r"\begin{center}\textsuperscript{*}Corresponding author: Syamasudha Veeragandham\end{center}" + "\n\n"
         r"\section*{Abstract}" + "\n" + abstract + "\n\n" + r"\noindent\textbf{Keywords:} " + kw + "\n\n")
s = s.replace(fm, front)

bib = r"\section*{References}" + "\n" + "\n\n".join(f"[{i + 1}] " + t.strip() for i, (_, t) in enumerate(items))
s = re.sub(r"\\begin\{thebibliography\}\{99\}.*?\\end\{thebibliography\}", lambda m: bib, s, flags=re.S)
open(os.path.join(tmp, "paper.tex"), "w").write(s)

subprocess.run(["pandoc", "paper.tex", "-f", "latex", "-t", "docx", "-o", out, "--resource-path=.:figures"],
               cwd=tmp, check=True, stderr=subprocess.DEVNULL)

if lineno:
    import docx
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement
    d = docx.Document(out)
    for sec in d.sections:
        ln = OxmlElement("w:lnNumType")
        ln.set(qn("w:countBy"), "1"); ln.set(qn("w:restart"), "continuous"); ln.set(qn("w:distance"), "360")
        sec._sectPr.append(ln)
    d.save(out)
shutil.rmtree(tmp)
print("wrote", out)
