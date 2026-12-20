# Interview evaluation

[Results](results/overview.md) · [Behaviour and hardware](behaviour_and_hardware.md) · [Rubric and prompts](interview_judge_v0_4.md) · [Sampling and citations](results/diagnostics.md) · [Four cases](results/cases.md) · [Ratings](results/ratings.csv) · [Calibration](results/calibration.csv)

We ask how well a villager answers after a simulation and whether the answer
fits the character's experience. The interviews measure one aspect of what
makes an NPC feel alive. They do not measure the whole village or a player's
experience of it.

![Interview evaluation from blinded cases through both judge passes to model comparisons and human calibration](figures/evaluation-framework.svg)

## Reproduce the tables offline

Run these commands from the repository root after [installing the project](../README.md#install).
No API key is needed. The first two commands verify the analysis against the
released ratings and recompute the human agreement metrics from aggregate counts.
The remaining commands render the charts. Choose a new path for the JSON file
if it already exists.

```sh
python scripts/score_interviews.py --out runs/interview_report/summary.json
python scripts/check_calibration.py
python scripts/plot_interview_scores.py runs/interview_report/summary.json runs/interview_report
python scripts/plot_paired_differences.py runs/interview_report/summary.json runs/interview_report
```

To check the source material, unpack the archived simulations, reconstruct the
interviews and regenerate both request bodies per case. These commands only
read and write local files. The export contains full interview text and
metadata. Keep it in the ignored `runs/` directory.

```sh
python scripts/runs_archive.py unpack
python scripts/prepare_evaluation.py --out runs/interview_export
python scripts/score_interviews.py --verify-inputs runs/interview_export
python scripts/interview_diagnostics.py --export runs/interview_export --out runs/interview_report
```

Compare the output files `sampling.csv` and `citations.csv` in
`runs/interview_report/` with their counterparts in [results](results/).
The sampling comparison uses only conditions with both complete trajectories
free of retries. The citation audit includes all valid answers.

The [manifest](results/manifest.json) identifies the archive snapshot, original
export, system prompts, set of request bodies, ratings and summary. To verify
the request set, we hash the sorted list of request hashes using the same
canonical JSON encoding as the experiment. These checks reproduce the inputs
and analysis. The ratings themselves are saved model observations. We omit raw
provider responses and individual human ratings. The [optional judge runner](run_judge.md)
can collect new observations on the same model configurations. New calls cost
money and their outputs can differ from the released ratings.

## Design

We used the archived answers from the 36 Missing Coin simulations. The 45 edge-case runs were not interviewed. Each of nine configurations
ran on two Missing Coin instances (101 and 102) with seeds 1 and 2. Each run
yielded 70 matched interviews, for 280 cases per configuration. The students
are Qwen3.5 at 0.8B, 2B, 4B and 9B, each with Base and V1 weights. Qwen3.6-35B-A3B
is the teacher reference. The teacher also answered the questions.
The export preserves the archived prompt styles, `short` for students
and `full` for the teacher.

Each case has two separate judge conversations. Both receive the original
English context visible to the NPC and the relevant answer and emotion.
The input excludes model labels, human judgments and the NPC's list of cited
memory IDs. The visible memory text remains available. The judge sees the
opening interview only in the second pass.

| Pass | What earns a high score |
| --- | --- |
| End · Faithfulness | Evidence supports the main claims, including reasonable inferences. |
| End · Character consistency | The speaker's goals, traits, relationships or beliefs explain the answer. |
| End · Plausibility | The reply sounds natural, relevant and coherent in conversation. |
| Start–end · Temporal coherence | Continuity or change fits what the NPC experienced. An unchanged position can earn full credit. |

We used the DeepSeek API with `deepseek-flash` on 19 December 2026. Each call
requested thinking disabled, temperature 0, JSON output and up to 8,192 output
tokens. Responses lacked an independent signal for verifying the thinking
setting. The [request builder](../src/village/evaluation/judge_runner.py) records the exact
settings. Of 5,040 distinct requests, 96 had already been run during human
calibration. We verified each request hash and reused its original response
once. The remaining 4,944 requests ran with six workers and no automatic retries.

## Reading the results

- Each dimension runs from 1 to 5. We report them separately. An opening
  answer provides context for temporal coherence. We never subtract an
  opening quality score from an end score.
- The primary analysis (`strict`) keeps complete passes with a valid schema,
  integer scores, no duplicate keys and exact excerpts from the supplied text.
  Pair excerpts must come from the respective spoken answers. Excerpt matching
  checks provenance. A reviewer must still assess the interpretation.
- Each CSV row contains the original status for each pass. A blank score
  denotes missing data. Scores with a nonempty recovery rule enter only the
  `recovered` sensitivity analysis. We can remove one premature closing brace
  or move or deduplicate misplaced review fields. Recovery requires a complete
  reply and full revalidation, with all scores and quotations unchanged.
- An invalid end pass drops all three end scores. The pair pass is independent.
  A review flag asks for inspection and does not invalidate a score.
- `by_model` uses all valid scores per dimension. Each paired difference uses
  only conditions with both scores available for the same instance, seed, NPC
  and question. Subtracting the two marginal means can give a different value.
  Wins, ties and losses refer to the left model on that same paired subset.
- `retry_free` excludes 11 cases with a retry during the original NPC interviews.
  `by_scenario_seed` reports each of the four instance and seed combinations.

## Human calibration and limitations

One reviewer scored 48 blinded cases before seeing the judge's scores. The
sample covered nine questions and nine villagers, two instances and one seed,
with six cases per student configuration. It included 24 matched Base/V1
comparisons. The sample was selected in groups and overlaps the full analysis.
It provides a calibration check with limited coverage.

On the original strict responses, each dimension had 45 valid comparisons.
The [aggregate counts](results/confusion.csv) give human scores by row and
judge scores by column. Linear weighted Cohen's kappa ranged from 0.255 for
faithfulness to 0.463 for temporal coherence. The judge sometimes accepted
claims the reviewer considered weakly supported. Small differences deserve
caution, particularly for faithfulness.

NPCs share histories within a run, and questions repeat across runs. Treat
the comparisons as descriptive. The two instances share a story template.
Every model played its own village, so the end interviews reflect differences
in simulated experience, retrieval and response generation. We did not set an
acceptance threshold or test equivalence with the teacher. These results do
not measure hardware requirements or throughput.
