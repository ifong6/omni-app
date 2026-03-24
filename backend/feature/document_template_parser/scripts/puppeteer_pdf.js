const puppeteer = require('puppeteer');
const fs = require('fs');

// Usage: node puppeteer_pdf.js <input_html_file> <output_pdf_file>

const inputFile = process.argv[2];
const outputFile = process.argv[3];

if (!inputFile || !outputFile) {
  console.error("Usage: node puppeteer_pdf.js <input_html_file> <output_pdf_file>");
  process.exit(1);
}

const htmlContent = fs.readFileSync(inputFile, 'utf-8');

(async () => {
  let browser;
  try {
    browser = await puppeteer.launch({
      headless: "new",
      args: ['--no-sandbox', '--disable-setuid-sandbox']
    });
    const page = await browser.newPage();

    // Set viewport to A4 size at high DPI for crisp rendering
    await page.setViewport({
        width: 1240, // A4 width at 150 DPI
        height: 1754,
        deviceScaleFactor: 2 
    });

    await page.setContent(htmlContent, { waitUntil: 'networkidle0' });

    // Wait for the React component to mount
    try {
      await page.waitForSelector('#root > *', { timeout: 10000 });
    } catch (e) {
      console.warn("Render timeout — proceeding with current state.");
    }
    
    // Convert every live signature canvas to a static image before print.
    await page.evaluate(() => {
        document.querySelectorAll('[data-signature-canvas]').forEach((canvas) => {
            const dataURL = canvas.toDataURL('image/png');
            const img = document.createElement('img');
            img.src = dataURL;
            img.style.width = '100%';
            img.style.height = '100%';
            img.style.display = 'block';
            img.setAttribute('data-signature-image', 'true');
            canvas.parentNode.replaceChild(img, canvas);
        });
    });

    // Generate PDF with A4 dimensions and margins
    await page.pdf({
      path: outputFile,
      format: 'A4',
      printBackground: true,
      preferCSSPageSize: false, // Use explicit margins instead of CSS
      margin: { top: '15mm', right: '15mm', bottom: '15mm', left: '15mm' },
    });

    console.log(`PDF generated: ${outputFile}`);
  } catch (error) {
    console.error("Puppeteer PDF error:", error);
    process.exit(1);
  } finally {
    if (browser) await browser.close();
  }
})();
