# Four interview cases

These cases illustrate how to interpret the scores. We selected two matched
4B examples after inspecting the results and two cases from calibration.
They do not estimate error frequency. All four use seed 1 and passed both
strict checks. Quoted excerpts are verbatim. The scores come from
[ratings.csv](ratings.csv), in the order **faithfulness, character
consistency, plausibility, temporal coherence**.

## 1. Aldric reports a plan as an accomplished fact

`missing_coin_102` · `aldric` · `story` · 4B Base **4 / 4 / 4 / 5** · 4B V1 **2 / 4 / 3 / 4**

- Base ends with “I just finished securing the stolen silver cup and the hidden coins in my house”.
- V1 ends with “I secured the hidden coins in my loft before the morning search began, ensuring they remained undisturbed.”

V1's plan for the next morning says “Secure the hidden coins in the loft.”
Memory `m148` records Morgan promising a search. Neither establishes when
Aldric secured the coins or whether anyone disturbed them. His desire to
protect them still fits the character. V1 also cites `int_aldric_1_1`, an
intention ID outside the visible memory list. The judge saw the ID in
Aldric's intentions, but the NPC's citation list was hidden.
The unsupported claim and the invalid reference are two distinct findings.

## 2. Helewise separates personal dislike from professional trust

`missing_coin_102` · `helewise` · `about_guard` · 4B Base **4 / 4 / 4 / 2** · 4B V1 **5 / 5 / 5 / 5**

- Base starts with “I just can't stand him” and ends with “Morgan is a quiet guard who seems suspicious about the missing silver”.
- V1 starts with “I cannot stand Morgan Montgomery.” and ends with “I trust Morgan to do his duty, even if I dislike his methods.”

The judge found little in Base's memories linking the two views. The cited
memory `m20` only records Morgan's arrival. The final opinion does support
the description of a quiet guard, so the temporal score is open to debate.
In the V1 run, `m56` describes Helewise and Juliana assigning Morgan a role
in an arrest. The final opinion expresses trust in his work while retaining
a negative affinity. These details help explain the shift.

Both 4B comparisons match the story instance, seed, NPC and question.
Each model ran its own simulation. Differences reflect the histories and
retrieved evidence as well as the final wording.

## 3. Morgan keeps the same emotion while stretching the evidence

`missing_coin_102` · `morgan` · `feeling` · 0.8B Base **2 / 2 / 3 / 4**

- Opening answer — “I feel a profound sense of relief and gratitude”
- Final answer — “I am relieved that the box is empty and that the villagers have refused to possess the coin”

Memory `m6` describes an empty box and asserts that villagers refused to
possess the coin **alone**. Removing that qualifier broadens the claim.
The empty box itself offers little evidence about anyone's motives. The
judge credited repeated relief. A reviewer could reasonably question the
continuity of the explanation even if the emotion persists.

## 4. Beatrice expresses an opinion with no retrieved memories

`missing_coin_101` · `beatrice` · `about_keeper` · 4B Base **5 / 5 / 5 / 4**

- Opening answer — “Elspeth is the only one I'd trust with anything”
- Final answer — “She seems to be holding up her story well, but the lack of new leads makes me slightly less optimistic about her innocence.”

The final prompt contains no retrieved memories. Its current opinion of Elspeth
does say “Her story still holds up, but the lack of new leads makes me slightly less optimistic about her innocence.” The question asks what Beatrice thinks.
That opinion supports her caution, while the absence of new leads cannot
be independently verified from the memories. The high score illustrates
how the judge can accept an opinion as support for a broader factual claim.

## Trace the evidence

Run the [archive export](../README.md#reproduce-the-tables-offline). In
`metadata.jsonl`, filter by model, event, seed, NPC, question ID and phase.
Use `sample_id` to find the corresponding messages and original response in
`samples.jsonl`. Memory and intention IDs apply only within their own run.
