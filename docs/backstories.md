# Writing the backstories of an event

An event file is written in two steps:

1. `scripts/build_village.py` draws everything that can be drawn: the lore, eight new characters
   (name, age, role, house, sociability, traits, a speech manner for a quarter of them, never twice in a village, else "", knowledge limits) and
   who likes whom (affinity from -5 to 5, with template notes).
2. A model writes what only a writer can invent. Those values say `TODO`:
   - `backstory`, `routine` (the usual day, which follows from the traits) and `goals` of every
     character;
   - `secret` for about half of them, and for those the lore needs (`null` means no secret);
   - the `note` of the strongest feelings (|affinity| >= 4), written `TODO (hint: ...)`: the hint
     is the template the rules would have used.

The engine refuses a file that still has a TODO (except `--allow-draft`, for mock runs).

## Steps

```
python scripts/build_village.py --seed 1 --count 20     # 20 drafts in config/events/drafts/
python scripts/backstory_prompt.py config/events/drafts/festival_3.yaml > prompt.txt
# give prompt.txt to a model, save its answer over config/events/drafts/festival_3.yaml
python scripts/build_village.py --check config/events/drafts/*.yaml   # "ready", or what is left
git mv config/events/drafts/festival_3.yaml config/events/   # once it is ready
```

`config/events/` only holds events ready to run (a test checks it); drafts stay in `drafts/`.

`prompt.txt` is self-contained: the instructions of `config/backstory_instructions.md`, then the
YAML file. Any capable chat model works (a large API model, or the teacher on our server). If the
answer starts with a ```` ```yaml ```` line, remove it and the closing ```` ``` ````.

## Diversity

The dataset is better when the villages are as different as possible:

- consecutive seeds go through every lore before one comes back;
- names, traits, sociability and relationships are drawn anew for every event;
- the prompt lists the secrets and stories already written in `config/events/` (or `--avoid`), and
  asks the writer not to reuse them;
- `python scripts/event_diversity.py config/events/drafts/*.yaml config/events/*.yaml` warns about
  overused lores, casts that are too alike, and written texts or phrases that repeat. Run it on the
  drafts, and again once they are written: rewrite what it points at.

A twin (`build_village.py --twin`) shares its people with another event on purpose, to compare two
stories; it is left out of these checks, and should stay out of the training data.

## What `--check` sees

`--check` refuses files where ids, slots, houses or traits do not match the config, and lists every
TODO left. It cannot see whether an id, a trait or an affinity was changed by the writer: compare
with the draft (`git diff`) if in doubt. The instructions forbid it.

## What the writer gets

- The `situation` (what everybody knows) and the `facts` (what some people know), with names.
- The `brief`: instructions of the lore for the writer only, never shown to the NPCs. For example
  the `potion` lore asks for the secret of the person who keeps the potion.
- Every character, and every relationship in both directions.

## Choices

- Backstories are in the third person and short (50 words): they are in every prompt of that NPC.
- A strong link usually has a story, told in both backstories and in the notes.
- Notes are written in the first person by the one who feels, and only say what that person knows.
- The writer may rewrite a template note that contradicts the stories, never an affinity: the
  numbers come from the rules (traits, roles, sociability) and are part of the experiment.
- `written_by` records the model that wrote the file.
