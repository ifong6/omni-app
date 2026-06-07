"""External component stripping — remove LLM-generated definitions."""


# Components provided by the rendering environment — strip if LLM generates them.
_EXTERNAL_COMPONENT_PREFIXES = ("const SignatureField", "const LogoUploader")


def _strip_external_component_definitions(jsx: str) -> str:
    """Remove LLM-generated SignatureField/LogoUploader definitions.

    The rendering environments (JsxPreview iframe, template_preview.html)
    provide their own implementations. Duplicate ``const`` declarations
    cause Babel/Sucrase compilation errors (blank page).
    """
    lines = jsx.split("\n")
    cleaned: list[str] = []
    i = 0
    while i < len(lines):
        stripped = lines[i].strip()
        if stripped.startswith(_EXTERNAL_COMPONENT_PREFIXES):
            label = stripped[:40]
            # Skip the entire function body via brace-depth tracking
            depth = lines[i].count("{") - lines[i].count("}")
            i += 1
            while i < len(lines) and depth > 0:
                depth += lines[i].count("{") - lines[i].count("}")
                i += 1
            # Skip trailing blank lines
            while i < len(lines) and lines[i].strip() == "":
                i += 1
            print(f"  [POST] Stripped external component: {label}...")
            continue
        cleaned.append(lines[i])
        i += 1
    return "\n".join(cleaned)
