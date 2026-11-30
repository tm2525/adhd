"""Assemble index.html (the design proposal) from the three plan SVGs."""
import re, pathlib
here = pathlib.Path(__file__).parent
def svg(name):
    s = (here / f"{name}.svg").read_text()
    s = re.sub(r'<svg ([^>]*?)width="\d+" height="\d+"', r'<svg \1class="plan" role="img" aria-label="' + name + ' floor plan"', s, count=1)
    return s
tpl = (here / "page_template.html").read_text()
for n in ("ground", "first", "second"):
    tpl = tpl.replace("{{%s}}" % n, svg(n))
(here / "index.html").write_text(tpl)
print("wrote index.html", len(tpl) // 1024, "KB")
