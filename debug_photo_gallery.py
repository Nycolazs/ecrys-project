#!/usr/bin/env python3
"""Debug script to inspect the photo gallery template structure."""

from pathlib import Path
from docx import Document
import re

template_path = Path("/Users/nycolazs/Downloads/Ecrys project/editado.docx")
doc = Document(template_path)

_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
def _w(tag: str) -> str:
    return f"{{{_W_NS}}}{tag}"

a_blip = "{http://schemas.openxmlformats.org/drawingml/2006/main}blip"

body_children = list(doc.element.body)

# Find all instances of "REGISTRO"
instances = []
for idx, elem in enumerate(body_children):
    if elem.tag != _w("p"):
        continue
    text = "".join(t.text or "" for t in elem.iter(_w("t"))).strip()
    if re.search(r"REGISTRO", text, flags=re.IGNORECASE):
        has_blips = len(list(elem.iter(a_blip))) > 0
        marker = " <-- BLIP" if has_blips else ""
        print(f"[{idx:3d}] {text[:100]}{marker}")
        instances.append(idx)

print(f"\nFound {len(instances)} instances of 'REGISTRO'")
print(f"Will use the LAST meaningful one (not TOC)")

# Skip the first one if it looks like a table of contents
start_idx = instances[-1] if len(instances) > 1 else (instances[0] if instances else None)
print(f"\nUsing start_idx = {start_idx}")

if start_idx:
    print(f"\n=== Photo Gallery Section starting at index {start_idx} ===\n")
    print("Detailed structure of paragraphs and tables:")
    for idx in range(start_idx, min(start_idx + 10, len(body_children))):
        elem = body_children[idx]
        tag_name = elem.tag.split('}')[-1] if '}' in elem.tag else elem.tag
        
        if tag_name == "p":
            text = "".join(t.text or "" for t in elem.iter(_w("t"))).strip()
            has_blips = len(list(elem.iter(a_blip))) > 0
            marker = " <-- HAS BLIP" if has_blips else ""
            print(f"[{idx:3d}] P: {text[:100]}{marker}")
        elif tag_name == "tbl":
            # Count images in the table
            blips = list(elem.iter(a_blip))
            print(f"[{idx:3d}] TBL: {len(blips)} images")
            # Show rows
            for row_idx, row in enumerate(elem.iter(_w("tr"))):
                cells = list(row.iter(_w("tc")))
                print(f"         Row {row_idx}: {len(cells)} cells")
                for cell_idx, cell in enumerate(cells):
                    cell_text = "".join(t.text or "" for t in cell.iter(_w("t"))).strip()
                    cell_blips = len(list(cell.iter(a_blip)))
                    if cell_text or cell_blips:
                        print(f"           Cell {cell_idx}: blips={cell_blips}, text={cell_text[:50]}")
        else:
            print(f"[{idx:3d}] {tag_name}")
