from pathlib import Path
from PIL import Image, ImageDraw
from docx import Document

from app.services.template_analyzer import TemplateAnalyzer
from app.services.image_replacer import ImageReplacer
from app.services.workflow import WorkflowService
from app.models.entities import GenerationRequest

root = Path('/Users/nycolazs/Downloads/Ecrys project')
template = root / 'editado.docx'
img_path = root / 'output' / 'debug_croqui_input.png'
img_path.parent.mkdir(parents=True, exist_ok=True)
img = Image.new('RGB', (1200, 800), (250, 230, 40))
d = ImageDraw.Draw(img)
d.text((50, 50), 'CROQUI TESTE', fill=(0, 0, 0))
img.save(img_path)

analysis = TemplateAnalyzer().analyze(template)
print('targets:', [(t.purpose, t.rel_id, t.paragraph_index) for t in analysis.body_image_targets])

croqui = [t for t in analysis.body_image_targets if t.purpose == 'croqui']
print('croqui targets:', len(croqui))

doc = Document(template)
ir = ImageReplacer()
for t in croqui:
    ok = ir.replace_body_image_by_rel_id(doc, t.rel_id, img_path)
    print('direct replace', t.rel_id, ok)
out_direct = root / 'output' / 'debug_direct_croqui.docx'
doc.save(out_direct)
print('saved direct:', out_direct)

wf = WorkflowService(root)
_, analysis2, fields = wf.load()
field_values = {f.field_id: f.value for f in fields}
req = GenerationRequest(
    template_path=analysis2.template_path,
    output_docx_path=root / 'output' / 'debug_workflow_croqui.docx',
    field_values=field_values,
    linked_groups={},
    switch_values={},
    replacement_logo_path=None,
    replacement_chart_path=None,
    replacement_croqui_path=img_path,
    restore_default_logo=False,
    export_pdf=False,
    measurement_count=1,
)
res = wf.generate(analysis2, fields, req)
print('workflow warnings:', res.warnings)
print('saved workflow:', res.docx_path)
