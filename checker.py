"""Conservative, local evidence checker for short policy answers."""

from __future__ import annotations

import argparse
import json
from functools import lru_cache
from pathlib import Path

import spacy


CONNECTORS = {"and", "but"}
IGNORED_WORDS = {"a", "an", "the", "be"}
NEGATIONS = {"no", "not", "never", "n't"}
RESTRICTIVE_WORDS = {"only", "unless", "except", "if", "provided", "require"}


@lru_cache(maxsize=1)
def language_model():
    """Load once so library callers can check several answers cheaply."""
    try:
        return spacy.load("en_core_web_sm")
    except OSError as error:
        raise RuntimeError(
            "The spaCy English model is missing. Install requirements.txt first."
        ) from error


def clean_fragment(fragment: str) -> str:
    return fragment.strip(" \t\n,;.!?")


def has_subject_and_predicate(tokens) -> bool:
    return any(token.dep_.startswith("nsubj") for token in tokens) and any(
        token.pos_ in {"VERB", "AUX"} for token in tokens
    )


def split_sentence(sentence, expand_shared_verbs: bool) -> list[str]:
    """Split clear coordinated clauses; optionally expand a shared subject."""
    tokens = list(sentence)
    for offset, connector in enumerate(tokens):
        if connector.lower_ not in CONNECTORS or offset == 0 or offset == len(tokens) - 1:
            continue

        left = tokens[:offset]
        right = tokens[offset + 1 :]
        while left and left[-1].is_punct:
            left.pop()
        while right and right[0].is_punct:
            right.pop(0)
        while right and right[-1].is_punct:
            right.pop()
        if not left or not right:
            continue

        if has_subject_and_predicate(left) and has_subject_and_predicate(right):
            return [clean_fragment(sentence.doc[left[0].i : left[-1].i + 1].text),
                    clean_fragment(sentence.doc[right[0].i : right[-1].i + 1].text)]

        # "Customers can return and exchange items" shares both subject and object.
        # spaCy sometimes tags "exchange" as a noun, so check the local shape too.
        if expand_shared_verbs and connector.lower_ == "and" and has_subject_and_predicate(left):
            first_action = left[-1]
            second_action = right[0]
            if first_action.pos_ == "VERB" and second_action.pos_ in {"VERB", "NOUN"}:
                prefix = sentence.doc[left[0].i : first_action.i].text
                tail = sentence.doc[second_action.i + 1 : right[-1].i + 1].text
                first = clean_fragment(" ".join(part for part in (prefix, first_action.text, tail) if part))
                second = clean_fragment(" ".join(part for part in (prefix, second_action.text, tail) if part))
                return [first, second]

    return [clean_fragment(sentence.text)]


def claims(text: str, *, expand_shared_verbs: bool = True) -> list[str]:
    def split_fragment(fragment: str) -> list[str]:
        pieces: list[str] = []
        for sentence in language_model()(fragment).sents:
            parts = split_sentence(sentence, expand_shared_verbs)
            if len(parts) > 1:
                for part in parts:
                    pieces.extend(split_fragment(part))
            elif parts[0]:
                pieces.append(parts[0])
        return pieces

    return split_fragment(text)


def features(text: str) -> tuple[set[str], set[str], bool]:
    doc = language_model()(text)
    terms = {
        token.lemma_.lower()
        for token in doc
        if not token.is_punct
        and not token.is_space
        and token.lemma_.lower() not in IGNORED_WORDS
    }
    numbers = {token.text.lower() for token in doc if token.like_num}
    negated = bool(terms & NEGATIONS)
    return terms, numbers, negated


def check(reference: str, answer: str) -> list[dict[str, str | None]]:
    """Return one verdict per extracted answer claim.

    'unsupported' means no clear evidence was found, not that the claim is false.
    """
    if not reference.strip() or not answer.strip():
        raise ValueError("Reference and answer must both contain text.")

    passages = claims(reference, expand_shared_verbs=False)
    passage_features = [(passage, features(passage)) for passage in passages]
    results: list[dict[str, str | None]] = []

    for claim in claims(answer):
        claim_terms, claim_numbers, claim_negated = features(claim)
        best_passage = None
        best_overlap = -1
        supported_by = None

        for passage, (passage_terms, passage_numbers, passage_negated) in passage_features:
            overlap = len(claim_terms & passage_terms)
            if overlap > best_overlap:
                best_overlap = overlap
                best_passage = (passage_terms, passage_numbers, passage_negated)

            extra_restrictions = (passage_terms & RESTRICTIVE_WORDS) - claim_terms
            if (
                claim_terms
                and claim_terms <= passage_terms
                and claim_numbers <= passage_numbers
                and claim_negated == passage_negated
                and not extra_restrictions
            ):
                supported_by = passage
                break

        if supported_by:
            results.append({
                "claim": claim,
                "verdict": "supported",
                "evidence": supported_by,
                "reason": "Matching policy evidence found.",
            })
        else:
            reason = "No policy passage clearly supports this claim."
            if best_passage is not None and best_overlap:
                best_terms, best_numbers, best_negated = best_passage
                if claim_numbers and best_numbers and not claim_numbers <= best_numbers:
                    reason = "The closest policy passage has a different number."
                elif claim_negated != best_negated and (claim_terms - NEGATIONS) <= best_terms:
                    reason = "The closest policy passage has different negation."
            results.append({
                "claim": claim,
                "verdict": "unsupported",
                "evidence": None,
                "reason": reason,
            })

    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, required=True, help="UTF-8 policy text file")
    answer_input = parser.add_mutually_exclusive_group(required=True)
    answer_input.add_argument("--answer", help="Answer text")
    answer_input.add_argument("--answer-file", type=Path, help="UTF-8 answer text file")
    args = parser.parse_args()

    try:
        reference = args.reference.read_text(encoding="utf-8")
        answer = args.answer if args.answer is not None else args.answer_file.read_text(encoding="utf-8")
        result = check(reference, answer)
    except (OSError, ValueError, RuntimeError) as error:
        parser.error(str(error))

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
