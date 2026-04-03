from pathlib import Path
import traceback

from app.models.entities import GenerationRequest
from app.services.workflow import WorkflowService

root = Path('/Users/nycolazs/Downloads/Ecrys project')
wf = WorkflowService(root)
_, analysis, fields = wf.load()

field_values = {f.field_id: f.value for f in fields}

for n in [1, 2, 3, 4]:
    print(f"\n--- measurement_count={n} ---")
    try:
        out = root / 'output' / f'debug_preview_n{n}.docx'
        req = GenerationRequest(
            template_path=analysis.template_path,
            output_docx_path=out,
            field_values=field_values,
            linked_groups={},
            switch_values={},
            replacement_logo_path=None,
            replacement_chart_path=None,
            replacement_croqui_path=None,
            restore_default_logo=False,
            export_pdf=False,
            measurement_count=n,
        )
        res = wf.generate(analysis, fields, req)
        print(f"OK: {res.docx_path}")
    except Exception as exc:
        print(f"FAIL: {type(exc).__name__}: {exc}")
        traceback.print_exc()
