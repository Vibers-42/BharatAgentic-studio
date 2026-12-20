# How Evaluation Works

Evaluation tests an agent with questions generated from its connected documents. Only editors can start or view runs.

## Generating Test Questions

The system reads document chunks of at least 200 characters and picks up to 20 spread evenly across them. A helper model (`groq`, or `local` in local-only mode) writes one question and short reference answer per chunk, skipping duplicates.

Using the document titles and short topic lines, the helper model writes 8 extra questions about missing topics. For each, the system searches the top 3 chunks and drops any question the model says those chunks answer (or replies unreadable). Up to 5 uncovered questions are kept.

Finally, the helper model translates up to 15 covered questions into Telugu script.

## Scoring Accuracy and Faithfulness

Each English question runs through `run_pipeline`. Refusals or missing answers on covered questions count as incorrect. Otherwise, a judge model grades the answer against the question and reference (`gemini` if the agent uses `groq`, `groq` otherwise, or `local_small` in local-only mode). Accuracy is correct divided by graded covered questions (target: ≥ 80%).

Faithfulness comes from the pipeline's `claims` list: supported claims divided by total claims, averaged over non-refused covered answers (target: ≥ 0.85).

## Refusals and Telugu Retrieval

Uncovered questions pass if blocked, empty, or containing a built-in refusal phrase (including "I don't know").

Telugu questions skip generation. Each is embedded and searched for the top 5 chunks; a hit matches the source chunk or a neighbor (`chunk_index` ±1) in the same document.

## Comparing Two Runs

Two finished runs of the same agent compare score deltas (`b − a`) for accuracy, faithfulness, refusal rate, Telugu hits, and median time (`ms_p50`, lower is better). Same `set_id` runs also list changed verdicts.
