#!/usr/bin/env python3
"""Test if multiple replace_body_image_for_blip calls can be saved."""

from pathlib import Path
from docx import Document
from PIL import Image
import sys

sys.path.insert(0, str(Path(__file__).parent))

from app.services.image_replacer import ImageReplacer

_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
def _w(tag: str) -> str:
    return f"{{{_W_NS}}}{tag}"

a_blip = "{http://schemas.openxmlformats.org/drawingml/2006/main}blip"

# Create test images
test_dir = Path("/tmp/ecrys_test")
test_dir.mkdir(exist_ok=True)
test_imgs = []
for i in range(3):
    img = Image.new('RGB', (800, 600), color=(100 + i * 30, 120, 140))
    test_imgs.append(test_dir / f"test_simple_{i}.jpg")
    img.save(test_imgs[-1])

# Load template
template_path = Path("/Users/nycolazs/Downloads/Ecrys project/editado.docx")
doc = Document(template_path)

# Find photo gallery table
replacer = ImageReplacer()
body = list(doc.element.body)
for idx, elem in enumerate(body):
    if elem.tag == _w("tbl"):
        # Check for 6+ blips
        blips = list(elem.iter(a_blip))
        if len(blips) >= 6:  # Photo gallery
            print(f"Found photo gallery table at body[{idx}] with {len(blips)} blips")
            
            # Replace first 3 blips
            for i, blip in enumerate(blips[:3]):
                print(f"  Replacing blip {i} with {test_imgs[i].name}...")
                result = replacer.replace_body_image_for_blip(doc, blip, test_imgs[i])
                print(f"    Result: {result}")
            
            # Check blips immediately
            blips_after = list(elem.iter(a_blip))
            print(f"  After replacement, table has {len(blips_after)} blips")
            
            # Save
            out_path = test_dir / "test_simple_output.docx"
            doc.save(out_path)
            print(f"✓ Saved to {out_path}")
            
            # Reload and check
            doc_reload = Document(out_path)
            body_reload = list(doc_reload.element.body)
            for idx2, elem2 in enumerate(body_reload):
                if idx2 == idx and elem2.tag == _w("tbl"):
                    blips_reload = list(elem2.iter(a_blip))
                    print(f"After reload: {len(blips_reload)} blips")
                    break
            
            break
