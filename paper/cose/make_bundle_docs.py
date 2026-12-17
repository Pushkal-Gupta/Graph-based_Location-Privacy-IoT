"""Cover letter, title page, highlights, declaration and one Word file per figure, written to build/.
Usage: python make_bundle_docs.py"""
import os
from docx import Document
from docx.shared import Pt, Cm, RGBColor, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH as A
from docx.oxml.ns import qn

HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, "build"); os.makedirs(OUT, exist_ok=True)
TITLE = "Certified near-optimal location obfuscation on road networks under a posterior disclosure cap"
SCHOOL = "School of Computer Science and Engineering, Vellore Institute of Technology, Vellore 632014, Tamil Nadu, India"


def new(title):
    d = Document(); s = d.sections[0]
    s.page_width, s.page_height = Cm(21.0), Cm(29.7)
    s.left_margin = s.right_margin = s.top_margin = s.bottom_margin = Cm(2.54)
    f = d.styles["Normal"]; f.font.name, f.font.size = "Times New Roman", Pt(11)
    f.element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
    f.paragraph_format.space_after, f.paragraph_format.line_spacing = Pt(6), 1.08
    c = d.core_properties; c.title, c.author, c.last_modified_by, c.comments = title, "Pushkal Gupta; Syamasudha Veeragandham", "Pushkal Gupta", ""
    return d


def p(d, text="", align=None, lead=None, after=None, size=None, italic=False):
    x = d.add_paragraph()
    if align is not None: x.alignment = align
    if lead: x.add_run(lead + " ").bold = True
    r = x.add_run(text); r.italic = italic
    if size: r.font.size = Pt(size)
    if after is not None: x.paragraph_format.space_after = Pt(after)
    return x


def head(d, text, size=13):
    x = d.add_paragraph(); r = x.add_run(text); r.bold = True; r.font.size = Pt(size); r.font.color.rgb = RGBColor(0x1F, 0x38, 0x64)
    x.paragraph_format.space_before, x.paragraph_format.space_after = Pt(8), Pt(6)


J = A.JUSTIFY
d = new("Cover letter")
p(d, "18 December 2026", A.RIGHT, after=12)
for i, t in enumerate(("The Editor-in-Chief", "Computers & Security", "Elsevier")): p(d, t, after=0 if i < 2 else 12)
p(d, f"Submission of the manuscript “{TITLE}”", lead="Subject:", after=12)
p(d, "Dear Editor,")
for t in (
    f"We are writing to submit our manuscript, “{TITLE}”, for consideration as a research article in Computers & Security.",
    "Vehicles and phones report where they are, and these reports are often blurred before they are released. We wanted to answer two questions that an operator who does this would ask. How much does one blurred report still give away? And how much accuracy must be given up to limit that?",
    "What we found first was a problem with the usual answer. The standard approach looks for the mechanism that keeps an adversary’s average error as large as possible. We prove that, when error and distortion are both measured along the roads, this goal is always met by a mechanism that publishes the exact location with constant probability. In our Porto example it does so in about four out of five reports.",
    "We therefore limit what each report may disclose: after any report, nobody can place the user within a chosen radius with more than a chosen probability. We show when such a limit can be met, and we compute the mechanism that meets it with the least distortion. On road networks of Beijing, Porto and New York with up to 11,227 intersections, the result is certified to be within 0.49% of the best possible. At the same distortion, 50–67% of the reports of three established mechanisms disclose more than twice the limit. An online version extends the protection to the reports of a trip, against a stated class of adversaries.",
    "We also wanted to be clear about where the protection stops. It weakens when the population changes, it does not cover an adversary who uses later reports, and it makes detailed traffic statistics less accurate. The paper measures each of these effects.",
    "We believe these results are useful to readers of Computers & Security who design, operate or assess systems that release location data, because they give a privacy statement that can be checked for every report together with its cost. The datasets are public, and our code and result files are openly available.",
    "The manuscript is original, has not been published elsewhere and is not under consideration by another journal. Both authors have read and approved the submission, and we have no competing interests to declare.",
    "Thank you for your time and for considering our work. We look forward to hearing from you."): p(d, t, J)
p(d, "Yours sincerely,", after=12)
for t in ("Syamasudha Veeragandham (Corresponding author)", "On behalf of both authors", "School of Computer Science and Engineering", "Vellore Institute of Technology, Vellore 632014, Tamil Nadu, India", "syamasudha.v@vit.ac.in"): p(d, t, after=0)
d.save(os.path.join(OUT, "01_Cover_letter.docx"))

d = new("Title page")
x = p(d, after=8, align=A.CENTER); r = x.add_run(TITLE); r.bold = True; r.font.size = Pt(15)
x = p(d, align=A.CENTER, after=3)
for t, s in (("Pushkal Gupta", "1"), (", Syamasudha Veeragandham", "1,*")): x.add_run(t); x.add_run(s).font.superscript = True
x = p(d, align=A.CENTER, after=3); x.add_run("1").font.superscript = True; r = x.add_run(" " + SCHOOL); r.italic = True; r.font.size = Pt(9.5)
for t in ("* Corresponding author: Syamasudha Veeragandham, syamasudha.v@vit.ac.in", "E-mail address: pushkal.gupta2023@vitstudent.ac.in (P. Gupta)", "ORCID: 0009-0004-7032-6847 (P. Gupta)"): p(d, t, A.CENTER, size=9.5, italic=True, after=3)
p(d, "", after=4)
for l, t in (("Journal:", "Computers & Security"), ("Article type:", "Research article"),
    ("Keywords:", "location privacy; road networks; posterior disclosure; optimal obfuscation; linear programming; Bayesian adversary; trajectory privacy"),
    ("Acknowledgements.", "The authors thank Microsoft Research Asia for the GeoLife and T-Drive datasets, the organisers of the ECML/PKDD 2015 taxi challenge for the Porto trips, Yang et al. for the Foursquare check-ins, and the OpenStreetMap contributors."),
    ("Funding.", "This research did not receive any specific grant from funding agencies in the public, commercial, or not-for-profit sectors."),
    ("Declaration of competing interest.", "The authors declare no known competing financial interests or personal relationships that could have appeared to influence the work reported in this paper."),
    ("Ethics statement.", "This study is a secondary analysis of publicly released, de-identified mobility datasets and of OpenStreetMap road networks. No human participants were recruited, no data were collected by the authors, and no attempt was made to identify any individual."),
    ("Data availability.", "The mobility datasets are publicly available from their providers and the road networks from OpenStreetMap. All code and result files are available at https://github.com/Pushkal-Gupta/Graph-based_Location-Privacy-IoT."),
    ("CRediT authorship contribution statement.", "Pushkal Gupta: Conceptualization, Methodology, Software, Validation, Formal analysis, Investigation, Data curation, Writing – original draft, Writing – review & editing, Visualization. Syamasudha Veeragandham: Supervision, Writing – review & editing.")): p(d, t, lead=l)
d.save(os.path.join(OUT, "03_Title_page.docx"))

d = new("Highlights"); head(d, "Highlights")
for t in ("Maximising average adversary error can favour publishing the true location",
          "A posterior disclosure cap limits what any single location report reveals",
          "Least-distortion mechanism certified within 0.49% of optimal on city graphs",
          "At equal distortion, 50–67% of baseline reports exceed twice the cap",
          "An online version limits what filtering adversaries learn along a trip"):
    assert len(t) <= 85, t
    d.add_paragraph(t, style="List Bullet")
d.save(os.path.join(OUT, "04_Highlights.docx"))

d = new("Declaration of interests"); head(d, "Declaration of interests")
p(d, TITLE, lead="Manuscript:")
p(d, "☒ The authors declare that they have no known competing financial interests or personal relationships that could have appeared to influence the work reported in this paper.", J)
p(d, "☐ The authors declare the following financial interests/personal relationships which may be considered as potential competing interests:", J, after=14)
p(d, "Pushkal Gupta", after=0); p(d, "Syamasudha Veeragandham (Corresponding author)")
d.save(os.path.join(OUT, "07_Declaration_of_competing_interest.docx"))

for i in range(1, 6):
    d = new(f"Figure {i}")
    x = p(d, align=A.CENTER); x.add_run().add_picture(os.path.join(HERE, "figures", f"Figure_{i}.png"), width=Inches(6.27))
    p(d, f"Figure {i}", A.CENTER)
    d.save(os.path.join(OUT, f"Figure_{i}.docx"))
