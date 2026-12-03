# village_sim: notes for Claude

- Answer the user in French; code, docs and commits stay in English.
- OPENROUTER_API_KEY comes from the environment only (`bash -lc` loads ~/.profile). Never print,
  log or commit it, and never write it into run folders.
- The user launches paid simulations; commit only when asked. Pilot runs are never training data.
- Python lives in `.venv` (`source .venv/bin/activate`); tests: `pytest -q`.

## After changing prompts or the engine

At the end of the change, regenerate the overview so it shows the current prompts on a real run:

```bash
python scripts/make_diagrams.py
python scripts/make_showcase.py $(ls -td runs/pilot/*deepseek*/ | head -1)
```

Use the latest finished DeepSeek run (it needs `summary.json`). If that run predates the change,
say so to the user: the example prompt on the page is then older than the code until the next run.
