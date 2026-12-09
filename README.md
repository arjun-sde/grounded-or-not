# Grounded or not

A small, offline checker for claims in an AI support answer. It compares each claim with a policy document and returns `supported` with a quote or `unsupported` with a short reason. Unsupported means the document does not clearly establish the claim; it does not prove the claim is false.

## Run

Python 3.10+ is required. The first run installs spaCy and its small English model in a local `.venv` (internet needed once).

```bash
./run.sh --reference examples/policy.txt --answer "Customers may request a refund within 30 days of purchase, but return shipping is free."
```

You can also pass `--answer-file path/to/answer.txt`. The CLI prints JSON. From Python, call `checker.check(reference_text, answer_text)`.

## Examples and tests

The original policy is in `examples/policy.txt`; `examples/cases.json` contains supported, unsupported, and mixed answers with expected verdicts. After the first run:

```bash
.venv/bin/python -m unittest -v
```

## How it works

spaCy finds sentences and helps identify coordinated clauses. The splitter handles clear independent clauses such as “refunds are allowed, but shipping costs $5” and a simple shared-verb form such as “return and exchange items.” It does not split every “and.”

For each answer claim, the checker searches policy passages for all meaningful lemmatized words, matching numbers and negation. It rejects evidence containing an omitted restrictive word such as “only” or “unless.” A supporting passage is returned as the evidence quote. No API or remote model is called when checking text.

## Known limits

This is a strict word-based baseline, not semantic entailment. It may miss valid paraphrases (“get your money back” versus “refund”), miss implied conditions, or mishandle complex coordinated sentences. With more time, I would add a small human-labeled evaluation set and use it to improve claim extraction and support decisions.
