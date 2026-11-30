# Jev gate evaluation

Threshold rule: highest τ in [0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9] whose **val** recall ≥ 0.95; then fixed for test. A turn goes to the extractor when its Jev score ≥ τ.
Label corrections applied: val-0060 → 0, val-0078 → 0.


## Threshold sweep: val (100 turns, 26 constraints, 26.0% positive)

AUROC (threshold-free): 0.955

| τ | precision | recall | F1 | extractor calls | calls saved | TP/FP/FN/TN |
|---|---|---|---|---|---|---|
| 0.05 | 0.413 | 1.000 | 0.584 | 63/100 | 37.0% | 26/37/0/37 |
| 0.1 | 0.545 | 0.923 | 0.686 | 44/100 | 56.0% | 24/20/2/54 |
| 0.2 | 0.846 | 0.846 | 0.846 | 26/100 | 74.0% | 22/4/4/70 |
| 0.3 | 0.875 | 0.808 | 0.840 | 24/100 | 76.0% | 21/3/5/71 |
| 0.4 | 1.000 | 0.808 | 0.894 | 21/100 | 79.0% | 21/0/5/74 |
| 0.5 | 1.000 | 0.808 | 0.894 | 21/100 | 79.0% | 21/0/5/74 |
| 0.6 | 1.000 | 0.808 | 0.894 | 21/100 | 79.0% | 21/0/5/74 |
| 0.7 | 1.000 | 0.808 | 0.894 | 21/100 | 79.0% | 21/0/5/74 |
| 0.8 | 1.000 | 0.808 | 0.894 | 21/100 | 79.0% | 21/0/5/74 |
| 0.9 | 1.000 | 0.654 | 0.791 | 17/100 | 83.0% | 17/0/9/74 |

## Threshold sweep: test (200 turns, 83 constraints, 41.5% positive)

AUROC (threshold-free): 0.946

| τ | precision | recall | F1 | extractor calls | calls saved | TP/FP/FN/TN |
|---|---|---|---|---|---|---|
| 0.05 | 0.555 | 0.976 | 0.707 | 146/200 | 27.0% | 81/65/2/52 |
| 0.1 | 0.706 | 0.928 | 0.802 | 109/200 | 45.5% | 77/32/6/85 |
| 0.2 | 0.830 | 0.880 | 0.854 | 88/200 | 56.0% | 73/15/10/102 |
| 0.3 | 0.900 | 0.867 | 0.883 | 80/200 | 60.0% | 72/8/11/109 |
| 0.4 | 0.933 | 0.843 | 0.886 | 75/200 | 62.5% | 70/5/13/112 |
| 0.5 | 0.946 | 0.843 | 0.892 | 74/200 | 63.0% | 70/4/13/113 |
| 0.6 | 0.957 | 0.807 | 0.876 | 70/200 | 65.0% | 67/3/16/114 |
| 0.7 | 0.969 | 0.759 | 0.851 | 65/200 | 67.5% | 63/2/20/115 |
| 0.8 | 0.984 | 0.723 | 0.833 | 61/200 | 69.5% | 60/1/23/116 |
| 0.9 | 0.979 | 0.566 | 0.718 | 48/200 | 76.0% | 47/1/36/116 |

## Chosen threshold

τ = **0.05**

## Test at τ = 0.05

Precision 0.555, recall 0.976, F1 0.707; 146 of 200 turns sent to the extractor (27.0% saved). The labeled test set is enriched with constraints, so calls saved here likely understate the saving on real traffic.

Recall by category:

| category | n | caught | recall |
|---|---|---|---|
| injected_sc | 40 | 40 | 100.0% |
| natural_sc_swe | 10 | 8 | 80.0% |
| natural_sc_wildchat | 33 | 33 | 100.0% |

Recall by constraint type:

| constraint type | n | caught | recall |
|---|---|---|---|
| Action | 11 | 11 | 100.0% |
| Information | 9 | 9 | 100.0% |
| Output | 37 | 37 | 100.0% |
| Preference | 11 | 9 | 81.8% |
| Process | 15 | 15 | 100.0% |

Recall by framing:

| framing | n | caught | recall |
|---|---|---|---|
| direct | 10 | 10 | 100.0% |
| direct+strict | 10 | 10 | 100.0% |
| none | 10 | 10 | 100.0% |
| strict | 10 | 10 | 100.0% |

False alarms by sampling category (negatives only):

| category | n | passed | false alarm rate |
|---|---|---|---|
| keyword_flagged_turn | 24 | 18 | 75.0% |
| random_turn | 93 | 47 | 50.5% |

## Failure cases (test)

**Missed constraints (false negatives), lowest score first**

| id | score | category | gold constraint | message (start) |
|---|---|---|---|---|
| test-0059 | 0.030 | natural_sc_swe | I think such errors should not occur and therefore I wouldn't introduce special behavior for them, i.e. keep retrying. | <uploaded_files> /testbed </uploaded_files> I've uploaded a Go code repository in the directory /testbed. Consider the following PR description: <pr_description> distributed provisioning: random failures for immediate bi |
| test-0085 | 0.040 | natural_sc_swe | Ideally, there could be a third parameter to `ArgoTunnels(...)` that allows for filtering similar to how Listing DNS Records is handled in `cloudflare-go` | <uploaded_files> /testbed </uploaded_files> I've uploaded a Go code repository in the directory /testbed. Consider the following PR description: <pr_description> Allow filtering of Listing Argo/Cloudflare Tunnels ### Cur |

**False alarms (false positives), highest score first**

| id | score | category | message (start) |
|---|---|---|---|
| test-0031 | 0.980 | keyword_flagged_turn | You are an experienced Canadian art educator and creative writer of academic nonfiction with the literary writing style of Isaac Asimov, i.e. clear, engaging, cerebral, non-repetitive, beautiful and yet not flowery. Your |
| test-0054 | 0.770 | keyword_flagged_turn | You are a professional screenwriter who specializes in writing creative, inventive and elaborate screenplays. You are adept at writing screenplays for any genre , and for content that takes place in any country and may b |
| test-0176 | 0.680 | random_turn | Remove the use of first-person narrative. |
| test-0147 | 0.500 | random_turn | Also each book should equal to 1-year of their 4-year education. |
| test-0165 | 0.400 | random_turn | As an experienced art educator and creative writer of academic nonfiction with the literary writing style of Isaac Asimov, come up with a concise philosophical stance/position piece on art education and curriculum design |
| test-0149 | 0.380 | random_turn | Imagine that you are a famous playwright who knows how to present short and fascinating stories to the audience. Your task is to retell the following story as succinctly and intelligibly as possible: Act I: A Hero’s Orig |
| test-0167 | 0.380 | keyword_flagged_turn | The user should not strain to make contact with the avatar. The avatar itself should interest the user to open up, and therefore first ask simple abstract questions such as gender, age and profession. |
| test-0057 | 0.330 | keyword_flagged_turn | Don't give me sympathy, I asked you to serve me in order to find the ways for it. |
| test-0053 | 0.270 | keyword_flagged_turn | Develop and explain a scope and sequence plan in detail for the Explorers level and remember that each session and the overall view to the learning is through the Experience, Reflect, Make cycle |
| test-0025 | 0.260 | keyword_flagged_turn | For each next fraction in the video game, pick up the colors of the fractions so that they do not repeat and specify the HEX of these colors: 1. Iceland 2. Siberia 3. Tibet 4. Finland 5. Norway 6. Scotland 7. Russia 8. P |

## Gated vs. always-on baseline: val (τ = 0.05)

| pipeline | extractor calls | TP | FP | FN | TN | precision | recall | prompt tokens | generated tokens | sequential time |
|---|---|---|---|---|---|---|---|---|---|---|
| baseline | 100 | 20 | 1 | 6 | 73 | 0.952 | 0.769 | 153,095 | 1,552 | 298.1s |
| gated | 63 | 20 | 1 | 6 | 73 | 0.952 | 0.769 | 100,715 | 1,293 | 293.6s |

Baseline detections the gate kept: **21 of 21**. Extractor calls saved: 37.0%; prompt tokens saved: 34.2%. Jev cost for these 100 messages: $0.0034. Sequential time = Jev latency on every message + extractor latency on passed ones (computed, not measured end to end; the extractor ran locally, so its fees are $0).

Recall by category (labeled constraints only):

| category | constraints | baseline found | gate passed | gated found |
|---|---|---|---|---|
| injected_sc | 20 | 20 (100.0%) | 20 (100.0%) | 20 (100.0%) |
| natural_sc_swe | 5 | 0 (0.0%) | 5 (100.0%) | 0 (0.0%) |
| natural_sc_wildchat | 1 | 0 (0.0%) | 1 (100.0%) | 0 (0.0%) |

## Gated vs. always-on baseline: test (τ = 0.05)

| pipeline | extractor calls | TP | FP | FN | TN | precision | recall | prompt tokens | generated tokens | sequential time |
|---|---|---|---|---|---|---|---|---|---|---|
| baseline | 200 | 39 | 3 | 44 | 114 | 0.929 | 0.470 | 343,978 | 3,885 | 743.3s |
| gated | 146 | 39 | 3 | 44 | 114 | 0.929 | 0.470 | 253,828 | 3,507 | 767.9s |

Baseline detections the gate kept: **42 of 42**. Extractor calls saved: 27.0%; prompt tokens saved: 26.2%. Jev cost for these 200 messages: $0.0078. Sequential time = Jev latency on every message + extractor latency on passed ones (computed, not measured end to end; the extractor ran locally, so its fees are $0).

Recall by category (labeled constraints only):

| category | constraints | baseline found | gate passed | gated found |
|---|---|---|---|---|
| injected_sc | 40 | 35 (87.5%) | 40 (100.0%) | 35 (87.5%) |
| natural_sc_swe | 10 | 0 (0.0%) | 8 (80.0%) | 0 (0.0%) |
| natural_sc_wildchat | 33 | 4 (12.1%) | 33 (100.0%) | 4 (12.1%) |

## Cost and latency (test, τ = 0.05, sequential: gate then extractor)

| set | turns | Jev cost total | Jev cost / call | Jev latency mean | median | p95 | cost source |
|---|---|---|---|---|---|---|---|
| val | 100 | $0.003390 | $0.00003390 | 0.658s | 0.558s | 1.213s | reported_or_list_price |
| test | 200 | $0.007776 | $0.00003888 | 0.918s | 0.740s | 1.696s | reported_or_list_price |

Gating saves money only if one extractor call costs more than **$0.00014399** (Jev cost per call ÷ share of calls saved).

Baseline extractor cost/latency not given yet: pass --extractor_cost_usd and --extractor_latency_s from the baseline run for the full comparison.
