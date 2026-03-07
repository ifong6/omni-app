const puppeteer = require('puppeteer');
const fs = require('fs');
const path = require('path');

// Usage: node puppeteer_render.js <input_jsx_file> <output_png_file>

const inputFile = process.argv[2];
const outputFile = process.argv[3];

if (!inputFile || !outputFile) {
  console.error("Usage: node puppeteer_render.js <input_jsx_file> <output_png_file>");
  process.exit(1);
}

const jsxContent = fs.readFileSync(inputFile, 'utf-8');

// Simple heuristic to handle exports for browser execution
// Replace "export default function" -> "const Document ="
// Replace "export default () =>" -> "const Document ="
let safeJsx = jsxContent
  .replace(/export\s+default\s+function\s+(\w+)/, 'const Document = function $1')
  .replace(/export\s+default\s+function/, 'const Document = function')
  .replace(/export\s+default\s+const\s+(\w+)/, 'const Document = const $1') // syntax error but unlikely
  .replace(/export\s+default\s+/, 'const Document = ');

// Fallback: if no export default found, assume component is named Document
if (!safeJsx.includes("const Document")) {
    // If user defined "function Document()", we are good.
    // If user defined "const Document = ...", good.
}

const htmlTemplate = `
<!DOCTYPE html>
<html>
<head>
  <meta charset="UTF-8">
  <script src="https://unpkg.com/react@18/umd/react.development.js" crossorigin></script>
  <script src="https://unpkg.com/react-dom@18/umd/react-dom.development.js" crossorigin></script>
  <script src="https://unpkg.com/@babel/standalone@7/babel.min.js"></script>
  <script src="https://cdn.tailwindcss.com"></script> <!-- Add Tailwind for styling if used -->
  <style>
    body { margin: 0; padding: 0; background: white; }
    /* A4 dimensions at 96 DPI: 794px x 1123px */
    #root { width: 794px; min-height: 1123px; position: relative; }
    @page { size: A4; margin: 0; }
  </style>
</head>
<body>
  <div id="root"></div>
  <script type="text/babel">
    const { useState, useEffect, useMemo, useCallback } = React;
    
    // --- USER JSX START ---
    ${safeJsx}
    // --- USER JSX END ---

    // Mount logic
    const rootElement = document.getElementById('root');
    const root = ReactDOM.createRoot(rootElement);
    
    // Try to find the component to render
    let ComponentToRender = null;
    if (typeof Document !== 'undefined') {
        ComponentToRender = Document;
    } else if (typeof Page !== 'undefined') {
        ComponentToRender = Page;
    } else if (typeof App !== 'undefined') {
        ComponentToRender = App;
    } else {
        rootElement.innerHTML = '<div style="color:red; padding: 20px;">Error: No component named Document, Page, or App found.</div>';
    }

    if (ComponentToRender) {
        root.render(<ComponentToRender />);
    }
  </script>
</body>
</html>
`;

(async () => {
  try {
    const browser = await puppeteer.launch({
      headless: "new",
      args: ['--no-sandbox', '--disable-setuid-sandbox']
    });
    const page = await browser.newPage();
    
    // Set viewport to A4 width
    await page.setViewport({ width: 794, height: 1123, deviceScaleFactor: 2 }); // 2x for high DPI (retina-like quality)

    await page.setContent(htmlTemplate, { waitUntil: 'networkidle0' });

    // Wait for selector #root > * (ensure content rendered)
    try {
        await page.waitForSelector('#root > *', { timeout: 5000 });
    } catch (e) {
        console.warn("Render timeout or empty root.");
    }

    await page.screenshot({ path: outputFile, fullPage: true });

    await browser.close();
    console.log(`Rendered to ${outputFile}`);
  } catch (error) {
    console.error("Puppeteer error:", error);
    process.exit(1);
  }
})();
