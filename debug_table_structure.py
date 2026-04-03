#!/usr/bin/env python3
"""Debug the photo gallery table structure."""

from pathlib import Path
from docx import Document
import sys

template_path = Path("/Users/nycolazs/Downloads/Ecrys project/editado.docx")

_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
def _w(tag: str) -> str:
    return f"{{{_W_NS}}}{tag}"

a_blip = "{http://schemas.openxmlformats.org/drawingml/2006/main}blip"

doc = Document(template_path)
body = list(doc.element.body)

# Find the table
for idx, elem in enumerate(body):
    text = "".join(t.text or "" for t in elem.iter(_w("t"))).strip()
    if "REGISTRO FOTOGR" in text.upper():
        print(f"\n[{idx}] Found REGISTRO FOTOGRAFICO heading")
        
        # Show next 5 elements
        for i in range(1, 6):
            next_elem = body[idx + i]
            tag_name = next_elem.tag.split('}')[-1]
            if tag_name == "tbl":
                print(f"[{idx+i}] TABLE found")
                
                # Show table structure
                table = next_elem
                rows = list(table.iter(_w("tr")))
                print(f"  Rows: {len(rows)}")
                
                # Count cells and images in each row
                for row_idx, row in enumerate(rows):
                    cells = list(row.iter(_w("tc")))
                    row_blips = len(list(row.iter(a_blip)))
                    print(f"    Row {row_idx}: {len(cells)} cells, {row_blips} images")
                    
                    # Show first cell content
                    if cells:
                        for para in cells[0].iter(_w("p")):
                            para_text = "".join(t.text or "" for t in para.iter(_w("t"))).strip()
                            if para_text:
                                print(f"      Cell 0 text: {para_text[:50]}")
                break
            else:
                print(f"[{idx+i}] {tag_name}")
