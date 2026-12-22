# PayGuard MCP

An MCP server that lets Claude look up and score payments in [PayGuard AI](https://github.com/Karinateii), my fraud and compliance platform for cross-border payments.

Ask Claude "which payments need review?" or "why was this payment flagged?" and it answers from PayGuard's data, with the risk factors behind each score.

It runs in **demo mode** out of the box, with five sample payments, so you can try it without a PayGuard account.

## Tools

| Tool | What it does |
|---|---|
| `list_transactions` | Recent payments with risk score, level and review status. Filter by risk level (`Low` to `Critical`) or review status (`Pending`, `Approved`, ...). |
| `get_transaction` | One payment in full, with every risk factor and how many points it added. |
| `analyze_transaction` | Scores a new payment: risk score 0 to 100, risk level, decision (approve, review or reject) and the reasons. |

The two read tools are marked read-only. `analyze_transaction` is not, because on a real PayGuard instance it records the payment.

## Quick start

Needs Python 3.13+ and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/Karinateii/payguard-mcp
cd payguard-mcp
uv sync
```

**Claude Code:**

```bash
claude mcp add payguard -- uv run --directory /path/to/payguard-mcp python server.py
```

**Claude Desktop** (`claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "payguard": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/payguard-mcp", "python", "server.py"]
    }
  }
}
```

Then ask something like "Which payments are waiting for review?" or "Why was demo-txn-101 flagged?"

## Using a real PayGuard instance

Set an API key and the server talks to PayGuard's REST API instead of the demo data:

```bash
claude mcp add payguard \
  -e PAYGUARD_API_KEY=pg_live_... \
  -e PAYGUARD_URL=https://your-payguard-host \
  -- uv run --directory /path/to/payguard-mcp python server.py
```

The key needs the `transactions:read` scope for the lookup tools and `transactions:write` for `analyze_transaction`. `PAYGUARD_URL` defaults to `http://localhost:5054`.

Errors come back to Claude as plain messages ("PayGuard rejected the API key", "No transaction with that ID", "Could not reach PayGuard") rather than as a crash, so it can tell the user what went wrong.

## Does the tool actually help?

I checked with a small eval: the same 8 questions, asked once with the tool and once without. One question is a trap (a payment ID that does not exist). The questions and the scorer are in [`eval/`](eval/), and the raw answers are in [`eval/results/`](eval/results/).

| | Correct | Said it could not know | Made something up |
|---|---|---|---|
| With the PayGuard tool | **8 / 8** | 0 | 0 |
| Without any tools | 1 / 8 (the trap) | 7 | 0 |

What I took from it:

- **The tool is the difference between no answers and correct ones.** Without it Claude had nothing to go on. With it, every answer matched the data, including the factor-by-factor breakdowns.
- **Claude did not invent data without the tool.** It said "I can't know" instead of guessing a score. The trap question also passed with the tool: it reported that demo-txn-999 does not exist rather than making up a score.
- **The baseline has to be clean.** My first "no tool" run was started inside this repo, and Claude Code found the server's code and ran it directly, so it got everything right without the MCP connection. An agent that can read files does not have a real "without the tool" condition unless you run it in an empty folder.
- **The scorer needed a fix too.** It first marked "I can't know whether it was approved or rejected" as correct, because the answer repeats the expected word. It now checks for an abstention before matching facts.

To rerun it: print the prompt with `uv run python eval/prompt.py`, paste it into Claude with and without the server, save the two replies in `eval/results/`, then run `uv run python eval/score.py`.

This is a small, hand-run eval on demo data, one run each. It shows the tool works and that Claude stays honest without it. It does not measure how reliable this is across many runs.

## Tests

```bash
uv run pytest
```

10 tests run each tool over the MCP protocol in-process, and check the error handling and the real API client against a mocked HTTP server.

One thing the tests caught: in version 2 of the MCP Python SDK, an ordinary exception inside a tool is hidden from the model, which only sees "Error executing tool". Errors meant for the user have to be raised as `ToolError` to reach Claude, so `PayGuardError` subclasses it.

## Notes

- The scoring in demo mode is a small illustrative rule set written for this demo, not PayGuard's real scoring model.
- PayGuard itself is a separate, private codebase. This repo only contains the connector.

## License

MIT
