# LLM Final Project — Living Village (God Mode) — Work Plan

## Research question & pitch

> **What is the smallest fine-tuned model that can make a village feel alive, and does it fit on a gamer's PC?**

A 9B model in Q4 is about 6 GB, so it fits on an 8–12 GB gaming GPU, without any datacenter hardware. We measure the VRAM each quantized model uses on the server, and that is enough to show whether it fits a consumer card.

**Why fine-tune instead of prompting a big model?** Throughput and cost at scale. One 6-NPC simulation over 200 ticks means thousands of LLM calls. Multiply that by hundreds of players, each with their own village. A small fine-tuned model served with vLLM handles many more calls per second, for a fraction of the cost, as long as its quality is comparable. Our curves measure exactly that.

## Locked decisions

- **God mode**: the simulation runs on the server and is replayed locally.
- **World**: 5–6 NPCs, 5–6 locations connected as a graph, time advances in ticks.
- **Two model tasks only**: `decide` (pick an action) and `speak` (one line in a conversation).
- **Conversations** are capped at 4 turns.
- **God interventions** are written in advance in a scenario file: `whisper`, `event`, and optionally `give`.
- **Data**: distillation from the logs of a large teacher model.
- **Models compared**: several sizes up to 9B, base vs fine-tuned, with the teacher as the reference.
- **No player** in scope. It goes in future work, but the architecture allows adding one.

---

## Task list

### 1. Scoping (before anything else)
- [ ] Write 5–6 character cards **with built-in tensions**: rivalries, secrets, flaws (the corrupt guard, the gossiping innkeeper…).
- [ ] Define the location graph and what can be done in each location.
- [ ] Lock the `decide` action catalogue (`go_to`, `talk_to`, `work`, `give_item`, `rest`…) with each action's preconditions.
- [ ] Lock the JSON schemas for `decide` and `speak`, and the memory format.
- [ ] Lock the event log format (read by the viewer) and the god scenario file format.
- [ ] Write 2–3 **demo scenarios**, including the flagship story: the god whispers a rumor to the innkeeper, and it spreads all the way to the guard, getting distorted along the way.
- **Done when**: a short document describes all of these contracts. Everyone then codes against them.

### 2. Simulation engine (Python, no UI)
- [ ] World state: each NPC's position in the graph, inventories, clock.
- [ ] Tick loop: each tick, every NPC makes one `decide` call, and the code validates then executes the action. An invalid action becomes `rest` and is counted.
- [ ] Conversations: when an NPC does `talk_to` someone in the same location, the two alternate `speak` calls until 4 turns or a closing line.
- [ ] Per-NPC memory: events seen, lines heard and rumors received, each with an importance score. The most relevant ones are retrieved for the prompt (recency + importance + lightweight embeddings).
- [ ] One "state → action" interface for every character, which keeps the door open for a player later.
- [ ] The engine advances **one tick at a time** (no "simulate everything at once").
- [ ] Random seeds and parameters are logged so any run can be reproduced.
- [ ] An event log per tick, plus regular snapshots of the world state.

### 3. God interventions
- [ ] Load scenario files: a list of interventions, each tied to a tick.
- [ ] `whisper(npc, message)`: injects the rumor into the NPC's memory as coming from a stranger.
- [ ] `event(...)`: changes the world state (an item disappears, a stranger arrives…), and witnesses remember it.
- [ ] Interventions appear in the log so the replay shows them.

### 4. Serving & server runs
- [ ] Serve the models with vLLM: teacher, base models, fine-tuned models (LoRA adapters or merged models).
- [ ] Constrained decoding with the JSON schemas (vLLM supports it).
- [ ] Batched calls: all NPCs' `decide` calls for a tick are sent together.
- [ ] A script that launches N runs (scenario × seed × model) in one go and stores the logs cleanly.
- [ ] Test everything locally first with a tiny model or an API, so the scripts work on the first try once we have server access.

### 5. Replay viewer (Pygame)
- [ ] Village map with the locations (free Kenney assets), and NPCs animated as they move between locations.
- [ ] Speech bubbles, action icons, and clearly visible god interventions.
- [ ] Controls: play, pause, speed, step forward or back one tick, jump to a marked event.
- [ ] Inspection panel: clicking an NPC shows its memories and what it believes. This is **the perfect tool to show a rumor being distorted** in the demo.
- [ ] The viewer only reads logs. It never calls the model.

### 6. Data (distillation)
- [ ] Run the engine with the **teacher** on many varied scenarios (cards, rumors, events, seeds).
- [ ] Add extra cards and scenarios generated purely for data diversity. Keep some **aside for testing**.
- [ ] Extract every `decide` and `speak` call as a prompt/response pair.
- [ ] Filtering: valid JSON, legal actions, remove loops and repetitive lines, remove out-of-character outputs, deduplicate. Manually review a sample.
- [ ] Add some hand-crafted hard cases: absurd rumors, rumors that contradict what the NPC knows, situations where no action is possible.
- [ ] Split into train, validation and test.
- **Done when**: a few thousand clean examples, split between `decide` and `speak`.

### 7. Training (server)
- [ ] Unsloth LoRA script (chat template, prompt masked in the loss), tested on a tiny model first.
- [ ] One batched session: all sizes back to back, up to 9B, with loss curves saved.
- [ ] One round of data fixes after the first evaluation, then retrain.
- [ ] Bonus only: DPO on typical failures (loops, NPCs believing anything, breaking character).

### 8. Evaluation
- [ ] Replay the **test scenarios** with every model (teacher, and each size base and fine-tuned), using the same seeds.
- [ ] Automatic metrics: % valid JSON, % legal actions, repetition rate, action diversity, conversations going in circles.
- [ ] Rumor propagation: does it reach the target NPC (yes/no), how many ticks, how distorted compared with the original message (measured by similarity or by an LLM judge).
- [ ] Consistency: an NPC contradicting its own memories or acting against its card (LLM judge).
- [ ] In-character quality scored by an LLM judge, **checked against about 50 hand-scored excerpts**.
- [ ] Performance: calls/s and tokens/s on the server, VRAM of each model in Q4 (proof it fits a gaming GPU), and latency measured on our local PC for the small models.
- [ ] Final plots: quality vs model size, base vs fine-tuned, and quality vs throughput.
- [ ] Error analysis with 3–4 commented excerpts.

### 9. Deliverables
- [ ] Selected, bookmarked demo replays (the best moments), plus a backup video.
- [ ] README with setup and run instructions (the viewer and replays must work without the server), commented code.
- [ ] Report: industry problem (the cost and rigidity of scripted NPCs, agent throughput at scale), design, implementation, evaluation, limitations, future work (player, multi-LoRA, real time).
- [ ] Slides and timed rehearsals (7 minutes).
- [ ] Task allocation table, filled in as we go.
- [ ] Models and heavy logs on an external link (submission is limited to 200 MB).
