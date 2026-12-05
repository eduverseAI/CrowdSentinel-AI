import PDFDocument from "pdfkit";
import fs from "fs";
import path from "path";

const outputDir = path.resolve("public");
const outputPath = path.join(outputDir, "test.pdf");

if (!fs.existsSync(outputDir)) {
  fs.mkdirSync(outputDir, { recursive: true });
}

const doc = new PDFDocument({ size: "A4", margin: 50 });
const stream = fs.createWriteStream(outputPath);
doc.pipe(stream);

doc.fontSize(20).text("Test PDF", 50, 50);
doc.moveDown();
doc.fontSize(12).text("This is a test of pdfkit.");

doc.end();

stream.on("finish", () => {
  console.log("Test PDF generated successfully");
});

stream.on("error", (err) => {
  console.error("Error:", err);
});