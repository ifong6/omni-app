import { PDFDocument, rgb } from 'pdf-lib'

export async function applyTextEdits(originalBytes, allItems) {
  if (!originalBytes) {
    throw new Error('Missing original PDF bytes')
  }

  const pdfDoc = await PDFDocument.load(originalBytes)
  const pages = pdfDoc.getPages()

  const changedItems = allItems.filter((item) => item.text !== item.originalText)

  changedItems.forEach((item) => {
    const page = pages[item.pageIndex]
    if (!page) return

    const { x, y, width, height } = item.norm
    const pageWidth = page.getWidth()
    const pageHeight = page.getHeight()

    const absWidth = width * pageWidth
    const absHeight = height * pageHeight
    const absX = x * pageWidth
    const absYTop = (1 - y) * pageHeight

    // Cover original text with white rectangle
    page.drawRectangle({
      x: absX,
      y: absYTop - absHeight,
      width: absWidth,
      height: absHeight,
      color: rgb(1, 1, 1),
    })

    // Draw new text on top
    const fontSize = Math.max(6, absHeight * 0.75)
    page.drawText(item.text, {
      x: absX,
      y: absYTop - absHeight * 0.9,
      size: fontSize,
      color: rgb(0, 0, 0),
      maxWidth: absWidth,
    })
  })

  const pdfBytes = await pdfDoc.save()
  return pdfBytes
}

