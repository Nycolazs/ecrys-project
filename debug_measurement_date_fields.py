from pathlib import Path
from app.services.workflow import WorkflowService

root = Path('/Users/nycolazs/Downloads/Ecrys project')
wf = WorkflowService(root)
print('loading...')
_, _, fields = wf.load()
print('fields:', len(fields))

for f in fields:
    text = f"{f.label} | {f.value}"
    if 'data' in text.lower() or 'medi' in text.lower() or '/' in f.value:
        print(f"ID={f.field_id} | label={f.label} | value={f.value} | occ={f.occurrence_count}")
        for o in f.occurrences:
            print('  -', o.location.key(), '|', o.text)
