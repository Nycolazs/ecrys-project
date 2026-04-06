from __future__ import annotations

import io
import logging
from pathlib import Path

from docx import Document
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.parts.image import ImagePart
from PIL import Image
from PIL import ImageOps

from app.models.entities import LogoTarget

LOGGER = logging.getLogger("engelinc_documentos.image_replacer")


class ImageReplacer:
    def replace_left_logo(
        self,
        doc: Document,
        logo_targets: tuple[LogoTarget, ...],
        replacement_logo_path: Path,
    ) -> bool:
        if not replacement_logo_path.exists():
            raise FileNotFoundError(f"Replacement logo was not found: {replacement_logo_path}")

        replaced_any = False
        for target in logo_targets:
            section = doc.sections[target.section_index]
            image_part = section.header.part.related_parts.get(target.left_rel_id)
            if image_part is None:
                continue

            width, height = self._target_canvas_size(
                section.header.part,
                target.left_rel_id,
                image_part,
            )
            converted = self._convert_image_for_part(
                replacement_logo_path,
                image_part.content_type,
                fit_width=width,
                fit_height=height,
                fit_margin_ratio=0.92,
            )
            image_part._blob = converted
            self._clear_crop_for_rel_id(section.header.part, target.left_rel_id)
            replaced_any = True

        LOGGER.info("Left logo replacement finished. Replaced=%s", replaced_any)
        return replaced_any

    def restore_left_logo(
        self,
        doc: Document,
        template_path: Path,
        logo_targets: tuple[LogoTarget, ...],
    ) -> bool:
        template_doc = Document(template_path)
        restored_any = False
        for target in logo_targets:
            out_section = doc.sections[target.section_index]
            src_section = template_doc.sections[target.section_index]
            src_image_part = src_section.header.part.related_parts.get(target.left_rel_id)
            dst_image_part = out_section.header.part.related_parts.get(target.left_rel_id)
            if src_image_part is None or dst_image_part is None:
                continue
            dst_image_part._blob = src_image_part.blob
            restored_any = True

        LOGGER.info("Left logo restore finished. Restored=%s", restored_any)
        return restored_any

    def clear_left_logo(
        self,
        doc: Document,
        logo_targets: tuple[LogoTarget, ...],
    ) -> bool:
        cleared_any = False
        for target in logo_targets:
            section = doc.sections[target.section_index]
            image_part = section.header.part.related_parts.get(target.left_rel_id)
            if image_part is None:
                continue

            width, height = self._target_canvas_size(
                section.header.part,
                target.left_rel_id,
                image_part,
            )
            blank_blob = self._build_blank_image(
                width=width,
                height=height,
                target_content_type=image_part.content_type,
            )
            image_part._blob = blank_blob
            cleared_any = True

        LOGGER.info("Left logo clear finished. Cleared=%s", cleared_any)
        return cleared_any

    def replace_body_image_by_rel_id(
        self,
        doc: Document,
        rel_id: str,
        replacement_path: Path,
    ) -> bool:
        if not replacement_path.exists():
            raise FileNotFoundError(f"Replacement image not found: {replacement_path}")

        image_part = doc.part.related_parts.get(rel_id)
        if image_part is None:
            return False

        width, height = self._target_canvas_size(doc.part, rel_id, image_part)
        converted = self._convert_image_for_part(
            replacement_path,
            image_part.content_type,
            fit_width=width,
            fit_height=height,
            fit_margin_ratio=1.0,
        )
        image_part._blob = converted
        self._clear_crop_for_rel_id(doc.part, rel_id)
        self._clear_transform_for_rel_id(doc.part, rel_id)
        return True

    def clear_body_image_by_rel_id(
        self,
        doc: Document,
        rel_id: str,
    ) -> bool:
        image_part = doc.part.related_parts.get(rel_id)
        if image_part is None:
            return False

        width, height = self._extract_dimensions(image_part)
        blank_blob = self._build_blank_image(
            width=width,
            height=height,
            target_content_type=image_part.content_type,
        )
        image_part._blob = blank_blob
        return True

    def replace_body_image_for_blip(
        self,
        doc: Document,
        blip_element,
        replacement_path: Path | None,
    ) -> bool:
        """Replace image for a specific `<a:blip>` element using a unique rel id.

        This is used for cloned measurement blocks so each block can have its own
        chart image, even when cloned XML initially points to the same relationship.
        """
        rel_attr = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed"
        current_rid = blip_element.get(rel_attr)
        if not current_rid:
            return False

        source_part = doc.part.related_parts.get(current_rid)
        if source_part is None:
            return False

        if replacement_path is None:
            width, height = self._extract_dimensions(source_part)
            new_blob = self._build_blank_image(
                width=width,
                height=height,
                target_content_type=source_part.content_type,
            )
        else:
            if not replacement_path.exists():
                raise FileNotFoundError(f"Replacement image not found: {replacement_path}")
            fit_w, fit_h = self._target_canvas_size(doc.part, current_rid, source_part)
            new_blob = self._convert_image_for_part(
                replacement_path,
                source_part.content_type,
                fit_width=fit_w,
                fit_height=fit_h,
                fit_margin_ratio=1.0,
            )

        package = doc.part.package
        ext = "png" if "png" in source_part.content_type else "jpeg"
        partname = package.image_parts._next_image_partname(ext)
        image_part = ImagePart(partname, source_part.content_type, new_blob)
        package.image_parts.append(image_part)

        new_rid = doc.part.rels._next_rId
        doc.part.rels.add_relationship(RT.IMAGE, image_part, new_rid)
        blip_element.set(rel_attr, new_rid)
        self._clear_crop_for_rel_id(doc.part, new_rid)
        self._clear_transform_for_rel_id(doc.part, new_rid)
        return True

    def _convert_image_for_part(
        self,
        source_path: Path,
        target_content_type: str,
        fit_width: int | None = None,
        fit_height: int | None = None,
        fit_margin_ratio: float = 1.0,
    ) -> bytes:
        if source_path.suffix.casefold() == ".svg":
            return self._convert_svg_for_part(
                source_path,
                target_content_type,
                fit_width=fit_width,
                fit_height=fit_height,
                fit_margin_ratio=fit_margin_ratio,
            )

        target_format = "PNG" if "png" in target_content_type else "JPEG"
        with Image.open(source_path) as img:
            # Apply EXIF orientation if available
            img = ImageOps.exif_transpose(img)
            
            img = self._fit_inside_canvas(
                img,
                target_format=target_format,
                fit_width=fit_width,
                fit_height=fit_height,
                fit_margin_ratio=fit_margin_ratio,
            )
            output = io.BytesIO()
            # Save without EXIF data to prevent double-rotation issues
            img.save(output, format=target_format, exif=b'')
            return output.getvalue()

    def _convert_svg_for_part(
        self,
        source_path: Path,
        target_content_type: str,
        fit_width: int | None = None,
        fit_height: int | None = None,
        fit_margin_ratio: float = 1.0,
    ) -> bytes:
        target_format = "PNG" if "png" in target_content_type else "JPEG"
        try:
            import cairosvg  # type: ignore
        except Exception as exc:
            raise RuntimeError(
                "SVG upload requires cairosvg. Install with: pip install cairosvg"
            ) from exc

        png_data = cairosvg.svg2png(url=str(source_path))
        with Image.open(io.BytesIO(png_data)) as img:
            img = ImageOps.exif_transpose(img)
            img = self._fit_inside_canvas(
                img,
                target_format=target_format,
                fit_width=fit_width,
                fit_height=fit_height,
                fit_margin_ratio=fit_margin_ratio,
            )
            output = io.BytesIO()
            # Save without EXIF data to prevent double-rotation issues
            img.save(output, format=target_format, exif=b'')
            return output.getvalue()

    def _fit_inside_canvas(
        self,
        img: Image.Image,
        *,
        target_format: str,
        fit_width: int | None,
        fit_height: int | None,
        fit_margin_ratio: float,
    ) -> Image.Image:
        if not fit_width or not fit_height:
            if target_format == "JPEG" and img.mode in {"RGBA", "LA", "P"}:
                return img.convert("RGB")
            return img

        canvas_w = max(int(fit_width), 2)
        canvas_h = max(int(fit_height), 2)
        margin_ratio = min(max(fit_margin_ratio, 0.5), 1.0)
        inner_w = max(int(canvas_w * margin_ratio), 1)
        inner_h = max(int(canvas_h * margin_ratio), 1)

        prepared = img.convert("RGBA") if img.mode != "RGBA" else img.copy()
        src_w, src_h = prepared.size
        scale = min(inner_w / max(src_w, 1), inner_h / max(src_h, 1))
        new_w = max(1, int(src_w * scale))
        new_h = max(1, int(src_h * scale))
        resized = prepared.resize((new_w, new_h), Image.Resampling.LANCZOS)

        canvas = Image.new("RGBA", (canvas_w, canvas_h), (255, 255, 255, 0))
        offset_x = (canvas_w - new_w) // 2
        offset_y = (canvas_h - new_h) // 2
        canvas.paste(resized, (offset_x, offset_y), resized)

        if target_format == "JPEG":
            return canvas.convert("RGB")
        return canvas

    def _clear_crop_for_rel_id(self, part, rel_id: str) -> None:
        """Remove crop rectangles from drawing XML for a given relationship id.

        Some templates store crop metadata (a:srcRect) on the picture frame.
        If kept, replacement logos can look cut even when the bitmap is valid.
        """
        try:
            rel_attr = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed"
            for element in part.element.iter():
                if not str(getattr(element, "tag", "")).endswith("}blip"):
                    continue
                if element.get(rel_attr) != rel_id:
                    continue

                blip_fill = element.getparent()
                if blip_fill is None:
                    continue

                src_rects = [
                    child for child in list(blip_fill)
                    if str(getattr(child, "tag", "")).endswith("}srcRect")
                ]
                for src_rect in src_rects:
                    blip_fill.remove(src_rect)
        except Exception:
            # Best-effort cleanup; never fail document generation for this.
            LOGGER.debug("Could not clear crop metadata for rel_id=%s", rel_id, exc_info=True)

    def _clear_transform_for_rel_id(self, part, rel_id: str) -> None:
        """Remove rotation/flip transforms from picture frames for a relationship id.

        Some templates carry rotation in `<a:xfrm rot="...">` and this makes
        replacement photos appear sideways even when the bitmap is correct.
        """
        try:
            rel_attr = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed"
            for element in part.element.iter():
                if not str(getattr(element, "tag", "")).endswith("}blip"):
                    continue
                if element.get(rel_attr) != rel_id:
                    continue

                node = element
                while node is not None:
                    if str(getattr(node, "tag", "")).endswith("}pic"):
                        break
                    node = node.getparent()

                if node is None:
                    continue

                for child in node.iter():
                    if not str(getattr(child, "tag", "")).endswith("}xfrm"):
                        continue
                    child.attrib.pop("rot", None)
                    child.attrib.pop("flipH", None)
                    child.attrib.pop("flipV", None)
        except Exception:
            LOGGER.debug("Could not clear transform metadata for rel_id=%s", rel_id, exc_info=True)

    def _target_canvas_size(self, part, rel_id: str, image_part) -> tuple[int, int]:
        display_size = self._extract_display_box_px(part, rel_id)
        if display_size is not None:
            return display_size
        return self._extract_dimensions(image_part)

    def _extract_display_box_px(self, part, rel_id: str) -> tuple[int, int] | None:
        try:
            rel_attr = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed"
            for element in part.element.iter():
                if not str(getattr(element, "tag", "")).endswith("}blip"):
                    continue
                if element.get(rel_attr) != rel_id:
                    continue

                inline_or_anchor = element.getparent()
                while inline_or_anchor is not None and not (
                    str(getattr(inline_or_anchor, "tag", "")).endswith("}inline")
                    or str(getattr(inline_or_anchor, "tag", "")).endswith("}anchor")
                ):
                    inline_or_anchor = inline_or_anchor.getparent()

                if inline_or_anchor is None:
                    continue

                for child in inline_or_anchor:
                    if not str(getattr(child, "tag", "")).endswith("}extent"):
                        continue
                    cx = int(child.get("cx", "0") or 0)
                    cy = int(child.get("cy", "0") or 0)
                    if cx <= 0 or cy <= 0:
                        continue
                    px_w = max(2, int(round(cx * 96 / 914400)))
                    px_h = max(2, int(round(cy * 96 / 914400)))
                    return px_w, px_h
        except Exception:
            LOGGER.debug("Could not extract display box for rel_id=%s", rel_id, exc_info=True)
        return None

    def _extract_dimensions(self, image_part) -> tuple[int, int]:
        try:
            img = image_part.image
            width = int(getattr(img, "px_width", 400) or 400)
            height = int(getattr(img, "px_height", 120) or 120)
            return max(width, 2), max(height, 2)
        except Exception:
            return 400, 120

    def _build_blank_image(self, width: int, height: int, target_content_type: str) -> bytes:
        target_format = "PNG" if "png" in target_content_type else "JPEG"
        if target_format == "PNG":
            img = Image.new("RGBA", (width, height), (255, 255, 255, 0))
        else:
            img = Image.new("RGB", (width, height), (255, 255, 255))
        output = io.BytesIO()
        img.save(output, format=target_format)
        return output.getvalue()
