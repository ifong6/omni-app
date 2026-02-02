from pathlib import Path

from feature.template_uploader.extraction.quote_extractor import extract_quotation


def convert_quotation_usecase(pdf_path: Path):
    try:
        result = extract_quotation(pdf_path)
        return (
            {
                "success": True,
                "data": result.get("data", result),
                "html": result.get("html", None),
            },
            200,
        )
    except FileNotFoundError as e:
        return {"error": str(e)}, 404
    except Exception as e:
        return {"error": f"Extraction failed: {str(e)}"}, 500

