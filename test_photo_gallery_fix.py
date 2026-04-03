#!/usr/bin/env python3
"""Test script to verify photo gallery fix."""

from pathlib import Path
from PIL import Image
import tempfile
import sys

# Create test images
temp_dir = tempfile.TemporaryDirectory()
temp_path = Path(temp_dir.name)

test_images = []
for i in range(5):
    img = Image.new('RGB', (800, 600), color=(73, 109, 137))
    img_path = temp_path / f"test_photo_{i+1}.jpg"
    img.save(img_path)
    test_images.append(img_path)
    print(f"Created test image: {img_path}")

print(f"\nTest images created in: {temp_path}")
print(f"Total: {len(test_images)} images")
print(f"\nNow add these to the UI and generate a document:")
for i, img_path in enumerate(test_images[:3], 1):
    print(f"  {i}. {img_path}")
    
print(f"\nExpected output:")
print(f"  - Images 01-03 appear in the document")
print(f"  - Captions show 'Imagem 01', 'Imagem 02', 'Imagem 03'")
print(f"  - Template placeholder images are cleared/replaced")
