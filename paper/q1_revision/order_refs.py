"""Order bibitems by first citation in paper.tex (R2: references in order of appearance)."""
import re
tex = open("paper.tex").read()
items = re.split(r"(?=\\bibitem\{)", open("refs_unordered.tex").read().strip())
items = {re.match(r"\\bibitem\{([^}]+)\}", it).group(1): it.strip() for it in items if it.strip()}
order = []
for m in re.finditer(r"\\cite\{([^}]+)\}", tex):
    for k in m.group(1).split(","):
        k = k.strip()
        if k not in order: order.append(k)
missing = [k for k in order if k not in items]; unused = [k for k in items if k not in order]
open("refs.tex", "w").write("\n".join(items[k] for k in order if k in items) + "\n")
print("cited", len(order), "missing", missing, "unused", unused)
