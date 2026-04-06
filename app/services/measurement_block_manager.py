from __future__ import annotations

import copy
import logging
import re

LOGGER = logging.getLogger("engelinc_documentos.measurement_block_manager")

_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def _w(tag: str) -> str:
    return f"{{{_W_NS}}}{tag}"


class MeasurementBlockManager:
    """Manages dynamic measurement blocks in the document.

    Usage pattern in doc_generator:
    1. Call identify_blocks(doc) BEFORE field replacement to get element references.
    2. Do all field replacement as usual.
    3. Call apply_blocks(doc, block_info, measurement_count) AFTER field replacement.
    """

    def identify_blocks(self, doc) -> dict:
        """Identify M01/M02 block elements before field replacement.

        Detection strategy:
        1. Find M01 heading via ``Medição \\d+`` text pattern.
        2. Find M02 heading by matching the same list numId+ilvl as M01
           (both "5.2.1" and "5.2.2" share the same numbering definition).
        3. Fall back to the second ``Medição \\d+`` match if numPr lookup fails.
        """
        body = doc.element.body
        children = list(body)

        # ── Step 1: locate M01 heading ─────────────────────────────────────
        # Must have numPr (list numbering) to exclude TOC/index entries which
        # also contain "Medição" text but are not actual measurement headings.
        m01_idx: int | None = None
        for i, elem in enumerate(children):
            if elem.tag != _w("p"):
                continue
            if self._get_num_properties(elem) is None:
                continue  # skip paragraphs without list numbering (e.g. TOC)
            text = self._elem_text(elem)
            if re.search(r"Medi[çc][aã]o\s+0*\d+", text, re.IGNORECASE):
                m01_idx = i
                break

        if m01_idx is None:
            LOGGER.warning("No measurement heading found. Block management skipped.")
            return {}

        # ── Step 2: locate M02 heading via numPr (preferred) ───────────────
        m01_num_props = self._get_num_properties(children[m01_idx])
        m02_idx: int | None = None

        if m01_num_props:
            for i in range(m01_idx + 1, len(children)):
                if children[i].tag == _w("p"):
                    props = self._get_num_properties(children[i])
                    if props == m01_num_props:
                        m02_idx = i
                        break
            if m02_idx is not None:
                LOGGER.debug(
                    "M02 heading found via numPr at body[%d] (numId=%s, ilvl=%s)",
                    m02_idx,
                    m01_num_props[0],
                    m01_num_props[1],
                )

        # ── Step 3: fallback — second Medição text match ───────────────────
        if m02_idx is None:
            count = 0
            for i in range(m01_idx + 1, len(children)):
                if children[i].tag == _w("p"):
                    text = self._elem_text(children[i])
                    if re.search(r"Medi[çc][aã]o\s+0*\d+", text, re.IGNORECASE):
                        count += 1
                        if count == 1:
                            m02_idx = i
                            break

        if m02_idx is None:
            LOGGER.warning(
                "M02 heading not found after M01 at body[%d]. Block management skipped.",
                m01_idx,
            )
            result: dict = {"m01_heading": children[m01_idx]}
            return result

        # ── Determine M02 block extent ─────────────────────────────────────
        m02_end_idx = self._find_m02_end(children, m02_idx)
        m01_end_idx = m02_idx - 1
        m01_elements = children[m01_idx : m01_end_idx + 1]

        LOGGER.info(
            "Identified M01 block at body[%d..%d], M02 block at body[%d..%d]",
            m01_idx,
            m01_end_idx,
            m02_idx,
            m02_end_idx,
        )

        return {
            "m01_heading": children[m01_idx],
            "m01_elements": m01_elements,
            "m02_elements": children[m02_idx : m02_end_idx + 1],
        }

    def apply_blocks(self, doc, block_info: dict, measurement_count: int) -> dict[int, list]:
        """Restructure document measurement blocks based on requested count.

        Returns a dict mapping measurement number (3, 4, ...) to the list of
        cloned XML elements inserted for that measurement.  Empty dict when no
        clones were created.
        """
        cloned_blocks: dict[int, list] = {}

        if not block_info:
            return cloned_blocks

        body = doc.element.body
        m01_elements: list = block_info.get("m01_elements", [])
        m02_elements: list = block_info.get("m02_elements", [])

        # Ensure all paragraphs in M01 block render in black
        for elem in m01_elements:
            if elem.tag == _w("p"):
                self._blacken_paragraph(elem)

        if measurement_count == 1:
            # Remove M02 block but preserve its trailing page break so the
            # next section (OBSERVAÇÃO, Croqui, etc.) stays on its own page.
            elems_to_remove = list(m02_elements)
            if elems_to_remove and self._is_page_break_paragraph(elems_to_remove[-1]):
                elems_to_remove = elems_to_remove[:-1]
            for elem in elems_to_remove:
                parent = elem.getparent()
                if parent is not None:
                    parent.remove(elem)
            LOGGER.info(
                "Removed M02 block (%d elements) for single-measurement document",
                len(elems_to_remove),
            )
            return cloned_blocks

        # measurement_count >= 2: keep original template layout (M01 + M02)
        # Ensure M02 heading always starts on a new page and renders in black
        if m02_elements:
            self._ensure_page_break_before(m02_elements[0])
        for elem in m02_elements:
            if elem.tag == _w("p"):
                self._blacken_paragraph(elem)

        if measurement_count >= 3:
            if not m02_elements:
                LOGGER.warning(
                    "measurement_count=%d requested, but no M02 block was detected. "
                    "Skipping dynamic block cloning.",
                    measurement_count,
                )
                return cloned_blocks

            # Clone from the current (post-replacement) M02 elements.  The
            # caller will then swap M02's user values with measurement-N
            # values in each clone.
            insert_ref = m02_elements[-1]
            for n in range(3, measurement_count + 1):
                cloned = [copy.deepcopy(e) for e in m02_elements]
                self._update_block_measurement_num(cloned, n)
                # Ensure each cloned heading starts on a new page
                self._ensure_page_break_before(cloned[0])
                for elem in cloned:
                    if elem.tag == _w("p"):
                        self._blacken_paragraph(elem)
                for elem in cloned:
                    insert_ref.addnext(elem)
                    insert_ref = elem
                cloned_blocks[n] = cloned
                LOGGER.info("Inserted M%02d block (clone of M02)", n)

        return cloned_blocks

    # ── private helpers ────────────────────────────────────────────────────────

    # Maximum elements to scan after M02 heading.
    # M02 can be large (heading + table + characteristics + soil = 30+ elements).
    _M02_MAX_SCAN = 60

    def _find_m02_end(self, children: list, m02_start: int) -> int:
        """Return the last body-child index that belongs to the M02 block.

        Strategy (in priority order):
        1. Section break (``<w:sectPr>`` inside a paragraph's pPr) — the
           paragraph containing the section break is the last M02 element.
        2. Explicit page break (``<w:br w:type="page"/>``) — that paragraph
           is the last M02 element.
        3. ``OBSERVA`` sentinel paragraph — stop just before it.
        4. Fallback: 30 elements after the heading.
        """
        scan_end = min(m02_start + self._M02_MAX_SCAN, len(children))

        for i in range(m02_start + 1, scan_end):
            elem = children[i]

            # Body-level sectPr → stop before it
            if elem.tag == _w("sectPr"):
                LOGGER.debug("M02 end detected via body-level sectPr at body[%d]", i)
                return max(i - 1, m02_start)

            if elem.tag != _w("p"):
                continue

            # Priority 1: section break inside paragraph → paragraph is the last element
            ppr = elem.find(_w("pPr"))
            if ppr is not None and ppr.find(_w("sectPr")) is not None:
                LOGGER.debug("M02 end detected via inline sectPr at body[%d]", i)
                return i

            # Priority 2: explicit page break → this paragraph ends the block
            for run in elem.findall(_w("r")):
                for br in run.findall(_w("br")):
                    if br.get(_w("type")) == "page":
                        LOGGER.debug("M02 end detected via page-break at body[%d]", i)
                        return i

            # Priority 3: OBSERVA sentinel
            text = self._elem_text(elem).strip()
            if re.search(r"OBSERVA", text, re.IGNORECASE):
                sep_text = self._elem_text(children[i - 1]).strip() if i > m02_start else "x"
                end = (i - 2) if not sep_text else (i - 1)
                LOGGER.debug("M02 end detected via OBSERVA sentinel at body[%d]", i)
                return max(end, m02_start)

        # Priority 4: fallback
        LOGGER.debug(
            "M02 end not detected within scan window — using fallback (+30 from heading)"
        )
        return min(m02_start + 30, len(children) - 1)

    def _ensure_page_break_before(self, p_elem) -> None:
        """Add pageBreakBefore to a paragraph's properties so it always starts on a new page."""
        if p_elem.tag != _w("p"):
            return
        ppr = p_elem.find(_w("pPr"))
        if ppr is None:
            ppr = p_elem.makeelement(_w("pPr"), {})
            p_elem.insert(0, ppr)
        if ppr.find(_w("pageBreakBefore")) is None:
            pb = ppr.makeelement(_w("pageBreakBefore"), {_w("val"): "1"})
            ppr.append(pb)

    def _is_page_break_paragraph(self, elem) -> bool:
        """Return True if the element is a paragraph containing an explicit page break."""
        if elem.tag != _w("p"):
            return False
        for run in elem.findall(_w("r")):
            for br in run.findall(_w("br")):
                if br.get(_w("type")) == "page":
                    return True
        return False

    def _get_num_properties(self, p_elem) -> tuple[str, str] | None:
        """Return (numId, ilvl) from a paragraph's numbering properties, or None."""
        ppr = p_elem.find(_w("pPr"))
        if ppr is None:
            return None
        numpr = ppr.find(_w("numPr"))
        if numpr is None:
            return None
        ilvl_elem = numpr.find(_w("ilvl"))
        numid_elem = numpr.find(_w("numId"))
        if ilvl_elem is None or numid_elem is None:
            return None
        ilvl = ilvl_elem.get(_w("val"))
        numid = numid_elem.get(_w("val"))
        if ilvl is None or numid is None:
            return None
        return (numid, ilvl)

    def _elem_text(self, elem) -> str:
        """Collect all text content from an element and its descendants."""
        return "".join(t.text for t in elem.iter(_w("t")) if t.text)

    def _blacken_paragraph(self, p_elem) -> None:
        """Remove any explicit red/colour overrides from a paragraph element."""
        # Paragraph-level rPr (controls list-number prefix colour)
        ppr = p_elem.find(_w("pPr"))
        if ppr is not None:
            rpr = ppr.find(_w("rPr"))
            if rpr is not None:
                self._blacken_rpr(rpr)

        # Per-run rPr
        for r_elem in p_elem.findall(_w("r")):
            rpr = r_elem.find(_w("rPr"))
            if rpr is not None:
                self._blacken_rpr(rpr)

    def _blacken_rpr(self, rpr_elem) -> None:
        """Set color to black in a run-properties element (if a color is present)."""
        color_elem = rpr_elem.find(_w("color"))
        if color_elem is None:
            return
        color_elem.set(_w("val"), "000000")
        # Remove theme-color attributes so the explicit black takes effect
        remove_keys = [
            k
            for k in color_elem.attrib
            if k.split("}")[-1] in ("themeColor", "themeShade", "themeTint")
        ]
        for k in remove_keys:
            del color_elem.attrib[k]

    def _update_block_measurement_num(self, block_elements: list, new_number: int) -> None:
        """Replace measurement identifiers in cloned block elements."""
        new_label = f"Medição {new_number:02d}"
        for elem in block_elements:
            for t_elem in elem.iter(_w("t")):
                if not t_elem.text:
                    continue
                # Update "Medição XX" heading text
                if re.search(r"Medi[çc][aã]o\s+0*\d+", t_elem.text, re.IGNORECASE):
                    t_elem.text = re.sub(
                        r"Medi[çc][aã]o\s+0*\d+",
                        new_label,
                        t_elem.text,
                        flags=re.IGNORECASE,
                    )
                # Update numbered list items like "5.2.1" → "5.2.N"
                if re.search(r"\b5\.2\.\d+\b", t_elem.text):
                    t_elem.text = re.sub(
                        r"\b5\.2\.\d+\b",
                        f"5.2.{new_number}",
                        t_elem.text,
                    )
