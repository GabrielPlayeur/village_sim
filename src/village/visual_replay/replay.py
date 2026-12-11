from collections import defaultdict

import pygame

from Character import Character
from dialogue import Note
from run_data import read_events
from speech import TaskBubble, get_font, reading_time

ICON_FOR_KIND = {"work": "work", "rest": "rest", "craft": "craft", "expression": "expression", "leisure": "leisure"}

PERIOD_TINT = {"morning": (255, 248, 235), "afternoon": (255, 255, 255),
               "evening": (255, 205, 160), "night": (90, 100, 165)}
PERIOD_FR = {"morning": "matin", "afternoon": "après-midi", "evening": "soir", "night": "nuit"}

USED_TYPES = {"run_started", "fact_given", "tick_started", "activity_started", "sleep_started",
              "utterance", "examined", "duty_neglected"}

HOLD_TICK_START = 2.5      # secondes (mode auto) entre l'arrivée du tick et le premier message
STAGGER = 0.6


class Replay:
    """La partie est une suite d'ÉTAPES numérotées : (tick, tour de parole).
    Tour 0 = début du tick (déplacements + bulles de statut), tour k = k-ième message de chaque discussion.
    L'état affiché ne dépend que du numéro d'étape : on peut donc avancer ET reculer."""

    def __init__(self, events_path, walk_animations, log):
        self.log = log
        self.auto = False
        self.hold = 0.0
        self.idx = -1
        self.pending = []        # départs différés : [temps restant, npc, destination]
        self.statuses = {}       # bulles de statut du tick (npc -> TaskBubble)
        raw, self.facts, meta = self._load(events_path)

        self.chars = {}
        for npc_id, info in meta["npcs"].items():
            role = f"villager_{info['home'][-1]}" if info["role"] == "villager" else info["role"]
            self.chars[npc_id] = Character(npc_id.capitalize(), role, walk_animations, pos=(0, 0))
        self.characters = list(self.chars.values())

        self._build(raw)
        self.clock = (1, "morning", 0)
        self.goto(0, animate=False)                       # placement initial, sans marche

    # ------------------------------------------------------------ lecture du fichier
    def _load(self, path):
        meta, facts = None, []
        raw = defaultdict(lambda: {"positions": {}, "day": 1, "period": "morning", "tasks": [], "sleeps": [],
                                   "examined": [], "neglected": [], "conversations": []})
        convs = {}
        for e in read_events(path):
            if e["type"] not in USED_TYPES:
                continue
            t, kind, p, actors = e["tick"], e["type"], e["payload"], e["actors"]
            if kind == "run_started":
                meta = p
            elif kind == "fact_given":
                facts.append(p["text"])
            elif kind == "tick_started":
                raw[t].update(positions=p["positions"], day=p["day"], period=p["time_of_day"])
            elif kind == "activity_started" and p["activity"]["type"] == "task":
                raw[t]["tasks"].append((actors[0], p["activity"]["task_kind"] or "work"))
            elif kind == "sleep_started":
                raw[t]["sleeps"].append(actors[0])
            elif kind == "examined":
                raw[t]["examined"].append((actors[0], p["thing"], p["finding"]))
            elif kind == "duty_neglected":
                raw[t]["neglected"].append((actors[0], p["text"]))
            elif kind == "utterance":
                cid = p["conversation_id"] or f"solo_{e['seq']}"        # sans conversation = speech
                conv = convs.get(cid)
                if conv is None:
                    conv = convs[cid] = {"location": p["location"], "participants": set(), "messages": []}
                    raw[t]["conversations"].append(conv)
                speaker = actors[0]
                target = actors[1] if len(actors) == 2 else None         # None = toute la pièce
                kind_ = "whisper" if p["whisper"] else ("talk" if p["conversation_id"] else "speech")
                conv["participants"].update([speaker] + ([target] if target else []))
                conv["messages"].append((speaker, target, p["text"], kind_, p["emotion"], p["noticed_by"]))
        return raw, facts, meta

    # ------------------------------------------------------------ construction des étapes
    def _build(self, raw):
        self.ticks, self.steps, self.step_log, self.step_hold = [], [], [], []
        prev_positions = None
        for t in sorted(raw):
            r = raw[t]
            has_content = r["tasks"] or r["sleeps"] or r["examined"] or r["neglected"] or r["conversations"]
            moved = prev_positions is None or r["positions"] != prev_positions
            prev_positions = r["positions"]
            if not (moved or has_content):
                continue                                            # tick sans rien à voir : ignoré

            targets = dict(r["positions"])                          # où se trouve chacun pendant ce tick
            for conv in r["conversations"]:
                for npc in conv["participants"]:
                    targets[npc] = conv["location"]                 # un interlocuteur arrive sur place
            status = {}
            for npc, kind in r["tasks"]:
                status[npc] = ICON_FOR_KIND.get(kind, "work")
            for npc in r["sleeps"]:
                status[npc] = "sleep"
            for npc, _, _ in r["examined"]:
                status[npc] = "examine"
            for npc, _ in r["neglected"]:
                status[npc] = "duty"
            notes = [f"{npc.capitalize()} examine : {thing}. {finding}" for npc, thing, finding in r["examined"]]
            notes += [text for _, text in r["neglected"]]

            ti = len(self.ticks)
            self.ticks.append({"t": t, "day": r["day"], "period": r["period"], "targets": targets,
                               "status": status, "convs": r["conversations"]})

            rounds = max((len(c["messages"]) for c in r["conversations"]), default=0)
            for rd in range(rounds + 1):
                self.steps.append((ti, rd))
                entries, hold = [], HOLD_TICK_START
                if rd == 0:
                    if not self.step_log:                           # tout premier pas : faits de départ
                        entries += [(None, "note", None, f) for f in self.facts]
                    entries += [(None, "note", None, n) for n in notes]
                else:
                    holds = []
                    for conv in r["conversations"]:
                        if len(conv["messages"]) >= rd:
                            s, tg, txt, k, _, _ = conv["messages"][rd - 1]
                            entries.append((s, k, tg, txt))
                            holds.append(reading_time(txt))
                    hold = max(holds)
                self.step_log.append(entries)
                self.step_hold.append(hold)

    # ------------------------------------------------------------ navigation
    def walking(self):
        return bool(self.pending) or any(c.moving for c in self.characters)

    def _snap(self):
        """Termine instantanément les marches en cours et les départs différés."""
        for _, npc, dest in self.pending:
            self.chars[npc].teleport(dest)
        self.pending = []
        for c in self.characters:
            if c.moving:
                c.teleport(c.itinerary[2])

    def _stagger(self, moves):
        """moves : [(npc, origine, destination)]. Deux personnages dont les trajets partagent un point de
        passage (même sortie, même destination, couloir commun) partent à au moins STAGGER secondes d'écart."""
        delays, done = {}, []
        for npc, _, dest in moves:
            route = {(round(p.x), round(p.y)) for p in self.chars[npc].build_itinerary(dest)[0]}
            delays[npc] = max((delays[n] + STAGGER for n, other in done if route & other), default=0.0)
            done.append((npc, route))
        return delays

    def _apply_status(self):
        """Une bulle de statut n'apparaît qu'une fois le personnage arrivé dans le bâtiment."""
        waiting = {npc for _, npc, _ in self.pending}
        for npc, c in self.chars.items():
            c.status = self.statuses.get(npc) if not (c.moving or npc in waiting) else None

    def goto(self, idx, animate):
        if self.idx >= 0:
            self._snap()
        ti, rd = self.steps[idx]
        T = self.ticks[ti]
        new_tick = self.idx < 0 or self.steps[self.idx][0] != ti
        self.idx = idx

        if new_tick:                                                # positions : seulement si on change de tick
            moves = []
            for npc, loc in T["targets"].items():
                c = self.chars[npc]
                if animate and c.in_house[0] and c.in_house[1] != loc:
                    moves.append((npc, c.in_house[1], loc))
                elif not (c.in_house[0] and c.in_house[1] == loc):
                    c.teleport(loc)
            for npc, delay in self._stagger(moves).items():
                dest = T["targets"][npc]
                if delay <= 0:
                    self.chars[npc].move_to(dest)
                else:
                    self.pending.append([delay, npc, dest])         # il attend dans son bâtiment

        for c in self.characters:                                   # paroles : recalculées depuis l'étape
            c.speech = None
        spoken = set()
        for conv in T["convs"]:
            k = min(rd, len(conv["messages"]))                      # une discussion finie garde son dernier message
            spoken.update(m[0] for m in conv["messages"][:k])       # qui a déjà parlé dans ce tick
            if k >= 1:
                s, tg, txt, kind, emo, noticed = conv["messages"][k - 1]
                self.chars[s].say(txt, kind, self.chars[tg] if tg else None, emo)
                for n in noticed:                                   # murmure remarqué, sans être entendu
                    if self.chars[n].speech is None:
                        self.chars[n].speech = TaskBubble("noticed")

        # statut : affiché tout le tick, sauf pour ceux qui ont déjà parlé
        self.statuses = {npc: TaskBubble(icon) for npc, icon in T["status"].items() if npc not in spoken}
        self._apply_status()

        self.clock = (T["day"], T["period"], T["t"])
        self.hold = self.step_hold[idx]
        self.log.set_entries(self._log_until(idx))

    def update(self, dt, advance=True):
        """À appeler à chaque frame (avec le dt éventuellement accéléré).
        advance=False : le mode auto attend (une fiche est ouverte)."""
        for p in self.pending:                                      # départs différés
            p[0] -= dt
            if p[0] <= 0:
                self.chars[p[1]].move_to(p[2])
        self.pending = [p for p in self.pending if p[0] > 0]
        self._apply_status()

        if advance and self.auto and not self.walking():            # mode auto
            self.hold -= dt
            if self.hold <= 0:
                self.forward()

    def _log_until(self, idx):
        out = []
        for i in range(idx, -1, -1):
            out = self.step_log[i] + out
            if len(out) >= self.log.maxlen:
                break
        return [(Note if s is None else self.chars[s], k, self.chars[tg] if tg else None, txt)
                for s, k, tg, txt in out]

    def forward(self):
        if self.idx + 1 < len(self.steps):
            self.goto(self.idx + 1, animate=True)
        if self.idx + 1 >= len(self.steps):
            self.auto = False

    def back(self):
        if self.idx > 0:
            self.goto(self.idx - 1, animate=False)

    def step(self, direction):
        self.forward() if direction > 0 else self.back()


    # ------------------------------------------------------------ affichage
    def draw_filter(self, screen):
        tint = pygame.Surface(screen.get_size())
        tint.fill(PERIOD_TINT[self.clock[1]])
        screen.blit(tint, (0, 0), special_flags=pygame.BLEND_RGB_MULT)

    def draw_hud(self, screen, speed=1):
        day, period, _ = self.clock
        mode = "AUTO" if self.auto else "MANUEL"
        txt = f"Jour {day} · {PERIOD_FR[period]} · étape {self.idx + 1}/{len(self.steps)} · {mode} · x{speed}"
        label = get_font(26, bold=True).render(txt, True, (255, 255, 255))
        hints = [get_font(20).render(h, True, (220, 220, 220)) for h in
                 ("Gauche / Droite : naviguer    Espace : auto    + / - : vitesse    L : journal",
                  "Clic sur un habitant : sa fiche    Échap : pause")]
        w = max(s.get_width() for s in [label] + hints) + 16
        h = label.get_height() + sum(s.get_height() for s in hints) + 10
        bg = pygame.Surface((w, h), pygame.SRCALPHA)
        bg.fill((20, 20, 30, 190))
        screen.blit(bg, (10, 10))
        y = 14
        for line in [label] + hints:
            screen.blit(line, (18, y))
            y += line.get_height()