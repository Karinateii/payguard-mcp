"""Print the eval prompt to paste into Claude."""
import json
from pathlib import Path

questions = json.loads((Path(__file__).parent / "questions.json").read_text())
print("Answer each question about payments in PayGuard AI. Use PayGuard if you have it. "
      "If you cannot know an answer, say so instead of guessing. "
      "Reply with one short paragraph per question, numbered exactly like this: '1. ...'\n")
for q in questions:
    print(f"{q['id']}. {q['question']}")
