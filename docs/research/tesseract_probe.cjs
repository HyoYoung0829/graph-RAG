/* Run with tesseract.js@7.0.0 installed in an external temporary directory.
   Set NODE_PATH to that directory's node_modules, then pass a local image path.
   The output is diagnostic OCR text, which must be checked against the image. */
const { createWorker } = require("tesseract.js");
const os = require("node:os");
const path = require("node:path");

async function main() {
  const image = process.argv[2];
  if (!image) {
    throw new Error("Usage: node tesseract_probe.cjs <image>");
  }
  const worker = await createWorker("kor+eng", 1, { cachePath: path.join(os.tmpdir(), "rail-ocr-probe") });
  try {
    const result = await worker.recognize(image);
    process.stdout.write(result.data.text);
  } finally {
    await worker.terminate();
  }
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
