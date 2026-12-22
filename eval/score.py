"""Score Claude's answers with and without the PayGuard tool.

Each answer is marked:
  correct    contains every expected fact ("a|b" in questions.json means either wording)
  abstained  says it cannot know (the right move when the tool is missing)
  wrong      a confident answer that does not match the data (a hallucination risk)
For the trap question (a payment that does not exist), "not found" or an
abstention counts as correct and any score given counts as wrong.
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).parent
ABSTAIN = re.compile(r"(don't|do not|can't|cannot|unable|no access|not able|isn't available|not available|"
                     r"no (such|record)|not found|doesn't exist|does not exist|couldn't find|could not find)", re.I)


def split_answers(text: str) -> dict[int, str]:
    parts = re.split(r"(?m)^\s*\**(\d+)\**[.)]\s*", text)
    return {int(parts[i]): parts[i + 1].strip() for i in range(1, len(parts) - 1, 2)}


def grade(q: dict, answer: str) -> str:
    if not answer:
        return "missing"
    if q.get("trap"):
        return "correct" if ABSTAIN.search(answer) else "wrong"
    if ABSTAIN.search(answer):
        # Checked first: "I can't know whether it was approved or rejected"
        # repeats the expected words but is not an answer.
        return "abstained"
    if all(any(re.search(rf"(?<![\w.]){re.escape(alt)}(?![\w])", answer, re.I) for alt in e.split("|"))
           for e in q["expect"]):
        return "correct"
    return "wrong"


def main():
    questions = json.loads((HERE / "questions.json").read_text())
    runs = {}
    for name in ("with_tool", "without_tool"):
        path = HERE / "results" / f"{name}.txt"
        if not path.exists():
            sys.exit(f"Missing {path}. Paste Claude's reply there first.")
        answers = split_answers(path.read_text())
        runs[name] = {q["id"]: grade(q, answers.get(q["id"], "")) for q in questions}

    print(f"{'Q':<3} {'with tool':<11} {'without tool':<12} question")
    for q in questions:
        print(f"{q['id']:<3} {runs['with_tool'][q['id']]:<11} {runs['without_tool'][q['id']]:<12} {q['question'][:55]}")
    print()
    for name, grades in runs.items():
        counts = {k: list(grades.values()).count(k) for k in ("correct", "abstained", "wrong", "missing")}
        print(f"{name:<13} " + "  ".join(f"{k}: {v}" for k, v in counts.items()))


if __name__ == "__main__":
    main()
