# Interview results

Among the fine-tuned models, 4B was the smallest with observed mean gaps
under 0.15 points from the teacher on every dimension. At 2B the gaps ranged
from 0.36 to 0.63 points. These are descriptive observations on two instances
of the same story, with two seeds each. We set no equivalence threshold.

At 4B, fine-tuning raised temporal coherence by 0.245 points and lowered
faithfulness by 0.140 points. Both directions held in all four instance and
seed combinations. The smaller models improved on all four dimensions overall.

Scores use strict validation. Parentheses show valid counts. Each model has 280 possible cases.

![Mean interview scores for Base and V1 across four model sizes](../figures/interview-scores.svg)

[Faithfulness](../figures/01-faithfulness.svg) · [Character consistency](../figures/02-character-consistency.svg) · [Plausibility](../figures/03-plausibility.svg) · [Temporal coherence](../figures/04-temporal-coherence.svg)

## Mean score by model

| Model | Faithfulness | Character consistency | Plausibility | Temporal coherence |
| --- | ---: | ---: | ---: | ---: |
| 0.8B-base | 2.638 (276) | 3.290 (276) | 2.877 (276) | 2.787 (277) |
| 0.8B-v1 | 3.103 (273) | 4.033 (273) | 3.615 (273) | 3.043 (279) |
| 2B-base | 2.778 (275) | 3.680 (275) | 3.327 (275) | 3.248 (278) |
| 2B-v1 | 3.353 (272) | 4.312 (272) | 3.864 (272) | 3.382 (280) |
| 4B-base | 4.105 (277) | 4.516 (277) | 4.116 (277) | 3.853 (278) |
| 4B-v1 | 3.971 (273) | 4.615 (273) | 4.245 (273) | 4.095 (275) |
| 9B-base | 3.543 (267) | 4.536 (267) | 4.090 (267) | 3.899 (278) |
| 9B-v1 | 3.874 (269) | 4.606 (269) | 4.223 (269) | 3.835 (278) |
| Teacher | 3.873 (275) | 4.756 (275) | 4.222 (275) | 4.022 (279) |

## Paired difference from Base

Only conditions with two valid scores on a given dimension contribute to
that paired difference. The two marginal means above can use different sets.

![Matched differences by model size and reference](../figures/paired-differences.svg)

| Model minus reference | Faithfulness | Character consistency | Plausibility | Temporal coherence |
| --- | ---: | ---: | ---: | ---: |
| 0.8B-v1 | +0.472 (269) | +0.751 (269) | +0.747 (269) | +0.243 (276) |
| 2B-v1 | +0.566 (267) | +0.629 (267) | +0.536 (267) | +0.137 (278) |
| 4B-v1 | -0.140 (271) | +0.100 (271) | +0.125 (271) | +0.245 (273) |
| 9B-v1 | +0.327 (257) | +0.066 (257) | +0.136 (257) | -0.051 (276) |

## Paired difference from the teacher

| Model minus reference | Faithfulness | Character consistency | Plausibility | Temporal coherence |
| --- | ---: | ---: | ---: | ---: |
| 0.8B-base | -1.232 (271) | -1.465 (271) | -1.347 (271) | -1.236 (276) |
| 0.8B-v1 | -0.780 (268) | -0.731 (268) | -0.612 (268) | -0.975 (278) |
| 2B-base | -1.092 (271) | -1.059 (271) | -0.897 (271) | -0.783 (277) |
| 2B-v1 | -0.524 (267) | -0.453 (267) | -0.363 (267) | -0.634 (279) |
| 4B-base | +0.221 (272) | -0.250 (272) | -0.110 (272) | -0.159 (277) |
| 4B-v1 | +0.101 (268) | -0.142 (268) | +0.022 (268) | +0.095 (274) |
| 9B-base | -0.321 (262) | -0.218 (262) | -0.134 (262) | -0.119 (277) |
| 9B-v1 | +0.000 (264) | -0.152 (264) | +0.008 (264) | -0.177 (277) |

Of 2,520 end passes, 2,457 passed strict validation. Structural recovery adds 58 in the sensitivity analysis.

Of 2,520 start–end passes, 2,502 passed strict validation. Structural recovery adds 14 in the sensitivity analysis.

## Additional checks

Strict validation retained 4,959 of 5,040 passes. The two passes were both
valid for 2,439 cases. Recovery added 72 structurally repairable responses,
leaving nine missing. Across all 48 matched mean differences, the largest
absolute change after structural recovery was 0.0242 points.

The [sampling and citation analysis](diagnostics.md) shows why lexical change
and ID validity need separate interpretation. At 4B, 2 Base and 27 V1 final
answers included an unknown ID. [Four annotated examples](cases.md) examine
how a claim can fit the speaker but lack support, and how the judge can miss
an inference error.

See [study design and limitations](../README.md) for definitions, exclusions, calibration and offline reproduction.
