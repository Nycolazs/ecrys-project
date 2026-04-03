#!/usr/bin/env python3
"""Final test of photo gallery fix."""

from pathlib import Path
from docx import Document
from PIL import Image
import sys

sys.path.insert(0, str(Path(__file__).parent))

from app.services.doc_generator import DocGenerator
from app.services.image_replacer import ImageReplacer
from app.services.pdf_exporter import PdfExporter
from app.services.template_repository import TemplateRepository
from app.models.entities import GenerationRequest

_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
def _w(tag: str) -> str:
    return f"{{{_W_NS}}}{tag}"

a_blip = "{http://schemas.openxmlformats.org/drawingml/2006/main}blip"

# Create test images
test_dir = Path("/tmp/ecrys_final_test")
test_dir.mkdir(exist_ok=True)
test_images = []
for i in range(3):
    img = Image.new('RGB', (800, 600), color=(100 + i * 30, 120, 150))
    img_path = test_dir / f"photo_{i+1}.jpg"
    img.save(img_path)
    test_images.append(img_path)
    print(f"✓ Created: {img_path}")

# Create output document
output_docx = test_dir / "output.docx"

# Create request
request = GenerationRequest(
    template_path=template_path,
    field_values={},
    linked_groups={},
    output_docx_path=output_docx,
    export_pdf=False,
    measurement_count=1,
    photo_records=[
        {"photo_path": str(test_images[0]), "description": "Photo One"},
        {"photo_path": str(test_images[1]), "description": "Photo Two"},
        {"photo_path": str(test_images[2]), "description": "Photo Three"},
    ],
)

print(f"\n✓ Created request with {len(request.photo_records)} photos")

# Generate document
template_path = Path("/Users/nycolazs/Downloads/Ecrys project/editado.docx")
repo = TemplateRepository(template_path.parent)
image_replacer = ImageReplacer()
pdf_exporter = PdfExporter()
generator = DocGenerator(repo, image_replacer, pdf_exporter)

# Analyze template
analysis = repo.analyze_template(template_path)
fields = ()  # No fields for this test

try:
    result = generator.generate(analysis, fields, request)
    print(f"\n✓ Generated document: {result.output_docx_path}")
    
    # Verify photo gallery table
    doc = Document(output_docx)
    body = list(doc.element.body)
    
    photo_gallery_table = None
    for idx, elem in enumerate(body):
        if elem.tag == _w("tbl"):
            blips = list(elem.iter(a_blip))
            text = "".join(t.text or "" for t in elem.iter(_w("t"))).strip()
            if "Imagem" in text and len(blips) >= 3:
                photo_gallery_table = elem
                print(f"\n✓ Found photo gallery table at body[{idx}]")
                print(f"  - {len(blips)} image blips")
                print(f"  - {len(list(elem.iter(_w('tr'))))} rows")
                
                # Check captions
                caption_count = 0
                for para in elem.iter(_w("p")):
                    para_text = "".join(t.text or "" for t in para.iter(_w("t"))).strip()
                    if para_text.startswith("Imagem"):
                        caption_count += 1
                        print(f"  - Caption: {para_text[:60]}")
                
                if caption_count >= 3:
                    print(f"\n✅ SUCCESS: Photo gallery has correct structure!")
                    print(f"   Images: {len(blips) >= 3}")
                    print(f"   Captions: {caption_count >= 3}")
                else:
                    print(f"\n⚠️ WARNING: Only {caption_count} captions found, expected 3+")
                
                break
    
    if not photo_gallery_table:
        print("\n❌ FAILED: Photo gallery table not found!")
        sys.exit(1)
        
except Exception as e:
    print(f"\n❌ ERROR: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)
