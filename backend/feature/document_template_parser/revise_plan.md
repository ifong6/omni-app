This is the complete, compiled `plan.md` for your pipeline. It covers the logic from **Step 5 (Refine)** through **Step 8 (Final Output)**, focusing on maintaining visual identity across all form types while ensuring the output is editable and interactive.

```markdown
# Universal Document Pipeline: High-Fidelity Editable Output

## 1. Objective
To transform any document processed through the visual validation loop into a coordinate-locked, editable React template (`.jsx`) and a self-contained interactive web version (`.html`). This approach ensures that the digital version is a 1:1 spatial match of the original PDF, regardless of the form's layout.

---

## 2. Step 5: `5_claude_refine` (Data Normalization)
**Goal:** Clean OCR artifacts and standardize data entities before final templatization.

* **Logic:** Use Claude to process the `parsed_data.json`.
* **Key Tasks:**
    * **Entity Normalization:** Standardize date formats (e.g., YYYY-MM-DD) and currency symbols.
    * **OCR Correction:** Fix misread characters in names (e.g., "TAI WAI KIT") or addresses.
    * **Semantic Mapping:** Identify the functional role of text blocks (e.g., "header", "signature_zone", "data_table").

## 3. Step 6: `6_refined_validate` (Visual Source of Truth)
**Goal:** Ensure the refined JSX is a pixel-perfect match with the original document.

* **Logic:** A loop comparing the rendered JSX against the original screenshot using `pixelmatch`.
* **The Threshold:** The process repeats until the `diff_overlay.png` shows minimal variance and meets the SSIM (Structural Similarity Index) requirement.
* **Outcome:** A "Vetted JSX" where every element's `top`, `left`, `width`, and `height` coordinates are verified as immutable.

## 4. Step 7: `7_templatize` (Coordinate-Locked Parametrization)
**Goal:** Convert the static Vetted JSX into a dynamic, reusable React template.

* **Immutability:** Maintain the exact `position: absolute` coordinates verified in Step 6. This prevents layout "drift" when text values change.
* **Field Parametrization:** Replace hardcoded text with props (e.g., `{props.data.customer_name}`).
* **Table Locking:** Use `table-layout: fixed` and set column widths as percentages of the total table width based on the refined coordinates.

## 5. Step 8: `post_process.py` (Interactivity Injection)
**Goal:** Deterministically inject the `signature_pad` and CSS fixes into the JSX/HTML without LLM intervention.

```python
import re

def inject_signature_pads(jsx_content):
    """
    Finds signature zones and replaces them with 
    interactive signature_pad components while preserving coordinates.
    """
    # Pattern to find div blocks identified as signature zones
    sig_pattern = r'(<div[^>]*className="signature-zone"[^>]*>).*?</div>'
    
    signature_component = r'''\1
        <div className="sig-container" style={{ width: '100%', height: '100%', position: 'relative' }}>
            <canvas id="signature-pad" style={{ width: '100%', height: '100%', borderBottom: '1px solid #000' }}></canvas>
            <div className="sig-actions">
                <button id="clear" className="no-print" style={{ position: 'absolute', bottom: '-25px', right: '0' }}>Clear</button>
            </div>
        </div>
    </div>'''
    
    return re.sub(sig_pattern, signature_component, jsx_content, flags=re.DOTALL)

def finalize_template(jsx_path):
    with open(jsx_path, 'r') as f:
        content = f.read()
    
    # Inject Signature Pad and force white-space preservation for text blocks
    content = inject_signature_pads(content)
    content = content.replace('className="remarks"', 'className="remarks" style={{ whiteSpace: "pre-wrap" }}')
    
    with open(jsx_path, 'w') as f:
        f.write(content)

```

## 6. Step 8: `final_output` (Dual Format & High-Res PDF)

**Goal:** Generate the final artifacts: `template.jsx`, `template_preview.html`, and a high-resolution PDF.

### High-Resolution Puppeteer Configuration (`render_pdf.js`)

To ensure the user's signature is crisp in the final PDF, the canvas is converted to a high-quality PNG before the print command.

```javascript
const puppeteer = require('puppeteer');

async function generatePDF(htmlContent, outputPath) {
    const browser = await puppeteer.launch();
    const page = await browser.newPage();

    // Set high deviceScaleFactor for high-resolution signature capture
    await page.setViewport({
        width: 1240, // A4 width at 150 DPI
        height: 1754,
        deviceScaleFactor: 2 
    });

    await page.setContent(htmlContent, { waitUntil: 'networkidle0' });

    // Prepare Signature: Convert Canvas to Image for perfect PDF rendering
    await page.evaluate(() => {
        const canvas = document.getElementById('signature-pad');
        if (canvas) {
            const dataURL = canvas.toDataURL('image/png');
            const img = document.createElement('img');
            img.src = dataURL;
            img.style.width = '100%';
            img.style.height = '100%';
            canvas.parentNode.replaceChild(img, canvas); // Swap for PDF print
        }
    });

    await page.pdf({
        path: outputPath,
        format: 'A4',
        printBackground: true, // Captures background lines and seals
        margin: { top: '0px', right: '0px', bottom: '0px', left: '0px' },
        preferCSSPageSize: true
    });

    await browser.close();
}

```

## 7. `props_schema.json` Logic

The schema ensures the `template.jsx` can accept any data structure while remaining valid.

```json
{
  "type": "object",
  "properties": {
    "metadata": {
      "type": "object",
      "properties": {
        "customer_name": { "type": "string" },
        "date": { "type": "string" },
        "doc_number": { "type": "string" }
      }
    },
    "table_data": {
      "type": "array",
      "items": {
        "type": "object",
        "properties": {
          "description": { "type": "string" },
          "quantity": { "type": "number" },
          "unit_price": { "type": "string" }
        }
      }
    },
    "footer": {
      "type": "object",
      "properties": {
        "signer_name": { "type": "string" },
        "signature_data": { "type": "string", "description": "Base64 signature" }
      }
    }
  }
}

```

```

```