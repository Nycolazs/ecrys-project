#!/usr/bin/env python3
"""Test if replace_body_image_for_blip preserves blips."""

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

# Create test image
test_dir = Path("/tmp/ecrys_test")
test_dir.mkdir(exist_ok=True)
test_img = test_dir / "test.jpg"
Image.new('RGB', (800, 600), color=(100, 120, 140)).save(test_img)

# Load template
template_path = Path("/Users/nycolazs/Downloads/Ecrys project/editado.docx")
doc = Document(template_path)

# Find photo gallery table
body = list(doc.element.body)
for elem in body:
    if elem.tag == _w("tbl"):
        # Count blips before
        blips_before = list(elem.iter(a_blip))
        if len(blips_before) >= 6:  # This is the photo gallery table
            print(f"Found photo gallery table with {len(blips_before)} blips")
            
            # Get first blip
            first_blip = blips_before[0]
            print(f"First blip element: {first_blip.tag}")
            
            # Call replace_body_image_for_blip
            replacer = ImageReplacer()
            print(f"\nCalling replace_body_image_for_blip...")
            result = replacer.replace_body_image_for_blip(doc, first_blip, test_img)
            print(f"Result: {result}")
            
            # Check blips after
            blips_after = list(elem.iter(a_blip))
            print(f"\nAfter replacement:")
            print(f"  Table still has {len(blips_after)} blips")
            print(f"  First blip still connected: {first_blip in blips_after}")
            print(f"  First blip tag: {first_blip.tag}")
            print(f"  First blip embed: {first_blip.get('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed')}")
            
            break
