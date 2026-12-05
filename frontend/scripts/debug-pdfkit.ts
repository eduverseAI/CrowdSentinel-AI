import PDFDocument from "pdfkit";
import fs from "fs";
import path from "path";

const outputDir = path.resolve("public");
const outputPath = path.join(outputDir, "debug.pdf");

if (!fs.existsSync(outputDir)) {
  fs.mkdirSync(outputDir, { recursive: true });
}

const doc = new PDFDocument({ size: "A4", margin: 50 });
const stream = fs.createWriteStream(outputPath);
doc.pipe(stream);

const brandColor = "#1a1a2e";
const accentColor = "#48bb78";
const mediumGray = "#718096";
const textColor = "#1a202c";

function addHeader(title: string, pageNum: number, totalPages: number) {
  doc.save();
  doc.fontSize(9).fillColor(mediumGray);
  doc.text("CrowdSentinel AI — Public Safety Guide", 50, 30, { align: "left" });
  doc.text(`Page ${pageNum} of ${totalPages}`, 550, 30, { align: "right" });
  doc.moveTo(50, 42).lineTo(545, 42).strokeColor("#e2e8f0").stroke();
  doc.restore();
}

function sectionTitle(title: string, y: number) {
  console.log("sectionTitle called with y:", y);
  doc.fontSize(18).fillColor(brandColor).font("Helvetica-Bold");
  doc.text(title, 50, y);
  doc.moveTo(50, y + 24).lineTo(545, y + 24).strokeColor(accentColor).lineWidth(2).stroke();
  const ret = y + 36;
  console.log("sectionTitle returning:", ret);
  return ret;
}

function bodyText(text: string, y: number, options: { indent?: number; bold?: boolean; size?: number } = {}) {
  console.log("bodyText called with y:", y);
  const { indent = 0, bold = false, size = 11 } = options;
  doc.fontSize(size).fillColor(textColor).font(bold ? "Helvetica-Bold" : "Helvetica");
  const maxWidth = 495 - indent;
  const textHeight = doc.heightOfString(text, { width: maxWidth });
  console.log("bodyText textHeight:", textHeight);
  if (y + textHeight > 720) {
    doc.addPage();
    y = 60;
  }
  doc.text(text, 50 + indent, y, { width: maxWidth, align: "left", lineGap: 4 });
  const ret = y + textHeight + 8;
  console.log("bodyText returning:", ret);
  return ret;
}

function disclaimerBox(text: string, y: number) {
  console.log("disclaimerBox called with y:", y);
  if (y === undefined) {
    console.error("ERROR: y is undefined in disclaimerBox!");
    y = 60;
  }
  doc.save();
  const boxY = y;
  const boxHeight = doc.heightOfString(text, { width: 455 }) + 20;
  doc.roundedRect(50, boxY, 495, boxHeight, 6).fillColor("#fffaf0").fill();
  doc.fillColor("#c05621").fontSize(10).font("Helvetica-Bold");
  doc.text("Important Notice", 60, boxY + 10);
  doc.fillColor("#744210").font("Helvetica").fontSize(10);
  doc.text(text, 60, boxY + 28, { width: 435 });
  doc.restore();
  return boxY + boxHeight + 16;
}

const outputDir = path.resolve("public");
const outputPath = path.join(outputDir, "debug.pdf");

if (!fs.existsSync(outputDir)) {
  fs.mkdirSync(outputDir, { recursive: true });
}

const doc = new PDFDocument({ size: "A4", margin: 50 });
const stream = fs.createWriteStream(path.join("public", "debug.pdf"));
doc.pipe(stream);

const brandColor = "#1a1a2e";
const accentColor = "#48bb78";
const mediumGray = "#718096";
const textColor = "#1a202c";

function addHeader(title: string, pageNum: number, totalPages: number) {
  doc.save();
  doc.fontSize(9).fillColor("#718096");
  doc.text("CrowdSentinel AI — Public Safety Guide", 50, 30, { align: "left" });
  doc.text(`Page ${pageNum} of ${totalPages}`, 550, 30, { align: "right" });
  doc.moveTo(50, 42).lineTo(545, 42).strokeColor("#e2e8f0").stroke();
  doc.restore();
}

let y = 60;
let pageNum = 3;
doc.addPage();
addHeader("Public Safety Guide", pageNum, 14);
y = sectionTitle("1. Introduction to Crowd Safety", y);

y = bodyText(
  "Crowds are a normal and often enjoyable part of public life — concerts, festivals, sports events, religious gatherings, and celebrations bring people together. However, when large numbers of people gather in a confined space, the dynamics of movement change. Understanding how crowds behave and knowing how to keep yourself and others safe can make the difference between an enjoyable experience and a dangerous situation."
);
y = bodyText(
  "This guide provides practical, evidence-based advice for anyone attending crowded events. It is designed to be read before you go, and remembered while you are there. The principles apply to concerts, stadiums, festivals, parades, religious pilgrimages, shopping centres during peak times, and any situation where many people gather in one place."
);

console.log("About to call disclaimerBox with y:", y);
y = disclaimerBox(
  "CrowdSentinel AI is a research and demonstration platform. Its crowd indicators (density estimates, movement patterns, and spatial concentration) are experimental and illustrative. They are not emergency declarations, predictions, or substitutes for trained human judgement. Always follow instructions from authorised event personnel, venue staff, and emergency services."
);
console.log("After disclaimerBox, y:", y);

y = bodyText("Key principles:", { bold: true, size: 12 });
y = bulletPoint("Awareness: Stay alert to your surroundings and the movement of people around you.");
y = bulletPoint("Preparation: Plan ahead — know the venue, exits, and meeting points.");
y = bulletPoint("Calm action: In dense crowds, move steadily and avoid sudden movements.");
y = bulletPoint("Communication: Agree on meeting points with your group in case you become separated.");
y = bulletPoint("Respect: Follow instructions from event staff and emergency services at all times.");

doc.end();

function sectionTitle(title: string, y: number) {
  console.log("sectionTitle called with y:", y);
  doc.fontSize(18).fillColor("#1a1a2e").font("Helvetica-Bold");
  doc.text(title, 50, y);
  doc.moveTo(50, y + 24).lineTo(545, y + 24).strokeColor("#48bb78").lineWidth(2).stroke();
  const ret = y + 36;
  console.log("sectionTitle returning:", ret);
  return ret;
}

function bodyText(text: string, y: number, options: { indent?: number; bold?: boolean; size?: number } = {}) {
  console.log("bodyText called with y:", y);
  const { indent = 0, bold = false, size = 11 } = options;
  doc.fontSize(size).fillColor("#1a202c").font(bold ? "Helvetica-Bold" : "Helvetica");
  const maxWidth = 495 - indent;
  const textHeight = doc.heightOfString(text, { width: maxWidth });
  console.log("bodyText textHeight:", textHeight);
  if (y + textHeight > 720) {
    doc.addPage();
    y = 60;
  }
  doc.text(text, 50 + indent, y, { width: maxWidth, align: "left", lineGap: 4 });
  const ret = y + textHeight + 8;
  console.log("bodyText returning:", ret);
  return ret;
}

function bulletPoint(text: string, y: number, indent: number = 20) {
  doc.fontSize(11).fillColor("#1a202c").font("Helvetica");
  const bullet = "• ";
  const maxWidth = 495 - indent;
  const textHeight = doc.heightOfString(bullet + text, { width: maxWidth - 10 });
  if (y + textHeight > 720) {
    doc.addPage();
    y = 60;
  }
  doc.text(bullet + text, 50 + indent, y, { width: maxWidth - 10, align: "left", lineGap: 3, indent: 10 });
  return y + textHeight + 6;
}

function disclaimerBox(text: string, y: number) {
  console.log("disclaimerBox called with y:", y);
  if (y === undefined) {
    console.error("ERROR: y is undefined in disclaimerBox!");
    y = 60;
  }
  doc.save();
  const boxY = y;
  const boxHeight = doc.heightOfString(text, { width: 455 }) + 20;
  doc.roundedRect(50, boxY, 495, boxHeight, 6).fillColor("#fffaf0").fill();
  doc.fillColor("#c05621").fontSize(10).font("Helvetica-Bold");
  doc.text("Important Notice", 60, boxY + 10);
  doc.fillColor("#744210").font("Helvetica").fontSize(10);
  doc.text(text, 60, boxY + 28, { width: 435 });
  doc.restore();
  return boxY + boxHeight + 16;
}

function addHeader(title: string, pageNum: number, totalPages: number) {
  doc.save();
  doc.fontSize(9).fillColor("#718096");
  doc.text("CrowdSentinel AI — Public Safety Guide", 50, 30, { align: "left" });
  doc.text(`Page ${pageNum} of ${totalPages}`, 550, 30, { align: "right" });
  doc.moveTo(50, 42).lineTo(545, 42).strokeColor("#e2e8f0").stroke();
  doc.restore();
}

const outputDir = path.resolve("public");
const outputPath = path.join(outputDir, "debug.pdf");

if (!fs.existsSync(outputDir)) {
  fs.mkdirSync(outputDir, { recursive: true });
}

const PDFDocument = require("pdfkit");
const doc2 = new PDFDocument({ size: "A4", margin: 50 });
const stream = fs.createWriteStream(path.join("public", "debug.pdf"));
doc2.pipe(stream);

// We need to use doc2 for the actual drawing
// But our functions use the global `doc` variable
// Let's just use doc2 directly

doc2.end();