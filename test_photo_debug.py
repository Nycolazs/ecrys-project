#!/usr/bin/env python3
"""Debug the photo gallery fix in detail."""

from pathlib import Path
from docx import Document
from PIL import Image
import tempfile
import sys

# Add project to path
sys.path.insert(0, str(Path(__file__).parent))

from app.services.doc_generator import DocGenerator
from app.services.image_replacer import ImageReplacer
from app.services.pdf_exporter import PdfExporter
from app.services.template_repository import TemplateRepository

_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
def _w(tag: str) -> str:
    return f"{{{_W_NS}}}{tag}"

a_blip = "{http://schemas.openxmlformats.org/drawingml/2006/main}blip"

# Setup
template_path = Path("/Users/nycolazs/Downloads/Ecrys project/editado.docx")
output_dir = Path("/tmp/ecrys_test")
output_dir.mkdir(exist_ok=True)

# Create test images
temp_images = []
for i in range(3):
    img = Image.new('RGB', (800, 600), color=(100 + i * 30, 120, 150))
    img_path = output_dir / f"test_photo_{i+1}.jpg"
    img.save(img_path)
    temp_images.append(img_path)
    print(f"✓ Created test image: {img_path}")

# Test photo records  
photo_records = [
    {"photo_path": str(temp_images[0]), "description": "First test photo"},
    {"photo_path": str(temp_images[1]), "description": "Second test photo"},
    {"photo_path": str(temp_images[2]), "description": "Third test photo"},
    {"photo_path": str(temp_images[0]), "description": "Fourth test photo"},
]

print(f"\n✓ Created {len(photo_records)} photo records")

# Create generator
repo = TemplateRepository(template_path.parent)
image_replacer = ImageReplacer()
pdf_exporter = PdfExporter()
generator = DocGenerator(repo, image_replacer, pdf_exporter)

# Load document and BEFORE APPLY
doc_before = Document(template_path)
body_before = list(doc_before.element.body)
table_count_before = 0
photo_gallery_idx_before = -1
for idx, elem in enumerate(body_before):
    if elem.tag == _w("tbl"):
        table_count_before += 1
        text = "".join(t.text or "" for t in elem.iter(_w("t"))).strip()
        blips = list(elem.iter(a_blip))
        print(f"  Table {table_count_before} (body index {idx}): {len(blips)} blips, text: {text[:50]}")
        if len(blips) >= 6:
            photo_gallery_idx_before = table_count_before
            print(f"    ^ This is the photo gallery table (table #{table_count_before})")

print(f"Before: {table_count_before} total tables, photo gallery at table #{photo_gallery_idx_before}")

# Load fresh and apply
doc = Document(template_path)
try:
    generator._apply_photo_records_gallery(doc, photo_records)
    print(f"✓ Applied photo records")
    
    # Check AFTER apply but BEFORE save
    body_after = list(doc.element.body)
    
    # Find the REGISTRO heading (the last one, not TOC) and count following tables
    registro_idx = None
    for idx in range(len(body_after) - 1, -1, -1):
        elem = body_after[idx]
        text = "".join(t.text or "" for t in elem.iter(_w("t"))).strip()
        if "REGISTRO FOTOGR" in text.upper():
            registro_idx = idx
            break
    
    if registro_idx is not None:
        print(f"Found REGISTRO FOTOGRÁFICO at body index {registro_idx}")
        # Now look for the next table
        for idx2 in range(registro_idx + 1, min(registro_idx + 10, len(body_after))):
            next_elem = body_after[idx2]
            tag = next_elem.tag.split('}')[-1] if '}' in next_elem.tag else next_elem.tag
            print(f"  [{idx2}] {tag}")
            if tag == "tbl":
                blips = list(next_elem.iter(a_blip))
                rows = list(next_elem.iter(_w("tr")))
                print(f"    Found table: {len(blips)} blips, {len(rows)} rows")
                break
    else:
        print("REGISTRO heading not found!")
    
    # Save
    output_docx = output_dir / "test_debug_output.docx"
    doc.save(output_docx)
    print(f"✓ Saved to: {output_docx}")
    
    # Verify on reloaded document
    doc_verify = Document(output_docx)
    body_verify = list(doc_verify.element.body)
    
    print(f"\nReloaded document analysis:")
    table_count_verify = 0
    for idx, elem in enumerate(body_verify):
        if elem.tag == _w("tbl"):
            table_count_verify += 1
            blips = list(elem.iter(a_blip))
            rows = list(elem.iter(_w("tr")))
            text = "".join(t.text or "" for t in elem.iter(_w("t"))).strip()[:50]
            print(f"  Table {table_count_verify} (body[{idx}]): {len(blips)} blips, {len(rows)} rows, text: {text}")
    
    print(f"Total tables after reload: {table_count_verify}")
    
except Exception as e:
    print(f"\n✗ Error: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)
