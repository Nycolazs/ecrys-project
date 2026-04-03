#!/usr/bin/env python3

from pathlib import Path
from app.services.template_analyzer import TemplateAnalyzer
from app.services.field_mapper import FieldMapper

root = Path('/Users/nycolazs/Downloads/Ecrys project')
template_path = root / 'editado.docx'

if template_path.exists():
    analyzer = TemplateAnalyzer()
    result = analyzer.analyze(template_path)
    occurrences = result.occurrences
    
    print("=== ANALYZING DATE/MEDIÇÃO FIELDS ===\n")
    
    # Extract text from occurrences
    date_occ = [o for o in occurrences if 'data' in o.full_text.lower() or 'medição' in o.full_text.lower()]
    
    print(f"Date-like occurrences found: {len(date_occ)}")
    for o in date_occ:
        print(f"  - '{o.full_text}'")
    
    # Now map them
    mapper = FieldMapper()
    logical_fields = mapper.map_occurrences(occurrences)
    
    print("\n=== MAPPED LOGICAL FIELDS ===")
    print(f"Total logical fields: {len(logical_fields)}\n")
    
    for lf in logical_fields:
        if 'data' in lf.label.lower() or 'medição' in lf.label.lower() or 'date' in lf.label.lower():
            print(f"Label: '{lf.label}' | Raw text: '{lf.sample_text}' | Count: {lf.occurrence_count}")
    
    print("\n=== ALL LABELS ===")
    for lf in sorted(set(f.label for f in logical_fields)):
        print(f"  {lf}")
else:
    print(f"Template not found at {template_path}")
