/**
 * Generates the CrowdSentinel AI Public Safety Guide PDF.
 *
 * Run from the frontend directory:
 *   node scripts/generate-safety-guide.js
 *
 * Output: frontend/public/public-safety-guide.pdf
 */

import PDFDocument from "pdfkit";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const outputDir = path.resolve(here, "..", "public");
const outputPath = path.join(outputDir, "public-safety-guide.pdf");

const PAGE_WIDTH = 595.28;
const PAGE_HEIGHT = 841.89;
const MARGIN = 50;
const CONTENT_WIDTH = PAGE_WIDTH - MARGIN * 2;
const CONTENT_BOTTOM = 762;

const NAVY = "#0f1b2d";
const NAVY_SOFT = "#16263d";
const ACCENT = "#2f9e6f";
const AMBER = "#b45309";
const AMBER_TEXT = "#8a4b12";
const INK = "#1f2937";
const MUTED = "#64748b";
const RULE = "#e2e8f0";

fs.mkdirSync(outputDir, { recursive: true });

const doc = new PDFDocument({
  size: "A4",
  margin: MARGIN,
  bufferPages: true,
  info: {
    Title: "CrowdSentinel AI — Public Safety Guide",
    Author: "CrowdSentinel AI",
    Subject: "Practical crowd safety guidance for event attendees",
    Keywords: "crowd safety, event safety, emergency preparedness, public guide",
  },
});

const stream = fs.createWriteStream(outputPath);
doc.pipe(stream);

/* ----------------------------------------------------------------------------
 * Layout helpers
 * ------------------------------------------------------------------------- */

let y = 0;
let pageCount = 1;
const sectionPages = {};

function newPage() {
  doc.addPage();
  pageCount += 1;
  y = 66;
  return pageCount;
}

function ensure(space) {
  if (y + space > CONTENT_BOTTOM) newPage();
}

function paragraph(text, options = {}) {
  const { size = 10, bold = false, color = INK, gap = 8, lineGap = 3 } = options;
  doc.font(bold ? "Helvetica-Bold" : "Helvetica").fontSize(size).fillColor(color);
  const height = doc.heightOfString(text, { width: CONTENT_WIDTH, lineGap });
  ensure(height);
  doc.text(text, MARGIN, y, { width: CONTENT_WIDTH, lineGap, align: "left" });
  y += height + gap;
}

function subheading(text) {
  doc.font("Helvetica-Bold").fontSize(10.5).fillColor(NAVY);
  const height = doc.heightOfString(text, { width: CONTENT_WIDTH });
  ensure(height + 6);
  doc.text(text, MARGIN, y, { width: CONTENT_WIDTH });
  y += height + 5;
}

function bullet(text, options = {}) {
  const size = options.size || 10;
  const indent = 16;
  const width = CONTENT_WIDTH - indent;
  doc.font("Helvetica").fontSize(size).fillColor(INK);
  const height = doc.heightOfString(text, { width, lineGap: 3 });
  ensure(height);
  doc.circle(MARGIN + 4, y + 5.2, 1.8).fill(ACCENT);
  doc.fillColor(INK).font("Helvetica").fontSize(size).text(text, MARGIN + indent, y, { width, lineGap: 3 });
  y += height + 4.5;
}

function checkItem(text) {
  const indent = 18;
  const width = CONTENT_WIDTH - indent;
  doc.font("Helvetica").fontSize(10).fillColor(INK);
  const height = doc.heightOfString(text, { width, lineGap: 3 });
  ensure(height);
  doc.rect(MARGIN + 1, y + 2.2, 7.5, 7.5).strokeColor("#94a3b8").lineWidth(0.8).stroke();
  doc.fillColor(INK).font("Helvetica").fontSize(10).text(text, MARGIN + indent, y, { width, lineGap: 3 });
  y += height + 4.5;
}

function notice(text) {
  const width = CONTENT_WIDTH - 40;
  doc.font("Helvetica").fontSize(9.5);
  const textHeight = doc.heightOfString(text, { width, lineGap: 2.5 });
  const boxHeight = textHeight + 34;
  ensure(boxHeight + 12);

  const top = y;
  doc.save();
  doc.rect(MARGIN, top, CONTENT_WIDTH, boxHeight).fill("#fdf6ec");
  doc.rect(MARGIN, top, 3.5, boxHeight).fill(AMBER);
  doc.font("Helvetica-Bold").fontSize(8).fillColor(AMBER)
    .text("IMPORTANT NOTICE", MARGIN + 16, top + 11, { characterSpacing: 1.2, lineBreak: false });
  doc.font("Helvetica").fontSize(9.5).fillColor(AMBER_TEXT)
    .text(text, MARGIN + 16, top + 25, { width, lineGap: 2.5 });
  doc.restore();

  y = top + boxHeight + 14;
}

function closingPanel(title, text) {
  const width = CONTENT_WIDTH - 48;
  doc.font("Helvetica").fontSize(10);
  const textHeight = doc.heightOfString(text, { width, lineGap: 3 });
  const boxHeight = textHeight + 58;
  ensure(boxHeight + 12);

  const top = y;
  doc.save();
  doc.roundedRect(MARGIN, top, CONTENT_WIDTH, boxHeight, 5).fill(NAVY);
  doc.rect(MARGIN, top, 3.5, boxHeight).fill(ACCENT);
  doc.font("Helvetica-Bold").fontSize(8).fillColor(ACCENT)
    .text(title, MARGIN + 24, top + 18, { characterSpacing: 1.4, lineBreak: false });
  doc.font("Helvetica").fontSize(10).fillColor("#e2e8f0")
    .text(text, MARGIN + 24, top + 35, { width, lineGap: 3 });
  doc.restore();

  y = top + boxHeight + 14;
}

function emergencyStrip() {
  const boxHeight = 64;
  ensure(boxHeight + 10);

  const top = y;
  doc.save();
  doc.roundedRect(MARGIN, top, CONTENT_WIDTH, boxHeight, 4).fill("#fdf6ec");
  doc.rect(MARGIN, top, 3.5, boxHeight).fill(AMBER);
  doc.font("Helvetica-Bold").fontSize(8).fillColor(AMBER)
    .text("IN AN EMERGENCY", MARGIN + 16, top + 11, { characterSpacing: 1.2, lineBreak: false });
  doc.font("Helvetica-Bold").fontSize(9).fillColor(AMBER_TEXT)
    .text("UK 999   ·   US / Canada 911   ·   EU 112   ·   Australia 000", MARGIN + 16, top + 25, { lineBreak: false });
  doc.font("Helvetica").fontSize(8.5).fillColor(AMBER_TEXT)
    .text("Also alert the nearest steward, security officer or event staff member. CrowdSentinel AI is not an emergency service.", MARGIN + 16, top + 41, { width: CONTENT_WIDTH - 32, lineGap: 2 });
  doc.restore();

  y = top + boxHeight + 10;
}

function startSection(number, title) {
  newPage();
  sectionPages[number] = pageCount;

  doc.font("Helvetica-Bold").fontSize(8.5).fillColor(ACCENT)
    .text(`SECTION ${String(number).padStart(2, "0")}`, MARGIN, y, { characterSpacing: 1.6, lineBreak: false });
  y += 16;

  doc.font("Helvetica-Bold").fontSize(20).fillColor(NAVY);
  const titleHeight = doc.heightOfString(title, { width: CONTENT_WIDTH });
  doc.text(title, MARGIN, y, { width: CONTENT_WIDTH });
  y += titleHeight + 10;

  doc.moveTo(MARGIN, y).lineTo(MARGIN + 72, y).lineWidth(2.5).strokeColor(ACCENT).stroke();
  y += 18;
}

/* ----------------------------------------------------------------------------
 * Content
 * ------------------------------------------------------------------------- */

const sections = [
  {
    number: 1,
    title: "Introduction to Crowd Safety",
    intro: [
      "Crowds are a normal and often enjoyable part of public life. Concerts, festivals, sporting events, religious gatherings and celebrations bring people together. But when large numbers of people occupy a confined space, the dynamics of movement change. Understanding how crowds behave — and knowing how to protect yourself and those around you — can make the difference between an enjoyable day and a dangerous situation.",
      "This guide offers practical, evidence-based advice for anyone attending a crowded event. It is written to be read before you go and remembered while you are there. The principles apply to concerts, stadiums, festivals, parades, pilgrimages, busy shopping districts and any other setting where many people gather in one place.",
    ],
    blocks: [
      {
        heading: "Key principles",
        bullets: [
          "Awareness — stay alert to your surroundings and to the movement of the people around you.",
          "Preparation — plan ahead: know the venue, the exits and a meeting point.",
          "Calm action — in dense crowds, move steadily and avoid sudden changes of direction.",
          "Communication — agree on meeting points with your group in case you become separated.",
          "Respect — follow instructions from event staff and emergency services at all times.",
        ],
      },
    ],
    notice:
      "CrowdSentinel AI is a research and demonstration platform. Its crowd indicators (density estimates, movement patterns and spatial concentration) are experimental and illustrative. They are not emergency declarations, predictions or substitutes for trained human judgement. Always follow instructions from authorised event personnel, venue staff and emergency services.",
  },
  {
    number: 2,
    title: "Before Attending an Event",
    intro: ["A little preparation significantly improves both your safety and your enjoyment."],
    blocks: [
      {
        heading: "Research the venue",
        bullets: [
          "Look up the venue layout online and locate entrances, exits, first aid stations and toilets.",
          "Check the organiser's website for safety information, prohibited items and entry times.",
          "Note the venue capacity and expected attendance — larger crowds call for greater vigilance.",
        ],
      },
      {
        heading: "Plan your journey",
        bullets: [
          "Arrive early to avoid last-minute rushes at the entrances.",
          "Identify public transport options and parking locations, and have a backup plan.",
          "Agree on a meeting point with your group in case you are separated — choose a landmark, not a crowded entrance.",
        ],
      },
      {
        heading: "Dress and pack wisely",
        bullets: [
          "Wear comfortable, closed-toe shoes with good grip. Avoid flip-flops and high heels.",
          "Dress in layers for changing weather and bring a waterproof layer if you will be outdoors.",
          "Carry only essentials: a small bag with water, your phone, ID and any medication you need.",
          "Avoid large backpacks, which can catch on others or obstruct movement in dense areas.",
        ],
      },
      {
        heading: "Communicate with your group",
        bullets: [
          "Share contact numbers and make sure phones are charged — consider a portable charger.",
          "Agree on a check-in time and a secondary meeting point away from the main exits.",
          "If you are attending with children, write your phone number on a wristband or on a card in their pocket.",
        ],
      },
    ],
  },
  {
    number: 3,
    title: "Understanding Crowd Movement and Density",
    intro: [
      "Crowd density is measured in people per square metre. As density rises, individual movement becomes more restricted and the crowd begins to behave as a fluid mass rather than as a collection of individuals.",
    ],
    blocks: [
      {
        heading: "What different densities feel like",
        bullets: [
          "1–2 people/m² (low): comfortable walking space; you can stop or change direction easily.",
          "3–4 people/m² (moderate): walking speed drops, accidental contact is frequent, and your choice of path is limited.",
          "5 people/m² (high): movement is slow and constrained. You move with the crowd rather than independently, and stopping is difficult.",
          "6+ people/m² (very high / critical): movement is almost impossible. You may be carried by the crowd, and the risk of falls and compressive asphyxia rises sharply.",
        ],
      },
      {
        heading: "Warning signs of dangerous density",
        bullets: [
          "You cannot lift your arms freely to chest height.",
          "You are touching people on two or more sides at the same time.",
          "The crowd sways or surges involuntarily — you are moved without choosing to step.",
          "People around you are showing discomfort, anxiety or difficulty breathing.",
          "Movement stops completely for more than a few seconds in a dense area.",
        ],
      },
    ],
    notice:
      "CrowdSentinel AI provides experimental crowd density indicators based on video analysis. These are illustrative estimates, not certified measurements. They should inform awareness, not replace direct observation or official guidance.",
  },
  {
    number: 4,
    title: "Safe Movement Through Crowded Pathways",
    intro: ["Moving through a crowd calls for different techniques from walking in open space."],
    blocks: [
      {
        heading: "Do",
        bullets: [
          "Move with the flow, even if it is not your preferred route.",
          "Keep your arms close to your body and your hands up near your chest to protect your ribcage and breathing space.",
          "Take short, steady steps and plant your feet firmly to stay balanced.",
          "If you need to cross the flow, wait for a natural gap and move diagonally rather than perpendicularly.",
          "Use the edges of corridors and walkways, where density is often lower.",
        ],
      },
      {
        heading: "Do not",
        bullets: [
          "Do not push, shove or force your way through — this creates pressure waves that can knock people over.",
          "Do not run; running in a dense crowd causes falls and panic.",
          "Do not stop suddenly; the person behind you may not be able to stop in time.",
          "Do not lean on barriers or railings, which may give way under collective pressure.",
          "Do not bend down to pick up dropped items — you may not be able to stand up again.",
        ],
      },
      {
        heading: "Navigating bottlenecks: gates, stairways and corridors",
        bullets: [
          "Approach calmly and do not rush the choke point.",
          "If the queue is dense, wait for a pulse of movement instead of pressing forward continuously.",
          "On stairs, hold the handrail if one is available and keep one hand free for balance.",
          "If you fall or stumble, protect your head, try to get up immediately, or curl up to protect your airway.",
        ],
      },
    ],
    notice:
      "These techniques are general guidance. In an actual emergency, follow the specific instructions of event staff, security and emergency services.",
  },
  {
    number: 5,
    title: "Recognising Potentially Concerning Crowd Conditions",
    intro: [
      "Not every dense crowd is dangerous, but particular patterns indicate rising risk. Trust your instincts — if something feels wrong, it often is.",
    ],
    blocks: [
      {
        heading: "Physical indicators",
        bullets: [
          "Involuntary swaying or surging of the crowd mass.",
          "People lifting their feet off the ground because there is no space to place them.",
          "Continuous contact with several people on all sides.",
          "Inability to turn your head or torso more than a few degrees.",
          "Audible distress — people saying they cannot breathe, asking for space or calling for help.",
        ],
      },
      {
        heading: "Behavioural indicators",
        bullets: [
          "People pushing against the flow to escape the density.",
          "Climbing on barriers, fences or structures to gain space or visibility.",
          "Aggressive behaviour — shouting, shoving or fighting for position.",
          "Groups forming tight clusters to protect children, older people or each other.",
        ],
      },
      {
        heading: "Environmental indicators",
        bullets: [
          "Blocked or locked exits, or barriers redirecting flow into narrower spaces.",
          "Sudden lighting changes, loud noises or pyrotechnics that cause a startle response.",
          "Weather changes — rain making surfaces slippery, wind affecting temporary structures.",
          "Announcements of delays, cancellations or over-capacity warnings.",
        ],
      },
      {
        heading: "What to do if you notice these signs",
        bullets: [
          "Stay calm — panic spreads faster than danger.",
          "Move diagonally toward the edge of the crowd if there is space to do so.",
          "Alert those around you calmly: “There is more space over there.”",
          "If you cannot move, protect your airway by keeping your hands up and creating space around your chest.",
          "Tell the nearest steward, security officer or event staff member immediately.",
        ],
      },
    ],
    notice:
      "CrowdSentinel AI's abnormal flow analysis and spatial concentration indicators are experimental tools for venue operators. They do not predict stampedes, diagnose panic or replace real-time human observation. Public indicators are committee-approved and illustrative only.",
  },
  {
    number: 6,
    title: "What to Do When Movement Becomes Difficult",
    intro: [
      "If you find yourself in a crowd so dense that you cannot move freely, your priority is to protect your airway and stay on your feet.",
    ],
    blocks: [
      {
        heading: "Immediate actions",
        bullets: [
          "Create breathing space: cross your arms in front of your chest with your hands on your shoulders and your elbows out. This forms a small rigid frame around your ribcage.",
          "Keep your knees slightly unlocked and widen your stance for stability. Lean slightly forward to counter pressure from behind.",
          "Breathe steadily and shallowly if your chest cannot expand fully, and never hold your breath.",
          "If you are pushed, move with the pressure rather than resisting it, until you reach an edge or an opening.",
          "Help those near you — if someone falls, do everything you can to get them up immediately. A fallen person in a dense crowd is at extreme risk.",
          "If you fall, curl onto your side, protect your head with your arms and try to get up at once. If you cannot, stay curled and protect your airway.",
        ],
      },
      {
        heading: "Helping others",
        bullets: [
          "If someone says they cannot breathe, create space around them immediately and use your body to shield them.",
          "Pass messages forward calmly: “Medical emergency ahead — please make space.”",
          "Do not try to lift someone alone in a dense crowd, or you may both fall. Coordinate with the people around you.",
        ],
      },
    ],
    notice:
      "These are general safety techniques. In a medical emergency, contact event medical staff or emergency services immediately. CrowdSentinel AI does not diagnose medical conditions or emergencies.",
  },
  {
    number: 7,
    title: "Keeping Children and Family Members Together",
    intro: [
      "Children and vulnerable adults are at higher risk in crowds because of their size, limited visibility and reduced ability to navigate dense movement.",
    ],
    blocks: [
      {
        heading: "Before the event",
        bullets: [
          "Dress children in bright, distinctive clothing — matching colours for your group help you spot one another.",
          "Write your phone number on a wristband, on a card in a pocket or as a temporary tattoo on their arm.",
          "Take a photo of your child on the day so you can describe their clothing and hairstyle accurately.",
          "Teach children your full name and phone number, and practise what to do if you become separated.",
        ],
      },
      {
        heading: "During the event",
        bullets: [
          "Hold hands or use a wrist link for young children, and do not let go in dense areas.",
          "Carry small children in crowded sections, using a carrier that keeps them visible at chest level.",
          "Assign one adult to each child in very dense crowds, and use a buddy system for older children.",
          "Keep children away from the front of stages, from barriers and from crush zones.",
        ],
      },
      {
        heading: "If you become separated",
        bullets: [
          "Stay where you are rather than running to search — the other person may return to your last location.",
          "Alert the nearest steward, security officer or event staff immediately and give a clear description.",
          "Agree on a lost-person meeting point in advance, such as the first aid station or information desk.",
          "Teach children to approach uniformed staff — security, police or event crew — and not strangers.",
        ],
      },
    ],
    notice:
      "CrowdSentinel AI does not track individuals or families. Its density and movement indicators are aggregate and anonymous. It does not use facial recognition or persistent identity tracking; privacy by design is a core principle. Always maintain direct supervision of children and vulnerable people.",
  },
  {
    number: 8,
    title: "Staying Aware of Exits and Designated Pathways",
    intro: [
      "Knowing where the exits are — and which ones are usable — is one of the most important safety habits you can develop.",
    ],
    blocks: [
      {
        heading: "On arrival",
        bullets: [
          "Locate at least three exits: your entry point, the nearest alternative and one on the opposite side of the venue.",
          "Check that exits are clearly marked, unobstructed and unlocked. Report any blocked exit to staff immediately.",
          "Identify the designated pathways, walkways and evacuation routes shown on venue maps or signage.",
          "Note the location of first aid stations, information desks and assembly points.",
        ],
      },
      {
        heading: "During the event",
        bullets: [
          "Re-orient yourself periodically — crowds can shift your sense of direction.",
          "If you move to a new area, such as closer to the stage, identify your nearest exits again.",
          "Keep a mental map of the route back to your chosen meeting point.",
        ],
      },
      {
        heading: "What makes an exit usable",
        bullets: [
          "It is clearly signed and illuminated, even in daylight.",
          "It is unobstructed — no barriers, equipment, vehicles or crowds blocking the path.",
          "It is wide enough for the expected flow; single doors are bottlenecks, so prefer wide gates.",
          "It leads to a safe area rather than a confined alley, a locked courtyard or a hazard.",
        ],
      },
      {
        heading: "If your nearest exit becomes blocked",
        bullets: [
          "Stay calm and do not run toward the blockage.",
          "Move calmly toward your next nearest exit — the one you identified on arrival.",
          "Follow staff directions, since they may know of exits you do not.",
          "If every exit is blocked, move to the safest open space and await instructions from emergency services.",
        ],
      },
    ],
    notice:
      "CrowdSentinel AI does not control venue exits or pathways. Venue safety infrastructure is the responsibility of the event organiser and the venue operator.",
  },
  {
    number: 9,
    title: "Weather-Related Precautions",
    intro: ["Weather can change crowd conditions rapidly. Rain, heat, wind and cold each create specific risks."],
    blocks: [
      {
        heading: "Rain and wet conditions",
        bullets: [
          "Surfaces become slippery: wear shoes with good tread and avoid smooth soles.",
          "Density can rise suddenly as people seek shelter — watch for surges toward covered areas.",
          "Electrical equipment and temporary structures may become hazardous; avoid metal structures during lightning.",
          "Wet clothing adds weight and reduces mobility, so bring a waterproof layer.",
        ],
      },
      {
        heading: "Heat and sun",
        bullets: [
          "Stay hydrated by drinking water regularly, not only when you feel thirsty.",
          "Seek shade periodically and wear a hat and sunscreen of SPF 30 or higher.",
          "Watch for the signs of heat exhaustion: dizziness, nausea, headache, a rapid pulse and confusion.",
          "Children and older people are more vulnerable, so monitor them closely.",
        ],
      },
      {
        heading: "Wind",
        bullets: [
          "Temporary structures such as tents, barriers and signage can become unstable, so keep your distance.",
          "Wind chill lowers the effective temperature — dress in layers.",
          "Dust and debris can affect visibility and breathing; consider a mask in dry, windy conditions.",
        ],
      },
      {
        heading: "Cold",
        bullets: [
          "The risk of hypothermia rises with wind and wet clothing; keep moving to maintain circulation.",
          "Crowds may press together more tightly for warmth, so monitor density levels.",
          "Ice on walkways and stairs is hazardous — use handrails and take short steps.",
        ],
      },
      {
        heading: "CrowdSentinel environmental awareness",
        bullets: [
          "CrowdSentinel AI integrates experimental weather data for venue operators.",
          "Public weather advisories are committee-reviewed and illustrative only.",
          "Always check official forecasts and follow venue-specific guidance.",
        ],
      },
    ],
    notice:
      "Environmental advisories use experimental third-party weather data and are subject to availability, latency and accuracy limits. Always verify conditions with official meteorological services.",
  },
  {
    number: 10,
    title: "Emergency Preparedness and Contacting Authorised Officials",
    intro: ["In an emergency, seconds matter. Knowing who to contact and how can save lives."],
    blocks: [
      {
        heading: "Before the event",
        bullets: [
          "Save the local emergency number in your phone (for example 999 in the UK, 911 in the US and Canada, 112 in the EU, 000 in Australia).",
          "Note the location of the medical tent and the security office.",
          "If you have a medical condition, wear a medical ID and carry the medication you need.",
        ],
      },
      {
        heading: "During an emergency",
        bullets: [
          "Assess: is anyone in immediate danger? Is there fire, structural collapse or violence?",
          "Alert: contact the nearest steward, security officer or event staff first — they can coordinate faster than external services.",
          "Call: if life is in danger, call emergency services directly and give the location, the nature of the emergency and the number of people involved.",
          "Assist: provide first aid if you are trained; if not, clear space for responders and follow their instructions.",
        ],
      },
      {
        heading: "What to tell emergency services",
        bullets: [
          "The venue name and the exact area, for example “Main arena, Section C, near Gate 3”.",
          "The type of emergency: medical, fire, structural or security.",
          "The number of people affected and how severe their condition appears.",
          "Any hazards responders should know about, such as chemicals, electricity or structural damage.",
        ],
      },
    ],
    notice:
      "CrowdSentinel AI is not an emergency alert system. It does not contact emergency services, trigger alarms or initiate evacuations. Always contact emergency services directly in an emergency.",
  },
  {
    number: 11,
    title: "Following Announcements and Official Instructions",
    intro: [
      "When crowd conditions change, official instructions from authorised personnel are your primary guide. Personal judgement matters, but coordinated action saves lives.",
    ],
    blocks: [
      {
        heading: "Sources of official information",
        bullets: [
          "Public address announcements — listen carefully even when background noise is high.",
          "Event staff, stewards and security personnel in identifiable uniforms.",
          "Police, fire and ambulance personnel on site.",
          "The official event app or social media channels, once you have verified that the account is genuine.",
          "Digital signage and information boards within the venue.",
        ],
      },
      {
        heading: "How to respond",
        bullets: [
          "Stop what you are doing and listen when an announcement begins.",
          "Do not speculate or spread rumours — share only what you have heard from official sources.",
          "If you are told to move, do so calmly and in the direction indicated.",
          "If you are told to stay put, remain where you are unless you are in immediate danger.",
          "Help others understand the instructions, for example by translating for non-native speakers or assisting people with hearing difficulties.",
        ],
      },
      {
        heading: "When instructions seem unclear or conflicting",
        bullets: [
          "Prioritise immediate safety: if you are in danger, move to safety first.",
          "Ask the nearest uniformed official for clarification.",
          "Do not follow crowd movement that contradicts official instructions — crowds can be wrong.",
          "Report confusion to staff so that they can clarify the announcements.",
        ],
      },
    ],
    notice:
      "CrowdSentinel AI does not issue instructions, announcements or evacuation orders. Its indicators are for venue committee awareness only. Public safety decisions rest with event organisers and emergency services.",
  },
  {
    number: 12,
    title: "Visitor Safety Checklist",
    intro: ["Use this checklist before you leave, when you arrive and during the event."],
    checklist: [
      {
        heading: "Before you leave home",
        items: [
          "Checked the event website for safety information, prohibited items and entry times.",
          "Located the venue exits, first aid points and meeting points on a map.",
          "Agreed a meeting point and a backup with your group.",
          "Shared contact numbers and charged your phone, with a portable charger packed.",
          "Wearing comfortable, closed-toe shoes with good grip.",
          "Dressed for the weather: layers, waterproof, hat and sunscreen as needed.",
          "Carrying only essentials: ID, phone, water, medication and a card or cash.",
          "Given children ID bearing your phone number, in a wristband, card or pocket.",
          "Taken a photo of your children in the day's outfit.",
          "Saved the emergency number in your phone and packed any medical ID you need.",
        ],
      },
      {
        heading: "On arrival at the venue",
        items: [
          "Identified at least three exits: entry, nearest alternative and the opposite side.",
          "Checked that the exits are unobstructed and clearly marked.",
          "Located the first aid station, information desk and assembly point.",
          "Noted the venue layout, including pathways, barriers, crush zones and the stage front.",
          "Agreed a lost-person meeting point with your group.",
          "Briefed children: “If you get lost, find a uniformed steward or police officer.”",
        ],
      },
      {
        heading: "During the event",
        items: [
          "Staying aware of crowd density around you — can you move your arms freely?",
          "Moving with the flow, without pushing, running or stopping suddenly.",
          "Keeping your arms near your chest for breathing space in dense areas.",
          "Periodically re-locating your nearest exit and meeting point.",
          "Listening for announcements and following official instructions calmly.",
          "Checking on your group regularly, by eye contact or at agreed times.",
          "Staying hydrated, seeking shade in heat and watching for slippery surfaces in rain.",
        ],
      },
      {
        heading: "If something goes wrong",
        breakBefore: true,
        items: [
          "Stay calm — panic spreads faster than danger.",
          "Protect your airway: hands up and create space around your chest.",
          "Move diagonally toward the edge of the crowd if there is space.",
          "Help anyone who falls and get them up immediately.",
          "Alert the nearest steward or security officer about any concern.",
          "Call emergency services (999, 911, 112 or 000) if life is in danger.",
          "Give a clear location: venue name, section and the nearest gate or landmark.",
          "Follow official instructions rather than crowd rumours.",
        ],
      },
    ],
    closing: {
      title: "KEEP THIS GUIDE WITH YOU",
      text: "Save the PDF to your phone before you travel, share the meeting point and check-in time with everyone in your group, and agree what you will do if you become separated.",
    },
  },
];

const disclaimers = [
  {
    heading: "1. Research and demonstration platform",
    body: "CrowdSentinel AI is a research and demonstration platform. Its crowd density estimates, spatial concentration analysis, abnormal flow detection and environmental indicators are experimental. They are not certified measurements, emergency alerts or operational safety systems, and are provided for illustrative and awareness purposes only.",
  },
  {
    heading: "2. No emergency authority",
    body: "CrowdSentinel AI has no authority to declare emergencies, order evacuations, contact emergency services or issue safety instructions. All emergency decisions rest with event organisers, venue operators and the statutory emergency services — police, fire and ambulance.",
  },
  {
    heading: "3. No prediction or diagnosis",
    body: "CrowdSentinel AI does not predict stampedes, crowd crushes or panic. It does not diagnose medical conditions, panic states or behavioural emergencies. Its indicators are based on video analysis and experimental algorithms that may be inaccurate, incomplete or delayed.",
  },
  {
    heading: "4. Not a substitute for professional judgement",
    body: "This guide and the indicators produced by CrowdSentinel AI do not replace the expertise of trained event staff, security professionals, medical personnel or emergency services. Always defer to instructions from authorised event personnel and emergency services.",
  },
  {
    heading: "5. No individual tracking",
    body: "CrowdSentinel AI analyses aggregate crowd patterns. It does not identify, track or monitor individuals. It does not use facial recognition or persistent identity tracking. Privacy by design is a core principle.",
  },
  {
    heading: "6. Experimental indicators",
    body: "Publicly displayed CrowdSentinel indicators, including crowd status, density levels and movement patterns, are committee-approved and illustrative. They are derived from sampled video frames and experimental analysis, may not reflect real-time conditions, and should not be relied upon for personal safety decisions.",
  },
  {
    heading: "7. Weather and environmental data",
    body: "Environmental advisories integrate experimental weather data from third-party providers. They are subject to provider availability, latency and accuracy limitations. Always verify conditions with official meteorological services.",
  },
  {
    heading: "8. Limitation of liability",
    body: "CrowdSentinel AI, its developers and operators accept no liability for decisions made on the basis of this guide or its indicators. Attendees are responsible for their own safety and should exercise personal judgement, follow official instructions and contact emergency services directly when needed.",
  },
];

/* ----------------------------------------------------------------------------
 * Cover page
 * ------------------------------------------------------------------------- */

doc.rect(0, 0, PAGE_WIDTH, PAGE_HEIGHT).fill(NAVY);
doc.rect(0, 0, PAGE_WIDTH, 8).fill(ACCENT);
doc.save();
doc.circle(PAGE_WIDTH - 40, 150, 165).fill(NAVY_SOFT);
doc.circle(PAGE_WIDTH - 150, 700, 110).fill("#13202f");
doc.restore();

doc.font("Helvetica-Bold").fontSize(10).fillColor(ACCENT)
  .text("CROWDSENTINEL AI", MARGIN, 92, { characterSpacing: 3.2, lineBreak: false });

doc.font("Helvetica-Bold").fontSize(46).fillColor("#ffffff")
  .text("Public Safety", MARGIN, 210, { width: 400, lineGap: 2 });
doc.font("Helvetica-Bold").fontSize(46).fillColor("#ffffff")
  .text("Guide", MARGIN, 264, { width: 400 });

doc.rect(MARGIN, 340, 84, 4).fill(ACCENT);

doc.font("Helvetica").fontSize(14).fillColor("#cbd5e1")
  .text("Practical guidance for staying safe at crowded events", MARGIN, 372, { width: 360, lineGap: 4 });

doc.font("Helvetica").fontSize(10.5).fillColor("#94a3b8")
  .text(
    "Crowd behaviour, personal preparation, emergency response and weather precautions — written for anyone attending a concert, festival, stadium event or public gathering.",
    MARGIN,
    430,
    { width: 360, lineGap: 5 }
  );

doc.font("Helvetica-Bold").fontSize(9).fillColor("#e2e8f0")
  .text("VERSION 1.0", MARGIN, 690, { characterSpacing: 1.6, lineBreak: false });
doc.font("Helvetica").fontSize(9).fillColor("#94a3b8")
  .text("November 2026 · Prepared for event attendees and venue operators", MARGIN, 708, {
    width: 420,
    lineBreak: false,
  });

/* ----------------------------------------------------------------------------
 * Table of contents page (entries written after pagination is known)
 * ------------------------------------------------------------------------- */

newPage();
doc.font("Helvetica-Bold").fontSize(8.5).fillColor(ACCENT)
  .text("CONTENTS", MARGIN, y, { characterSpacing: 1.6, lineBreak: false });
y += 16;
doc.font("Helvetica-Bold").fontSize(22).fillColor(NAVY).text("What this guide covers", MARGIN, y, { width: CONTENT_WIDTH });
y += 34;
doc.font("Helvetica").fontSize(10).fillColor(MUTED)
  .text("Twelve short sections, followed by the full disclaimers that apply to CrowdSentinel AI.", MARGIN, y, {
    width: CONTENT_WIDTH,
    lineGap: 3,
  });

/* ----------------------------------------------------------------------------
 * Sections
 * ------------------------------------------------------------------------- */

for (const section of sections) {
  startSection(section.number, section.title);

  for (const text of section.intro || []) paragraph(text);

  for (const block of section.blocks || []) {
    subheading(block.heading);
    for (const item of block.bullets || []) bullet(item);
    y += 8;
  }

  for (const group of section.checklist || []) {
    if (group.breakBefore) newPage();
    subheading(group.heading);
    for (const item of group.items || []) checkItem(item);
    y += 8;
  }

  if (section.closing) {
    y += 10;
    closingPanel(section.closing.title, section.closing.text);
  }

  if (section.notice) notice(section.notice);
}

/* ----------------------------------------------------------------------------
 * Disclaimers
 * ------------------------------------------------------------------------- */

newPage();
const disclaimersPage = pageCount;

doc.font("Helvetica-Bold").fontSize(8.5).fillColor(ACCENT)
  .text("LEGAL AND SAFETY NOTICE", MARGIN, y, { characterSpacing: 1.6, lineBreak: false });
y += 16;
doc.font("Helvetica-Bold").fontSize(20).fillColor(NAVY).text("Important Disclaimers", MARGIN, y, { width: CONTENT_WIDTH });
y += 30;
doc.moveTo(MARGIN, y).lineTo(MARGIN + 72, y).lineWidth(2.5).strokeColor(ACCENT).stroke();
y += 18;

paragraph(
  "This Public Safety Guide is published by CrowdSentinel AI as a general informational resource for event attendees. Please read the following disclaimers carefully.",
  { size: 10, gap: 10 }
);

for (const item of disclaimers) {
  subheading(item.heading);
  paragraph(item.body, { size: 9.3, gap: 7, lineGap: 2.4 });
}

emergencyStrip();

/* ----------------------------------------------------------------------------
 * Table of contents entries (written now that page numbers are known)
 * ------------------------------------------------------------------------- */

const tocEntries = [
  ...sections.map((section) => ({ label: section.title, number: section.number, page: sectionPages[section.number] })),
  { label: "Important Disclaimers", number: 13, page: disclaimersPage },
];

const range = doc.bufferedPageRange();
const tocIndex = range.start + 1;
doc.switchToPage(tocIndex);
doc.save();

let tocY = 190;
for (const entry of tocEntries) {
  doc.font("Helvetica-Bold").fontSize(8.5).fillColor(ACCENT)
    .text(String(entry.number).padStart(2, "0"), MARGIN, tocY + 1.5, { lineBreak: false });
  doc.font("Helvetica-Bold").fontSize(11).fillColor(NAVY)
    .text(entry.label, MARGIN + 34, tocY, { width: 380, lineBreak: false });
  doc.font("Helvetica").fontSize(10).fillColor(MUTED)
    .text(String(entry.page), PAGE_WIDTH - MARGIN - 30, tocY + 1, { width: 30, align: "right", lineBreak: false });

  doc.moveTo(MARGIN, tocY + 17).lineTo(PAGE_WIDTH - MARGIN, tocY + 17)
    .lineWidth(0.5).strokeColor(RULE).stroke();

  tocY += 30;
}

doc.restore();

/* ----------------------------------------------------------------------------
 * Headers and footers on every page except the cover
 * ------------------------------------------------------------------------- */

const bookRange = doc.bufferedPageRange();
const totalPages = bookRange.count;

for (let i = 1; i < bookRange.count; i += 1) {
  doc.switchToPage(bookRange.start + i);
  doc.save();

  doc.font("Helvetica").fontSize(8).fillColor("#94a3b8")
    .text("CROWDSENTINEL AI", MARGIN, 34, { characterSpacing: 1.2, lineBreak: false });
  doc.font("Helvetica").fontSize(8).fillColor("#94a3b8")
    .text(`${i + 1} / ${totalPages}`, PAGE_WIDTH - MARGIN - 60, 34, {
      width: 60,
      align: "right",
      lineBreak: false,
    });

  doc.moveTo(MARGIN, 46).lineTo(PAGE_WIDTH - MARGIN, 46).lineWidth(0.6).strokeColor(RULE).stroke();

  doc.moveTo(MARGIN, 800).lineTo(PAGE_WIDTH - MARGIN, 800).lineWidth(0.6).strokeColor(RULE).stroke();
  doc.font("Helvetica").fontSize(8).fillColor("#94a3b8")
    .text("Public Safety Guide — general information only", MARGIN, 807, { lineBreak: false });

  doc.restore();
}

doc.end();

await new Promise((resolve, reject) => {
  stream.on("finish", resolve);
  stream.on("error", reject);
});

console.log(`PDF generated: ${outputPath}`);
console.log(`Pages: ${totalPages}`);
