_IMAGE_PROMPT_SUPPLEMENT = """
        IMPORTANT — THIS INPUT IS A PHOTOGRAPH OR SCAN, NOT A NATIVE DIGITAL PDF.
        Camera photos and scans lack embedded text layers and structural tags,
        so the visual spatial layout is the ONLY source of truth.  Follow these
        extra rules to avoid common photo-extraction mistakes:

        1. ONE VISUAL LINE = ONE OUTPUT LINE.
           Every piece of text that occupies its own visual line in the photo
           must appear on its own line in your output.  Do NOT concatenate
           adjacent lines into a single line or paragraph.  This is the most
           critical rule for photos.

        2. HEADER / LETTERHEAD BLOCKS:
           When multiple lines of text are stacked and visually centered at the
           top of the page (company name, address, phone, etc.), output them as
           a centered multi-line block with <br> between lines.  Do NOT merge
           them into one run-on line.

        3. DOCUMENT TITLE vs. REFERENCE NUMBER:
           The document title and any reference/serial number near it are
           separate pieces of information.  Keep them on distinct lines or in
           a side-by-side layout — do NOT fold the number into the header
           address block.

        4. LABELED FORM FIELDS:
           Any "Label: value" pair that sits on its own printed line in the
           photo (regardless of language) must stay on its own line in the
           output as **Label:** value.  Do NOT combine multiple label-value
           pairs onto one line.

        5. HANDWRITTEN OR STAMPED TEXT:
           Transcribe handwritten and stamped entries as accurately as possible.
           Place the transcription in the same structural position (table cell,
           field value, etc.) as the handwriting appears in the photo.  If text
           is partially illegible, provide your best interpretation.

        6. PRE-PRINTED FORM STRUCTURES:
           If the photo contains pre-printed grids, checkboxes, column headers,
           or ruled sections, reproduce them as HTML table rows and columns
           preserving every column — even if some cells are empty.

        7. SPATIAL GROUPING:
           Text blocks that appear side-by-side in the photo must be rendered
           as side-by-side columns (borderless HTML table), not stacked
           vertically.  Text blocks stacked vertically must stay stacked —
           do NOT rearrange the reading order.
    """