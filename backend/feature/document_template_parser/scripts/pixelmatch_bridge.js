const fs = require('fs');
const PNG = require('pngjs').PNG;
const pixelmatch = require('pixelmatch').default || require('pixelmatch');

// Usage: node pixelmatch_bridge.js <img1> <img2> <output_diff> <threshold>

const img1Path = process.argv[2];
const img2Path = process.argv[3];
const diffPath = process.argv[4];
const threshold = parseFloat(process.argv[5] || '0.1');

if (!img1Path || !img2Path || !diffPath) {
    console.error("Usage: node pixelmatch_bridge.js <img1> <img2> <output_diff> [threshold]");
    process.exit(1);
}

let img1 = PNG.sync.read(fs.readFileSync(img1Path));
let img2 = PNG.sync.read(fs.readFileSync(img2Path));

// Resize images to match dimensions (use the smaller of the two)
function resizePNG(src, targetW, targetH) {
    const dst = new PNG({ width: targetW, height: targetH });
    const xRatio = src.width / targetW;
    const yRatio = src.height / targetH;
    for (let y = 0; y < targetH; y++) {
        for (let x = 0; x < targetW; x++) {
            const srcX = Math.min(Math.floor(x * xRatio), src.width - 1);
            const srcY = Math.min(Math.floor(y * yRatio), src.height - 1);
            const srcIdx = (srcY * src.width + srcX) * 4;
            const dstIdx = (y * targetW + x) * 4;
            dst.data[dstIdx]     = src.data[srcIdx];
            dst.data[dstIdx + 1] = src.data[srcIdx + 1];
            dst.data[dstIdx + 2] = src.data[srcIdx + 2];
            dst.data[dstIdx + 3] = src.data[srcIdx + 3];
        }
    }
    return dst;
}

if (img1.width !== img2.width || img1.height !== img2.height) {
    // Resize both to the smaller dimensions for fair comparison
    const targetW = Math.min(img1.width, img2.width);
    const targetH = Math.min(img1.height, img2.height);
    console.warn(`Resizing to ${targetW}x${targetH} (was ${img1.width}x${img1.height} vs ${img2.width}x${img2.height})`);
    if (img1.width !== targetW || img1.height !== targetH) {
        img1 = resizePNG(img1, targetW, targetH);
    }
    if (img2.width !== targetW || img2.height !== targetH) {
        img2 = resizePNG(img2, targetW, targetH);
    }
}

const { width, height } = img1;
const diff = new PNG({ width, height });

const numDiffPixels = pixelmatch(img1.data, img2.data, diff.data, width, height, { threshold });
const totalPixels = width * height;
const diffRatio = numDiffPixels / totalPixels;

fs.writeFileSync(diffPath, PNG.sync.write(diff));

console.log(JSON.stringify({
    mismatchCount: numDiffPixels,
    totalPixels: totalPixels,
    diffRatio: diffRatio,
    ssimScore: 1.0 - diffRatio // Crude approximation of SSIM for now
}));
