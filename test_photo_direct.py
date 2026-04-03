#!/usr/bin/env python3
"""Direct test of the photo gallery implementation."""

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
]

print(f"\n✓ Created {len(photo_records)} photo records")

# Create generator
repo = TemplateRepository(template_path.parent)
image_replacer = ImageReplacer()
pdf_exporter = PdfExporter()
generator = DocGenerator(repo, image_replacer, pdf_exporter)

# Load document
doc = Document(template_path)
print(f"✓ Loaded template: {template_path}")

# Apply photo records
try:
    generator._apply_photo_records_gallery(doc, photo_records)
    print(f"✓ Applied photo records to gallery")
    
    # Save and verify
    output_docx = output_dir / "test_output.docx"
    doc.save(output_docx)
    print(f"✓ Saved output: {output_docx}")
    
    # Verify images were inserted
    doc_verify = Document(output_docx)
    body = list(doc_verify.element.body)
    
    # Find the table
    table_found = False
    for elem in body:
        if elem.tag.endswith('}tbl'):
            table_found = True
            # Count images in table
            a_blip = "{http://schemas.openxmlformats.org/drawingml/2006/main}blip"
            blips = list(elem.iter(a_blip))
            print(f"✓ Found photo gallery table with {len(blips)} image slots")
            break
    
    if not table_found:
        print("✗ Photo gallery table not found!")
        sys.exit(1)
    
    print("\n✅ Photo gallery fix appears to be working!")
    
except Exception as e:
    print(f"\n✗ Error: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)
