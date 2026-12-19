# Collecting new interview ratings

The [offline workflow](README.md#reproduce-the-tables-offline) reproduces the
published analysis without sending data to a provider. Use the runner below
only for a **separate experiment** with permission to send the interview
material to DeepSeek. The example paths assume the repository root.

## Preview without sending

After exporting interviews, inspect the batch with a name of your choice.

```sh
python scripts/judge_interviews.py --export runs/interview_export --run-name experiment1
```

The command verifies the local export, builds one end and one paired request
per case and prints the batch ID and number of unsent requests. It does not
read credentials or write receipts. The runner supports the nine study model
labels or a subset of them. Each case must have a valid opening and final answer.
Use the same export and run name throughout a batch.

## Optional paid execution

A fresh run over the complete export can send **5,040 requests**. The saved
analysis includes 96 calibration responses that were reused in the original
experiment. The public package excludes private receipts, so a new directory
starts with no cached responses. A new run name creates a separate ledger.

The runner requires all three of the following before sending anything.

- An API key supplied by the environment variable `DEEPSEEK_API_KEY`. Keep it
  outside the repository and command history.
- `--execute BATCH_ID` using the exact ID printed by preview.
- `--max-calls N` limiting the number of **new requests in this invocation**.
  Each pass consumes one request. The limit counts requests. Total cost depends on token usage and current prices.

The following example is a template for a paid run after approval. Replace
the batch ID only if you intend to make the calls.

```sh
python scripts/judge_interviews.py --export runs/interview_export --run-name experiment1 --execute BATCH_ID --max-calls 2
```

The runner transmits only the blinded messages and model settings to
`https://api.deepseek.com/chat/completions`. It processes requests sequentially
and never retries automatically. The original study used six concurrent workers.
Input hashes are checked before transmission. Directory contents under
`runs/experiment1/` are private. Keep the receipts and progress record together.

Preview again before authorizing another portion. Execution skips saved slots,
including recorded failures. A request is claimed before sending. If a request
fails, the runner records the exception type and stops. An interrupted or
inconsistent claim blocks further execution until it can be reconciled.
Never delete receipts to bypass that check. Different directories do not share
a payment history.

## Audit without sending

After every request has a recorded outcome, run the local audit.

```sh
python scripts/judge_interviews.py --export runs/interview_export --run-name experiment1 --audit
```

This revalidates raw responses and writes `ratings.csv` and `summary.json` under
the chosen run directory. A failed pass contributes missing values. The
separate recovery view uses the same three structural rules as the study.
The plots require usable scores for all nine configurations. No command here
changes the published tables in `evaluation/results/`.
