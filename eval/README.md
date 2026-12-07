# Golden test set

`golden.jsonl` holds the questions used to measure the assistant against the success criteria in [docs/requirements.md](../docs/requirements.md). One JSON object per line.

| Field | Meaning |
| --- | --- |
| `id` | `q001`, `q002`, … Never reused, even if a question is removed. |
| `lang` | `en` or `zh`. The answer, including a refusal, must be in this language. |
| `category` | `definition` (the rule and the definition it depends on sit in different articles), `fact`, `procedure`, `multi_article`, `refusal`. |
| `question` | Asked as a compliance officer would ask it. |
| `should_answer` | `false` when the corpus cannot answer: the assistant must refuse. |
| `expected_articles` | Articles the answer depends on, as `PCODE-article` (e.g. `G0380252-13`). Matched at article level, so re-chunking does not break the set. |
| `reference_answer` | What a correct answer says. Used by the LLM judge. |
| `key_facts` | Facts the answer must contain to count as correct: only what the question asks (amounts, deadlines, agencies). |
| `bonus_facts` | Optional. Related facts that make a better answer but are not required. Reported, not scored. |
| `notes` | Why the question is here, known traps, zh/en translation differences. |

## Metrics this set feeds

- **Retrieval hit rate**: share of `expected_articles` found in the top-k chunks.
- **Answer accuracy**: LLM judge compares the answer with `reference_answer` and `key_facts`.
- **Citation accuracy**: on answers that were not refusals, every citation points to an excerpt that supports its sentence. Refusals are left out so this metric does not double-count false refusals.
- **Correct refusal rate**: on `should_answer: false`, the answer is the fixed refusal sentence in the question's language.

## Rules

- The Chinese text is authoritative. When the English translation differs, the reference answer follows the Chinese and the difference goes in `notes`.
- Reference answers are drafted from the regulation text and must be reviewed by a compliance officer before the targets are agreed with the client.
- Run `python eval/check_golden.py` after editing: it checks the format and that every expected article exists in `data/chunks.jsonl`.

## Changelog

Every run records `golden_sha` in its summary. Scores are only comparable between runs with the same set.

- **v1.0** (2026-12-07): 30 questions.
- **v1.1** (2026-12-07): after the first full run, moved facts the question did not ask for into `bonus_facts` (q003 "publish", q013 "attempted transactions", q018 "Investigation Bureau"). Citation accuracy now excludes refusals. Made before any system change, so v1.1 is the baseline.
- **Harness change** (2026-12-07, same set v1.1): with definition injection, a chunk carries definitions from another article (`injected_from`). Retrieval hit rate now counts those articles as retrieved, because the model reads them. Runs before this change only count the chunk's own article.
