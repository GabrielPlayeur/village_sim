// Builds slides.pptx: node deliverables/slides.js (needs pptxgenjs and apply_theme.js, see APPLY_THEME)
const path = require("path");
const pptxgen = require("pptxgenjs");
const { applyTheme } = require(process.env.APPLY_THEME);

const HERE = __dirname;
const OUT = path.join(HERE, "slides.pptx");
const THEME = {
  name: "Living Village", headFontFace: "Arial", bodyFontFace: "Arial",
  colors: { dk1: "1E2A22", lt1: "FFFFFF", dk2: "1F3D2B", lt2: "EDF3EC", accent1: "2F6B4F", accent2: "9AA5B1",
    accent3: "C98A1B", accent4: "9C4A35", accent5: "E8D173", accent6: "5C6B62", hlink: "2F6B4F", folHlink: "5C6B62" },
};
const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE";
pres.title = "Living Village";
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
const C = pres.SchemeColor;
const TITLE = { name: "title", type: "title", x: 0.6, y: 0.4, w: 12.1, h: 1.0, fontSize: 32, bold: true, color: C.text2, align: "left", valign: "middle", margin: 0 };
pres.defineSlideMaster({ title: "DARK", background: { color: C.text2 }, objects: [
  { placeholder: { options: { ...TITLE, y: 2.0, h: 1.2, fontSize: 60, color: C.background1 }, text: "" } },
  { placeholder: { options: { name: "body", type: "body", x: 0.6, y: 3.3, w: 6.2, h: 1.6, fontSize: 24, color: C.accent5, align: "left", valign: "top", margin: 0 }, text: "" } },
] });
pres.defineSlideMaster({ title: "CONTENT", background: { color: C.background1 },
  objects: [{ placeholder: { options: TITLE, text: "" } }],
  slideNumber: { x: 12.2, y: 7.0, w: 0.6, h: 0.3, fontSize: 10, color: C.accent6, align: "right" } });

const text = (s, t, x, y, w, h, o = {}) =>
  s.addText(t, { isTextBox: true, x, y, w, h, margin: 0, fontSize: 16, color: C.text1, valign: "top", ...o });
const card = (s, x, y, w, h, color = C.background2) =>
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color }, line: { color, width: 0 } });
const slide = (title, section, notes) => {
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: section });
  s.addText(title, { placeholder: "title" });
  s.addNotes(notes);
  return s;
};
const BASE = [0.544, 0.828, 0.654, 0.397], TUNED = [0.078, 0.06, 0.033, 0.029]; // evaluation/results/behaviour.csv

pres.addSection({ title: "Talk" });
{
  const s = pres.addSlide({ masterName: "DARK", sectionTitle: "Talk" });
  s.addText("Living Village", { placeholder: "title" });
  s.addText("Small fine-tuned models for game characters that live on the player's PC", { placeholder: "body" });
  s.addImage({ path: path.join(HERE, "demo_screenshot.png"), x: 7.4, y: 1.5, w: 5.3, h: 3.975, altText: "The village in the graphic replay" });
  s.addNotes("[0:00 - 0:20] Hello. This is a village where nobody wrote the dialogue. Eight characters live, talk and remember on their own, driven by a small language model. Our question: how small can that model be, and does it fit on a gamer's PC?");
}
{
  const s = slide("Living characters are too expensive in the cloud", "Talk",
    "[0:20 - 1:10] Studios want characters that react. NVIDIA and KRAFTON already ship small on-device models in PUBG and inZOI. A whole village is harder: in 2023, Stanford's Generative Agents simulated 25 characters for two days, for thousands of dollars of API credits. In our village, one simulated day means about 412,000 tokens read and written, for each player. So the model must run on the player's own graphics card, beside the game, and only ask for things the game can do.");
  [["25 characters", "Two days cost thousands of dollars of API credits in Generative Agents (Park et al., 2023)"],
   ["412,000 tokens", "Read and written in one day of our village, for every player"],
   ["8 GB card", "Shared between the game and the model, on the player's own PC"]].forEach(([big, small], i) => {
    const x = 0.6 + i * 4.1;
    card(s, x, 1.8, 3.9, 2.6);
    text(s, big, x + 0.3, 2.05, 3.3, 0.9, { fontSize: 25, bold: true, color: C.accent1, valign: "middle" });
    text(s, small, x + 0.3, 3.05, 3.3, 1.2);
  });
  text(s, "What is the smallest fine-tuned model that keeps a village alive, and does it fit on a gamer's PC?", 0.6, 5.0, 12.1, 1.2, { fontSize: 24, bold: true, color: C.text2, valign: "middle" });
}
{
  const s = slide("The model proposes, the engine decides", "Talk",
    "[1:10 - 1:55] Each simulated hour, a villager sees only what is around them, and remembers a few relevant memories. The model answers with a JSON action: go, talk, or do something. The engine checks it. If the place or the person does not exist, the action is refused and the villager loses an hour. What happens becomes a memory, and every night they reflect and plan. So the world always stays valid, and we can count how often the model fails.");
  [["1", "Perceive", "Who is here, and the most relevant memories"], ["2", "Decide", "The model answers with a JSON action"],
   ["3", "Check", "The engine refuses what is impossible"], ["4", "Remember", "Each villager keeps what they saw or heard"]].forEach(([n, head, body], i) => {
    const x = 0.6 + i * 3.1;
    card(s, x, 1.8, 2.8, 2.9, i === 1 ? C.accent1 : C.background2);
    const ink = i === 1 ? C.background1 : C.text1;
    text(s, n, x + 0.25, 2.0, 0.8, 0.6, { fontSize: 28, bold: true, color: i === 1 ? C.accent5 : C.accent3 });
    text(s, head, x + 0.25, 2.65, 2.3, 0.45, { fontSize: 20, bold: true, color: ink });
    text(s, body, x + 0.25, 3.2, 2.35, 1.3, { color: ink });
    if (i < 3) s.addShape(pres.shapes.RIGHT_TRIANGLE, { x: x + 2.88, y: 3.15, w: 0.15, h: 0.15, rotate: 225, fill: { color: C.accent3 }, line: { color: C.accent3, width: 0 } });
  });
  text(s, "Every night: opinions change, intentions form, tomorrow is planned", 0.6, 5.1, 12.1, 0.5, { fontSize: 20, bold: true, color: C.text2 });
  text(s, "Every call is logged. The same logs feed the replay, the evaluation and the training set.", 0.6, 5.65, 12.1, 0.5, { fontSize: 18 });
}
{
  const s = slide("Demo: a rumour crosses the village", "Talk",
    "[1:55 - 3:15] START THE VIDEO (71 seconds) and speak over it. This village is played by our fine-tuned 4B. The coin box is empty. Only Mabel knows one thing: Sigrid was counting silver before dawn. Day 1: Mabel asks Fergus. He defends Sigrid. Here is Sigrid's sheet: her goals and her secret. Day 2: Fergus has changed his mind, and he confronts her. Nobody wrote this scene. At night, each villager updates what they think of the others.");
  s.addMedia({ type: "video", path: path.join(HERE, "demo.mp4"), cover: "image/png;base64," + require("fs").readFileSync(path.join(HERE, "demo_screenshot.png")).toString("base64"), x: 0.6, y: 1.6, w: 7.2, h: 5.4 });
  [["Start", "Only Mabel knows that Sigrid was counting silver before dawn"], ["Day 1", "Mabel asks Fergus, who defends Sigrid"],
   ["Day 2", "Fergus confronts Sigrid"], ["Night", "Opinions change"]].forEach(([when, what], i) => {
    text(s, when, 8.3, 1.75 + i * 1.25, 1.1, 0.5, { fontSize: 18, bold: true, color: C.accent3 });
    text(s, what, 9.4, 1.75 + i * 1.25, 3.3, 1.0, { fontSize: 18 });
  });
}
{
  const s = slide("A 35B teacher plays, small students learn", "Talk",
    "[3:15 - 4:05] How did we train it? A 35-billion-parameter teacher played ten stories, three times each. We kept only the decisions that worked: more than two thousand impossible actions were removed. We rewrote the prompts in a shorter form, then trained four Qwen3.5 students with LoRA on the same 6,000 examples. One challenge: Qwen's vocabulary is so large that a batch of four ran out of memory on a 46 GB card. We train one example at a time and accumulate sixteen.");
  [["30 runs", "Teacher Qwen3.6-35B plays 10 stories"], ["34,409 examples", "Impossible actions removed, shorter prompts"], ["LoRA, rank 16", "6,000 examples, 2 epochs, loss on the answer only"], ["4 students", "Qwen3.5 0.8B, 2B, 4B, 9B"]].forEach(([big, small], i) => {
    const y = 1.7 + i * 1.02;
    s.addShape(pres.shapes.OVAL, { x: 0.6, y: y + 0.05, w: 0.6, h: 0.6, fill: { color: C.accent1 }, line: { color: C.accent1, width: 0 } });
    text(s, String(i + 1), 0.6, y + 0.05, 0.6, 0.6, { align: "center", valign: "middle", bold: true, fontSize: 18, color: C.background1 });
    text(s, big, 1.5, y, 3.3, 0.7, { fontSize: 22, bold: true, color: C.text2, valign: "middle" });
    text(s, small, 4.8, y, 3.9, 0.7, { valign: "middle" });
  });
  card(s, 9.2, 1.7, 3.5, 3.9, C.text2);
  text(s, "Out of memory", 9.5, 1.95, 2.9, 0.5, { fontSize: 20, bold: true, color: C.accent5 });
  text(s, "248,000 tokens in the vocabulary: one long example needs about 4 GB for its output scores.\n\nOne example at a time, 16 accumulated.", 9.5, 2.55, 2.95, 2.9, { color: C.background1 });
  text(s, "The test stories were never used for training.", 0.6, 6.0, 12.1, 0.5, { fontSize: 18, bold: true, color: C.text2 });
}
{
  const s = slide("Fine-tuning turns a frozen village into a living one", "Talk",
    "[4:05 - 4:55] This is our strongest result. The chart shows the share of the day lost because the model asked for something impossible. Grey: before training. Green: after. For the 4B, from 65 percent to 3 percent, as good as the teacher. Before training, the 4B held one conversation in four runs. After: 97 per run. The base models mostly put a name where the game expects an identifier. Fine-tuning taught them the interface. Five unusual stories, like a phone found on the road, confirm it.");
  s.addChart(pres.charts.BAR, [{ name: "Before fine-tuning", labels: ["0.8B", "2B", "4B", "9B"], values: BASE }, { name: "After fine-tuning", labels: ["0.8B", "2B", "4B", "9B"], values: TUNED }], {
    x: 0.5, y: 1.5, w: 8.0, h: 5.3, barDir: "col", barGapWidthPct: 60, chartColors: [C.accent2, C.accent1], showValue: true, dataLabelFormatCode: "0%", dataLabelPosition: "outEnd", dataLabelFontSize: 14, dataLabelColor: C.text1, dataLabelFontFace: "+mn-lt",
    showTitle: true, title: "Waking hours lost to impossible actions (teacher: 5%)", titleFontSize: 14, titleColor: C.text1, titleFontFace: "+mn-lt", catAxisLabelFontSize: 14, catAxisLabelColor: C.text1, catAxisLabelFontFace: "+mn-lt", valAxisHidden: true, valAxisMinVal: 0, valAxisMaxVal: 1, valGridLine: { style: "none" }, showLegend: true, legendPos: "b", legendFontSize: 14, legendColor: C.text1, legendFontFace: "+mn-lt", altText: "Hours lost before and after fine-tuning, by model size" });
  card(s, 8.9, 1.7, 3.8, 2.3);
  text(s, "1 → 388", 9.2, 1.9, 3.3, 0.9, { fontSize: 44, bold: true, color: C.accent1, valign: "middle" });
  text(s, "conversations in four runs of the 4B, before and after", 9.2, 2.95, 3.3, 0.9);
  card(s, 8.9, 4.3, 3.8, 2.3);
  text(s, "81 runs", 9.2, 4.5, 3.3, 0.9, { fontSize: 44, bold: true, color: C.accent1, valign: "middle" });
  text(s, "45 of them on five unusual stories, with the same result", 9.2, 5.55, 3.3, 0.9);
}
{
  const s = slide("The 4B is the smallest that answers like the teacher", "Talk",
    "[4:55 - 5:45] Moving is not enough: do the characters make sense? We interviewed every villager before and after the story, and a judge model scored 2,520 pairs of answers without knowing who wrote them. The fine-tuned 4B stays within 0.15 points of the teacher on all four scores. The 2B is clearly behind. And the size: in 4-bit, we calculate about three and a half gigabytes. On an 8 GB card, more than 4 are left for the game. The 9B costs almost twice as much and brings nothing clear.");
  const h = (t, a = "right") => ({ text: t, options: { bold: true, color: C.background1, fill: { color: C.text2 }, align: a } });
  const row = (cells, hot) => cells.map((t, i) => ({ text: t, options: { align: i ? "right" : "left", bold: !!hot, color: C.text1, fill: { color: hot ? C.accent5 : C.background1 } } }));
  s.addTable([[h("Fine-tuned model", "left"), h("Faithful"), h("In character"), h("Plausible"), h("Coherent"), h("GPU memory, 4-bit*")],
    row(["0.8B", "3.10", "4.03", "3.62", "3.04", "1.1 to 1.4 GiB"]), row(["2B", "3.35", "4.31", "3.86", "3.38", "1.8 to 2.1 GiB"]),
    row(["4B", "3.97", "4.62", "4.25", "4.10", "3.3 to 3.6 GiB"], true), row(["9B", "3.87", "4.61", "4.22", "3.84", "6.1 to 6.4 GiB"]),
    row(["Teacher 35B", "3.87", "4.76", "4.22", "4.02", "data center card"])],
    { x: 0.6, y: 1.7, w: 12.1, colW: [2.9, 1.6, 1.8, 1.6, 1.6, 2.6], rowH: 0.55, fontSize: 17, valign: "middle", border: { type: "solid", pt: 0.5, color: "C9D3CB" }, objectName: "Scores" });
  text(s, "More than 4 GB left for the game on an 8 GB card", 0.6, 5.4, 12.1, 0.6, { fontSize: 24, bold: true, color: C.accent1 });
  text(s, "Interview scores from 1 to 5, given by DeepSeek without knowing the model.  *Calculated: 4-bit weights + cache + runtime overhead.", 0.6, 6.2, 11.4, 0.6, { fontSize: 12, color: C.accent6 });
}
{
  const s = slide("A village on your PC: what is done, what is next", "Talk",
    "[5:45 - 6:20] To conclude: a fine-tuned 4B runs a village as reliably as a model nine times larger. We are honest about the limits: our judge agrees only moderately with a human, the interviews cover one story, and the 4-bit version still has to be tested. Next: measure it on a gaming card, then let the player walk in and talk. Thank you. STOP HERE: 40 seconds of margin before the 7-minute limit.");
  [["Done", C.accent1, ["A working village, replayed visually", "Four fine-tuned students, 81 test runs", "Answer: the 4B"]],
   ["Limits", C.accent4, ["The judge agrees only moderately with a human", "Interviews on one story", "Scores at full precision, not in 4-bit"]],
   ["Next", C.accent3, ["Quality and speed in 4-bit on a gaming card", "A player who can talk to the villagers"]]].forEach(([head, color, items], i) => {
    const x = 0.6 + i * 4.1;
    card(s, x, 1.7, 3.9, 3.3);
    text(s, head, x + 0.3, 1.95, 3.3, 0.5, { fontSize: 22, bold: true, color });
    text(s, items.map((t, j) => ({ text: t, options: { bullet: true, breakLine: j < items.length - 1 } })), x + 0.3, 2.6, 3.35, 2.2, { paraSpaceAfter: 8 });
  });
  text(s, "Team", 0.6, 5.35, 1.2, 0.4, { fontSize: 18, bold: true, color: C.text2 });
  [["gabriel", "engine, dataset, training"], ["EstebanLaBanane", "village generation, visualizer"], ["Gerodi47", "interview judge, evaluation"]].forEach(([who, what], i) => {
    text(s, [{ text: who, options: { bold: true, breakLine: true } }, { text: what }], 0.6 + i * 4.1, 5.85, 3.9, 0.8);
  });
}
pres.addSection({ title: "Backup for questions" });
{
  const s = slide("Backup: how the GPU memory is calculated", "Backup for questions",
    "BACKUP, only for questions. Total = weights + cache + overhead. LoRA is merged, so it adds nothing. Only 8 of the 32 layers of the 4B keep a cache that grows with the context.");
  text(s, "memory = 4-bit weights + cache + runtime overhead", 0.6, 1.6, 12.1, 0.6, { fontSize: 24, bold: true, color: C.accent1 });
  [["2.6 GiB", "Weights", "Size of the Q4_K_M file of the 4B. LoRA is merged in and adds nothing."], ["0.3 GiB", "Cache", "8 full-attention layers × 2 × 4 heads × 256 × 8,192 tokens × 2 bytes, plus a fixed state for the 24 others."], ["0.5 to 0.8 GiB", "Overhead", "CUDA and working buffers. An assumption, to be measured with nvidia-smi."]].forEach(([big, head, body], i) => {
    const x = 0.6 + i * 4.1;
    card(s, x, 2.6, 3.9, 3.2);
    text(s, big, x + 0.3, 2.85, 3.4, 0.7, { fontSize: 28, bold: true, color: C.text2 });
    text(s, head, x + 0.3, 3.6, 3.3, 0.4, { fontSize: 18, bold: true });
    text(s, body, x + 0.3, 4.1, 3.3, 1.6);
  });
}
{
  const s = slide("Backup: how far to trust the judge", "Backup for questions",
    "BACKUP, only for questions. One person scored 48 cases without seeing the judge's scores. Weighted kappa, 45 valid cases.");
  [["0.26", "agreement on faithfulness (weighted kappa)"], ["0.46", "agreement on coherence over time"], ["48", "cases scored blind by one person"]].forEach(([big, small], i) => {
    const x = 0.6 + i * 4.1;
    card(s, x, 1.7, 3.9, 2.2);
    text(s, big, x + 0.3, 1.9, 3.3, 0.9, { fontSize: 44, bold: true, color: C.accent1 });
    text(s, small, x + 0.3, 2.9, 3.3, 0.8);
  });
  text(s, ["Small gaps between models should not be over-read.", "The 4B base model also scores well (4.11 faithful), but its village hardly moves: it is easier to be right when nothing happens.", "The count of lost hours needs no judge: it is read in the logs."].map((t, j, a) => ({ text: t, options: { bullet: true, breakLine: j < a.length - 1 } })), 0.6, 4.4, 12.1, 2.2, { fontSize: 18, paraSpaceAfter: 10 });
}
pres.writeFile({ fileName: OUT }).then(() => applyTheme(OUT, THEME)).then(() => console.log("Written", OUT));
