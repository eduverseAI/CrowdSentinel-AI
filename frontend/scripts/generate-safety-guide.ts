import PDFDocument from "pdfkit";
import fs from "fs";
import path from "path";

const outputDir = path.resolve("public");
const outputPath = path.join(outputDir, "public-safety-guide.pdf");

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
  doc.fontSize(18).fillColor(brandColor).font("Helvetica-Bold");
  doc.text(title, 50, y);
  doc.moveTo(50, y + 24).lineTo(545, y + 24).strokeColor(accentColor).lineWidth(2).stroke();
  return y + 36;
}

function bodyText(text: string, y: number, options: { indent?: number; bold?: boolean; size?: number } = {}) {
  const { indent = 0, bold = false, size = 11 } = options;
  doc.fontSize(size).fillColor(textColor).font(bold ? "Helvetica-Bold" : "Helvetica");
  const maxWidth = 495 - indent;
  const textHeight = doc.heightOfString(text, { width: maxWidth });
  if (y + textHeight > 720) {
    doc.addPage();
    y = 60;
  }
  doc.text(text, 50 + indent, y, { width: maxWidth, align: "left", lineGap: 4 });
  return y + textHeight + 8;
}

function disclaimerBox(text: string, y: number) {
  if (y === undefined) y = 60;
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

function bulletPoint(text: string, y: number, indent: number = 20) {
  doc.fontSize(11).fillColor(textColor).font("Helvetica");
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

function addHeader(title: string, pageNum: number, totalPages: number) {
  doc.save();
  doc.fontSize(9).fillColor("#718096");
  doc.text("CrowdSentinel AI — Public Safety Guide", 50, 30, { align: "left" });
  doc.text(`Page ${pageNum} of ${totalPages}`, 550, 30, { align: "right" });
  doc.moveTo(50, 42).lineTo(545, 42).strokeColor("#e2e8f0").stroke();
  doc.restore();
}

const outputDir = path.resolve("public");
const outputPath = path.join(outputDir, "public-safety-guide.pdf");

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

y = disclaimerBox(
  "CrowdSentinel AI is a research and demonstration platform. Its crowd indicators (density estimates, movement patterns, and spatial concentration) are experimental and illustrative. They are not emergency declarations, predictions, or substitutes for trained human judgement. Always follow instructions from authorised event personnel, venue staff, and emergency services."
);

y = bodyText("Key principles:", { bold: true, size: 12 });
y = bulletPoint("Awareness: Stay alert to your surroundings and the movement of people around you.");
y = bulletPoint("Preparation: Plan ahead — know the venue, exits, and meeting points.");
y = bulletPoint("Calm action: In dense crowds, move steadily and avoid sudden movements.");
y = bulletPoint("Communication: Agree on meeting points with your group in case you become separated.");
y = bulletPoint("Respect: Follow instructions from event staff and emergency services at all times.");

doc.addPage();
y = 60;
pageNum = 4;
addHeader("Public Safety Guide", pageNum, 14);
y = sectionTitle("2. Before Attending an Event", y);

y = bodyText("A little preparation can significantly improve your safety and enjoyment:");
y = bodyText("Research the venue", { bold: true, size: 12 });
y = bulletPoint("Look up the venue layout online — locate entrances, exits, first aid stations, and toilets.");
y = bulletPoint("Check the event organiser's website for safety information, prohibited items, and entry times.");
y = bulletPoint("Note the venue capacity and expected attendance — larger crowds need more vigilance.");

y = bodyText("Plan your journey", { bold: true, size: 12 });
y = bulletPoint("Arrive early to avoid last-minute rushes at entrances.");
y = bulletPoint("Identify public transport options and parking locations — have a backup plan.");
y = bulletPoint("Agree on a meeting point with your group in case you get separated (choose a landmark, not a crowded entrance).");

y = bodyText("Dress and pack wisely", { bold: true, size: 12 });
y = bulletPoint("Wear comfortable, closed-toe shoes with good grip — avoid flip-flops or high heels.");
y = bulletPoint("Dress in layers for changing weather; bring a waterproof layer if outdoors.");
y = bulletPoint("Carry only essentials — a small bag with water, phone, ID, and any medication.");
y = bulletPoint("Avoid large backpacks that can catch on others or obstruct movement in dense areas.");

y = bodyText("Communicate with your group", { bold: true, size: 12 });
y = bulletPoint("Share contact numbers and ensure phones are charged (consider a portable charger).");
y = bulletPoint("Agree on a check-in time and a secondary meeting point away from main exits.");
y = bulletPoint("If attending with children, write your phone number on their wristband or a card in their pocket.");

doc.addPage();
y = 60;
pageNum = 5;
addHeader("Public Safety Guide", pageNum, 14);
y = sectionTitle("3. Understanding Crowd Movement and Density", y);

y = bodyText(
  "Crowd density is measured in people per square metre. As density increases, individual movement becomes more restricted, and the crowd begins to move as a fluid mass rather than as individuals."
);
y = bodyText("Density levels and what they feel like:", { bold: true, size: 12 });
y = bulletPoint("1–2 people/m² (Low): Comfortable walking space, easy to change direction or stop.");
y = bulletPoint("3–4 people/m² (Moderate): Walking speed reduces; accidental contact with others is frequent; you choose your path but with limited options.");
y = bulletPoint("5 people/m² (High): Movement is slow and constrained; you move with the crowd rather than independently; stopping is difficult.");
y = bulletPoint("6+ people/m² (Very High/Critical): Movement is almost impossible; you are carried by the crowd; risk of falls and compressive asphyxia increases significantly.");

y = bodyText("Warning signs of dangerous density:", { bold: true, size: 12 });
y = bulletPoint("You cannot lift your arms freely to chest height.");
y = bulletPoint("You are touching people on two or more sides simultaneously.");
y = bulletPoint("The crowd sways or surges involuntarily — you are moved without choosing to step.");
y = bulletPoint("People around you are expressing discomfort, anxiety, or difficulty breathing.");
y = bulletPoint("Movement stops completely for more than a few seconds in a dense area.");

y = disclaimerBox(
  "CrowdSentinel AI provides experimental crowd density indicators based on video analysis. These are illustrative estimates, not certified measurements. They should inform awareness, not replace direct observation or official guidance."
);

doc.addPage();
y = 60;
pageNum = 6;
addHeader("Public Safety Guide", pageNum, 14);
y = sectionTitle("4. Safe Movement Through Crowded Pathways", y);

y = bodyText("Moving through a crowd requires different techniques than walking in open space:");
y = bodyText("Do:", { bold: true, size: 12 });
y = bulletPoint("Move with the flow — walk in the same direction as the crowd, even if it's not your preferred route.");
y = bulletPoint("Keep your arms close to your body, hands up near your chest to protect your ribcage and breathing space.");
y = bulletPoint("Take short, steady steps; plant your feet firmly to maintain balance.");
y = bulletPoint("If you need to cross the flow, wait for a natural gap and move diagonally, not perpendicularly.");
y = bulletPoint("Use the edges of corridors or walkways where density is often lower.");

y = bodyText("Don't:", { bold: true, size: 12 });
y = bulletPoint("Don't push, shove, or force your way through — this creates pressure waves that can knock people over.");
y = bulletPoint("Don't run — running in a dense crowd causes falls and panic.");
y = bulletPoint("Don't stop suddenly — the person behind you cannot stop in time.");
y = bulletPoint("Don't lean on barriers or railings — they may give way under collective pressure.");
y = bulletPoint("Don't bend down to pick up dropped items — you may not be able to stand back up.");

y = bodyText("Navigating bottlenecks (gates, stairways, corridors):", { bold: true, size: 12 });
y = bulletPoint("Approach calmly; do not rush the choke point.");
y = bulletPoint("If the queue is dense, wait for a pulse of movement rather than pressing forward continuously.");
y = bulletPoint("On stairs, hold the handrail if available; keep one hand free for balance.");
y = bulletPoint("If you fall or stumble, protect your head and try to get up immediately or curl into a ball protecting your airway.");

y = disclaimerBox(
  "These techniques are general guidance. In an actual emergency, follow the specific instructions of event staff, security, and emergency services."
);

doc.addPage();
y = 60;
pageNum = 7;
addHeader("Public Safety Guide", pageNum, 14);
y = sectionTitle("5. Recognising Potentially Concerning Crowd Conditions", y);

y = bodyText(
  "Not all dense crowds are dangerous, but certain patterns indicate rising risk. Trust your instincts — if something feels wrong, it often is."
);
y = bodyText("Physical indicators:", { bold: true, size: 12 });
y = bulletPoint("Involuntary swaying or surging of the crowd mass.");
y = bulletPoint("People lifting feet off the ground because there is no space to place them.");
y = bulletPoint("Continuous contact with multiple people on all sides.");
y = bulletPoint("Inability to turn your head or torso more than a few degrees.");
y = bulletPoint("Audible distress — people saying they cannot breathe, asking for space, or calling for help.");

y = bodyText("Behavioural indicators:", { bold: true, size: 12 });
y = bulletPoint("People pushing against the flow to escape density.");
y = bulletPoint("Climbing on barriers, fences, or structures to gain space or visibility.");
y = bulletPoint("Aggressive behaviour — shouting, shoving, or fighting for position.");
y = bulletPoint("Groups forming tight clusters (protecting children, elderly, or each other).");

y = bodyText("Environmental indicators:", { bold: true, size: 12 });
y = bulletPoint("Blocked or locked exits; barriers redirecting flow into narrower spaces.");
y = bulletPoint("Sudden lighting changes, loud noises, or pyrotechnics causing startle responses.");
y = bulletPoint("Weather changes — rain making surfaces slippery, wind affecting temporary structures.");
y = bulletPoint("Announcements of delays, cancellations, or over-capacity warnings.");

y = bodyText("What to do if you notice these signs:", { bold: true, size: 12 });
y = bulletPoint("Stay calm — panic spreads faster than danger.");
y = bulletPoint("Move diagonally toward the edge of the crowd if space allows.");
y = bulletPoint("Alert those around you calmly: 'There's more space over there.'");
y = bulletPoint("If you cannot move, protect your airway: keep hands up, create space around your chest.");
y = bulletPoint("Alert the nearest steward, security officer, or event staff member immediately.");

y = disclaimerBox(
  "CrowdSentinel AI's abnormal flow analysis and spatial concentration indicators are experimental tools for venue operators. They do not predict stampedes, diagnose panic, or replace real-time human observation. Public indicators are committee-approved and illustrative only."
);

doc.addPage();
y = 60;
pageNum = 8;
addHeader("Public Safety Guide", pageNum, 14);
y = sectionTitle("6. What to Do When Movement Becomes Difficult", y);

y = bodyText(
  "If you find yourself in a crowd so dense that you cannot move freely, your priority is protecting your airway and staying upright."
);
y = bodyText("Immediate actions:", { bold: true, size: 12 });
y = bulletPoint("Create breathing space: Cross your arms in front of your chest, hands on shoulders, elbows out. This creates a small rigid frame around your ribcage.");
y = bulletPoint("Lock your knees slightly and widen your stance for stability. Lean slightly forward to counter backward pressure.");
y = bulletPoint("Breathe steadily and shallowly if chest expansion is limited. Do not hold your breath.");
y = bulletPoint("If you are pushed, move with the pressure — do not resist. Go with the flow until you find an edge or opening.");
y = bulletPoint("Help those near you: If someone falls, do everything you can to help them up immediately. A fallen person in a dense crowd is at extreme risk.");
y = bulletPoint("If you fall: Curl into a ball on your side, protect your head with your arms, and try to get up instantly. If you cannot, keep curling and protect your airway.");

y = bodyText("Helping others:", { bold: true, size: 12 });
y = bulletPoint("If someone says they cannot breathe, create space around them immediately — use your body to form a shield.");
y = bulletPoint("Pass messages forward calmly: 'Medical emergency ahead — make space.'");
y = bulletPoint("Do not attempt to lift someone alone in a dense crowd — you may both fall. Coordinate with those around you.");

y = disclaimerBox(
  "These are general safety techniques. In a medical emergency, contact event medical staff or emergency services immediately. CrowdSentinel AI does not diagnose medical conditions or emergencies."
);

doc.addPage();
y = 60;
pageNum = 9;
addHeader("Public Safety Guide", pageNum, 14);
y = sectionTitle("7. Keeping Children and Family Members Together", y);

y = bodyText(
  "Children and vulnerable adults are at higher risk in crowds due to their size, limited visibility, and reduced ability to navigate dense movement."
);
y = bodyText("Before the event:", { bold: true, size: 12 });
y = bulletPoint("Dress children in bright, distinctive clothing — consider matching colours for your group.");
y = bulletPoint("Write your phone number on a wristband, card in pocket, or temporary tattoo on their arm.");
y = bulletPoint("Take a photo of your child on the day — shows current clothing and hairstyle.");
y = bulletPoint("Teach children your full name and phone number; practice what to do if separated.");

y = bodyText("During the event:", { bold: true, size: 12 });
y = bulletPoint("Hold hands or use a wrist link for young children — do not let go in dense areas.");
y = bulletPoint("Carry small children in crowded sections; use a carrier that keeps them visible at your chest level.");
y = bulletPoint("Assign one adult per child in very dense crowds; use a buddy system for older children.");
y = bulletPoint("Keep children away from the front of stages, barriers, and crush zones.");

y = bodyText("If separated:", { bold: true, size: 12 });
y = bulletPoint("Stay where you are — do not run searching. The lost person may return to your last location.");
y = bulletPoint("Alert the nearest steward, security, or event staff immediately — give a clear description.");
y = bulletPoint("Agree on a 'lost person' meeting point beforehand (e.g., first aid station, information desk).");
y = bulletPoint("Teach children to approach uniformed staff (security, police, event crew) — not strangers.");

y = disclaimerBox(
  "CrowdSentinel AI does not track individuals or families. Its density and movement indicators are aggregate and anonymous. It does not use facial recognition or persistent identity tracking. Privacy by design is a core principle. Always maintain direct supervision of children and vulnerable persons."
);

doc.addPage();
y = 60;
pageNum = 10;
addHeader("Public Safety Guide", pageNum, 14);
y = sectionTitle("8. Staying Aware of Exits and Designated Pathways", y);

y = bodyText(
  "Knowing where the exits are — and which ones are accessible — is one of the most important safety habits you can develop."
);
y = bodyText("On arrival:", { bold: true, size: 12 });
y = bulletPoint("Locate at least three exits: your entry point, the nearest alternative, and one on the opposite side of the venue.");
y = bulletPoint("Check if exits are clearly marked, unobstructed, and unlocked. Report any blocked exits to staff immediately.");
y = bulletPoint("Identify designated pathways, walkways, and evacuation routes shown on venue maps or signage.");
y = bulletPoint("Note the location of first aid stations, information desks, and assembly points.");

y = bodyText("During the event:", { bold: true, size: 12 });
y = bulletPoint("Periodically re-orient yourself — crowds can shift your sense of direction.");
y = bulletPoint("If you move to a new area (e.g., closer to the stage), re-identify your nearest exits.");
y = bulletPoint("Keep a mental map of your route back to your chosen meeting point.");

y = bodyText("What makes an exit usable:", { bold: true, size: 12 });
y = bulletPoint("Clearly signed and illuminated (even in daylight).");
y = bulletPoint("Unobstructed — no barriers, equipment, vehicles, or crowds blocking the path.");
y = bulletPoint("Wide enough for the expected flow — single doors are bottlenecks; prefer wide gates.");
y = bulletPoint("Leads to a safe area — not into a confined alley, locked courtyard, or hazardous zone.");

y = bodyText("If your nearest exit becomes blocked:", { bold: true, size: 12 });
y = bulletPoint("Stay calm. Do not run toward the blockage.");
y = bulletPoint("Move calmly toward your next nearest exit — you identified it on arrival.");
y = bulletPoint("Follow staff directions — they may know of exits you don't.");
y = bulletPoint("If all exits are blocked, move to the safest open space and await instructions from emergency services.");

y = disclaimerBox(
  "CrowdSentinel AI does not control venue exits or pathways. Venue safety infrastructure is the responsibility of the event organiser and venue operator."
);

doc.addPage();
y = 60;
pageNum = 11;
addHeader("Public Safety Guide", pageNum, 14);
y = sectionTitle("9. Weather-Related Precautions", y);

y = bodyText(
  "Weather can change crowd conditions rapidly. Rain, heat, wind, and cold each create specific risks."
);

y = bodyText("Rain and wet conditions:", { bold: true, size: 12 });
y = bulletPoint("Surfaces become slippery — wear shoes with good tread; avoid smooth-soled shoes.");
y = bulletPoint("Crowd density can increase suddenly as people seek shelter — be aware of sudden surges toward covered areas.");
y = bulletPoint("Electrical equipment and temporary structures may become hazardous — avoid contact with metal structures during lightning.");
y = bulletPoint("Wet clothing adds weight and reduces mobility — bring a waterproof layer.");

y = bodyText("Heat and sun:", { bold: true, size: 12 });
y = bulletPoint("Stay hydrated — drink water regularly, not just when thirsty.");
y = bulletPoint("Seek shade periodically; wear a hat and sunscreen (SPF 30+).");
y = bulletPoint("Watch for heat exhaustion signs: dizziness, nausea, headache, rapid pulse, confusion.");
y = bulletPoint("Children and elderly are more vulnerable — monitor them closely.");

y = bodyText("Wind:", { bold: true, size: 12 });
y = bulletPoint("Temporary structures (tents, barriers, signage) can become unstable — keep distance.");
y = bulletPoint("Wind chill reduces effective temperature — dress in layers.");
y = bulletPoint("Dust and debris can affect visibility and breathing — consider a mask in dry, windy conditions.");

y = bodyText("Cold:", { bold: true, size: 12 });
y = bulletPoint("Hypothermia risk increases with wind and wet clothing — keep moving to maintain circulation.");
y = bulletPoint("Crowds may compress tighter for warmth — monitor density levels.");
y = bulletPoint("Ice on walkways and stairs — use handrails, take short steps.");

y = bodyText("CrowdSentinel environmental awareness:", { bold: true, size: 12 });
y = bulletPoint("CrowdSentinel AI Phase 4G integrates experimental weather data for venue operators.");
y = bulletPoint("Public weather advisories are committee-reviewed and illustrative.");
y = bulletPoint("Always check official weather forecasts and follow venue-specific guidance.");

y = bodyText("10. Emergency Preparedness and Contacting Authorised Officials", { bold: true, size: 18 });
y = bodyText(
  "In an emergency, seconds matter. Knowing who to contact and how can save lives."
);
y = bodyText("Before the event:", { bold: true, size: 12 });
y = bulletPoint("Save the local emergency number (e.g., 999 UK, 911 US, 112 EU, 000 Australia) in your phone.");
y = bulletPoint("Note the event's medical tent location and security office location.");
y = bulletPoint("If you have a medical condition, wear a medical ID and carry necessary medication.");

y = bodyText("During an emergency:", { bold: true, size: 12 });
y = bulletPoint("Assess: Is anyone in immediate danger? Is there fire, structural collapse, or violence?");
y = bulletPoint("Alert: Contact the nearest steward, security officer, or event staff first — they can coordinate faster than external services.");
y = bulletPoint("Call: If life is in danger, call emergency services directly. Give: location (venue name, area), nature of emergency, number of people involved.");
y = bulletPoint("Assist: If trained, provide first aid. If not, clear space for responders and follow instructions.");

y = bodyText("What to tell emergency services:", { bold: true, size: 12 });
y = bulletPoint("Venue name and exact area (e.g., 'Main arena, Section C, near Gate 3')");
y = bulletPoint("Type of emergency (medical, fire, structural, security)");
y = bulletPoint("Number of people affected and apparent severity");
y = bulletPoint("Any hazards they should know (chemicals, electrical, structural damage)");

y = disclaimerBox(
  "CrowdSentinel AI is not an emergency alert system. It does not contact emergency services, trigger alarms, or initiate evacuations. Always contact emergency services directly in an emergency."
);

doc.addPage();
y = 60;
pageNum = 12;
addHeader("Public Safety Guide", pageNum, 14);
y = sectionTitle("11. Following Announcements and Official Instructions", y);

y = bodyText(
  "In any situation where crowd conditions change, official instructions from authorised personnel are your primary guide. Personal judgement is important, but coordinated action saves lives."
);
y = bodyText("Sources of official information:", { bold: true, size: 12 });
y = bulletPoint("Public address (PA) system announcements — listen carefully, even if background noise is high.");
y = bulletPoint("Event staff, stewards, security personnel in identifiable uniforms.");
y = bulletPoint("Police, fire, and ambulance personnel on site.");
y = bulletPoint("Official event app or social media channels (verify they are official accounts).");
y = bulletPoint("Digital signage and information boards within the venue.");

y = bodyText("How to respond:", { bold: true, size: 12 });
y = bulletPoint("Stop what you are doing and listen when an announcement starts.");
y = bulletPoint("Do not speculate or spread rumours — share only what you heard from official sources.");
y = bulletPoint("If instructed to move, do so calmly and in the direction indicated.");
y = bulletPoint("If instructed to stay put, remain where you are unless you are in immediate danger.");
y = bulletPoint("Help others understand instructions — translate for non-native speakers, assist those with hearing difficulties.");

y = bodyText("When instructions seem unclear or conflicting:", { bold: true, size: 12 });
y = bulletPoint("Prioritise immediate safety: if you are in danger, move to safety first.");
y = bulletPoint("Seek clarification from the nearest uniformed official.");
y = bulletPoint("Do not follow crowd movement if it contradicts official instructions — crowds can be wrong.");
y = bulletPoint("Report confusion to staff so they can clarify announcements.");

y = disclaimerBox(
  "CrowdSentinel AI does not issue instructions, announcements, or evacuation orders. Its indicators are for venue committee awareness only. Public safety decisions rest with event organisers and emergency services."
);

doc.addPage();
y = 60;
pageNum = 13;
addHeader("Public Safety Guide", pageNum, 14);
y = sectionTitle("12. Visitor Safety Checklist", y);

doc.fontSize(12).fillColor(brandColor).font("Helvetica-Bold").text("Before You Leave Home", 50, y);
y += 24;
y = bulletPoint("Checked event website for safety info, prohibited items, and entry times");
y = bulletPoint("Located venue exits, first aid, and meeting points on a map");
y = bulletPoint("Agreed on meeting point and backup with your group");
y = bulletPoint("Shared contact numbers; phones charged (portable charger packed)");
y = bulletPoint("Wearing comfortable, closed-toe shoes with good grip");
y = bulletPoint("Dressed for weather (layers, waterproof, hat, sunscreen as needed)");
y = bulletPoint("Carrying only essentials: ID, phone, water, medication, cash/card");
y = bulletPoint("Children have ID with your phone number (wristband/card/pocket)");
y = bulletPoint("Taken a photo of children in today's outfit");
y = bulletPoint("Emergency number saved in phone; medical ID worn if needed");

y += 12;
doc.fontSize(12).fillColor(brandColor).font("Helvetica-Bold").text("On Arrival at the Venue", 50, y);
y += 24;
y = bulletPoint("Identified at least 3 exits (entry, nearest alternative, opposite side)");
y = bulletPoint("Checked exits are unobstructed and clearly marked");
y = bulletPoint("Located first aid station, information desk, and assembly point");
y = bulletPoint("Noted venue layout — pathways, barriers, crush zones, stage front");
y = bulletPoint("Agreed on a lost-person meeting point with your group");
y = bulletPoint("Briefed children: 'If lost, find a uniformed steward or police officer'");

y += 12;
doc.fontSize(12).fillColor(brandColor).font("Helvetica-Bold").text("During the Event", 50, y);
y += 24;
y = bulletPoint("Stay aware of crowd density around you — can you move arms freely?");
y = bulletPoint("Move with the flow; don't push, run, or stop suddenly");
y = bulletPoint("Keep arms near chest for breathing space in dense areas");
y = bulletPoint("Periodically re-locate your nearest exit and meeting point");
y = bulletPoint("Listen for announcements; follow official instructions calmly");
y = bulletPoint("Check on your group regularly — visual contact or agreed check-ins");
y = bulletPoint("Stay hydrated; seek shade/cooling in heat; watch for slippery surfaces in rain");

y += 12;
doc.fontSize(12).fillColor(brandColor).font("Helvetica-Bold").text("If Something Goes Wrong", 50, y);
y += 24;
y = bulletPoint("Stay calm — panic spreads faster than danger");
y = bulletPoint("Protect your airway: hands up, create space around chest");
y = bulletPoint("Move diagonally toward crowd edge if space allows");
y = bulletPoint("Help anyone who falls — get them up immediately");
y = bulletPoint("Alert nearest steward/security for any concern");
y = bulletPoint("Call emergency services (999/911/112/000) for life-threatening situations");
y = bulletPoint("Give clear location: venue name, section, nearest gate/landmark");
y = bulletPoint("Follow official instructions — do not follow crowd rumours");

doc.addPage();
y = 60;
pageNum = 14;
addHeader("Public Safety Guide", pageNum, 14);
y = sectionTitle("Important Disclaimers", y);

y = bodyText(
  "This Public Safety Guide is published by CrowdSentinel AI as a general informational resource for event attendees. Please read the following disclaimers carefully:"
);

y = bodyText("1. Research and Demonstration Platform", { bold: true, size: 12 });
y = bodyText(
  "CrowdSentinel AI is a research and demonstration platform. Its crowd density estimates, spatial concentration analysis, abnormal flow detection, and environmental indicators are experimental. They are not certified measurements, emergency alerts, or operational safety systems. They are provided for illustrative and awareness purposes only."
);

y = bodyText("2. No Emergency Authority", { bold: true, size: 12 });
y = bodyText(
  "CrowdSentinel AI does not have authority to declare emergencies, order evacuations, contact emergency services, or issue safety instructions. All emergency decisions rest with event organisers, venue operators, and statutory emergency services (police, fire, ambulance)."
);

y = bodyText("3. No Prediction or Diagnosis", { bold: true, size: 12 });
y = bodyText(
  "CrowdSentinel AI does not predict stampedes, crowd crushes, or panic. It does not diagnose medical conditions, panic states, or behavioural emergencies. Its indicators are based on video analysis and experimental algorithms that may be inaccurate, incomplete, or delayed."
);

y = bodyText("4. Not a Substitute for Professional Judgement", { bold: true, size: 12 });
y = bodyText(
  "This guide and CrowdSentinel AI's indicators do not replace the expertise of trained event staff, security professionals, medical personnel, or emergency services. Always defer to instructions from authorised event personnel and emergency services."
);

y = bodyText("5. No Individual Tracking", { bold: true, size: 12 });
y = bodyText(
  "CrowdSentinel AI analyses aggregate crowd patterns. It does not identify, track, or monitor individuals. It does not use facial recognition or persistent identity tracking. Privacy by design is a core principle."
);

y = bodyText("6. Experimental Indicators", { bold: true, size: 12 });
y = bodyText(
  "Publicly displayed CrowdSentinel indicators (crowd status, density levels, movement patterns) are committee-approved and illustrative. They are derived from sampled video frames and experimental analysis. They may not reflect real-time conditions and should not be relied upon for personal safety decisions."
);

y = bodyText("7. Weather and Environmental Data", { bold: true, size: 12 });
y = bodyText(
  "Environmental advisories (Phase 4G) integrate experimental weather data from third-party providers. They are subject to provider availability, latency, and accuracy limitations. Always verify conditions with official meteorological services."
);

y = bodyText("8. Limitation of Liability", { bold: true, size: 12 });
y = bodyText(
  "CrowdSentinel AI, its developers, and operators accept no liability for decisions made based on this guide or its indicators. Attendees are responsible for their own safety and should exercise personal judgement, follow official instructions, and contact emergency services directly when needed."
);

y += 20;
y = disclaimerBox(
  "In any emergency, contact emergency services directly:\n• UK: 999  •  US/Canada: 911  •  EU: 112  •  Australia: 000\n\nFor event-specific safety concerns, contact the nearest steward, security officer, or event staff member immediately."
);

doc.end();

stream.on("finish", () => {
  console.log("PDF generated successfully at:", outputPath);
});

stream.on("error", (err) => {
  console.error("Error:", err);
});