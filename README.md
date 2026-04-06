# Engelinc - Documentos

Offline desktop software to generate high-fidelity DOCX documents from a single master template at project root: `editado.docx`.

## What this first version does

- Loads `editado.docx` from project root automatically.
- Analyzes the document structure (body, tables, headers, footers, runs).
- Detects editable red content (`FF0000`) directly from the template.
- Extracts current editable values from the same template and pre-fills the UI.
- Lets users edit extracted fields.
- Replaces only approved editable fragments while preserving layout as much as possible.
- Replaces only the left header logo (PNG/JPG), keeping right logo intact.
- Replaces climate chart image target (PNG/JPG/SVG) when user uploads one.
- Allows restoring the default left logo from the template.
- Generates a new DOCX file without overwriting the original template.
- Optionally attempts local PDF export (best-effort, non-blocking).

---

## Project structure

```text
Engelinc Documentos/
├── editado.docx
├── main.py
├── requirements.txt
├── README.md
├── app/
│   ├── __init__.py
│   ├── config.py
│   ├── models/
│   │   ├── __init__.py
│   │   └── entities.py
│   ├── services/
│   │   ├── __init__.py
│   │   ├── logging_support.py
│   │   ├── template_repository.py
│   │   ├── template_analyzer.py
│   │   ├── field_extractor.py
│   │   ├── field_mapper.py
│   │   ├── location_resolver.py
│   │   ├── image_replacer.py
│   │   ├── pdf_exporter.py
│   │   ├── doc_generator.py
│   │   └── workflow.py
│   └── ui/
│       ├── __init__.py
│       ├── field_editor.py
│       └── main_window.py
├── tests/
│   ├── conftest.py
│   ├── test_template_repository.py
│   ├── test_template_analyzer.py
│   ├── test_field_extraction_mapping.py
│   ├── test_doc_generation.py
│   └── test_logo_replacement.py
├── engelinc.spec
├── engelinc-macos.spec
├── assets/
└── build/
```

---

## Development setup

### 1) Create and activate a virtual environment

#### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
```

#### Windows (PowerShell)

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 2) Install dependencies

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

### 3) Run desktop application

```bash
python main.py
```

---

## How generation works (fidelity-focused)

1. `template_repository` loads `editado.docx` safely from root.
2. `template_analyzer` scans paragraphs/tables/header/footer and groups consecutive red runs.
3. `field_extractor` creates editable field instances from detected red fragments.
4. `field_mapper` derives human-friendly labels/categories from nearby context.
5. `doc_generator` copies template to output and replaces only targeted red-run ranges.
6. `image_replacer` updates only left header logo relationship IDs discovered during analysis.
7. `pdf_exporter` attempts local conversion only if available and never blocks DOCX output.

Because replacements are run-range based (not global text replace), surrounding run formatting and paragraph structure are preserved.

For SVG uploads, install optional dependency:

```bash
pip install cairosvg
```

---

## Recommended output naming

Use timestamped names:

- `engelinc_documentos_YYYYMMDD_HHMMSS.docx`
- `engelinc_documentos_YYYYMMDD_HHMMSS.pdf`

The UI already follows this naming style.

---

## Tests

Run:

```bash
pytest -q
```

Coverage includes:

- template loading from root
- red field detection and fragmented run grouping
- field extraction/mapping
- linked vs unlinked repeated field behavior
- document generation and fixed text preservation
- left logo replacement and restore behavior

---

## Packaging (PyInstaller)

### Windows standalone

Use the repository script:

```bat
scripts\build_windows.bat
```

Or use GitHub Actions:

- run the `Build Windows` workflow manually, or
- push a tag like `v1.0.0`

The Windows ZIP is standalone:

- the end user does not need Python installed
- the bundled app includes the template and the Playwright Chromium runtime
- DOCX generation works without LibreOffice
- PDF preview/export, real page counting and automatic index page updates still require a local PDF converter such as LibreOffice

### Generic

```bash
pip install pyinstaller pyinstaller-hooks-contrib
pyinstaller --clean --noconfirm engelinc.spec
```

### macOS / Linux

```bash
pyinstaller --clean --noconfirm --windowed --name engelinc-documentos --add-data "editado.docx:." main.py
```

The bundled app expects `editado.docx` in app runtime root (included by spec/add-data).

---

## Notes

- No internet dependency.
- Original `editado.docx` is never overwritten.
- First version intentionally focuses on one template (`editado.docx`) while keeping architecture extensible.
