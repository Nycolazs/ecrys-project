from pathlib import Path
from app.services.template_analyzer import TemplateAnalyzer

p = Path('/Users/nycolazs/Downloads/Ecrys project/editado.docx')
a = TemplateAnalyzer().analyze(p)
print('body targets:', len(a.body_image_targets))
for t in a.body_image_targets:
    print(t.purpose, t.rel_id, t.paragraph_index)
