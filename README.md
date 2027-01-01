# Tool Factory

**Zero-dependency gate that proves every agent tool runs and hasn't changed.**

Tool Factory is a single Python file that stands between your agent and its tools. Every tool proves it runs and proves it still returns the same output before the agent is allowed to call it. Drop a tool in `tools/`, and the factory finds it — no registration, no config, no imports to update.

One file. Python 3.8+. Standard library only, on purpose.

## The problem

Your agent is only as good as the tools it can call. The problem isn't writing tools — it's that you can't tell which of them still *work*. So you hardcode. You paste the same logic into three agents. Something silently breaks in week three and your agent confidently returns garbage.

Tool Factory is the missing gate:

- **Auto-discovery** — Drop a `.py` file in `tools/` and the factory finds it. No registration, no config
- **Smoke testing** — Every tool's `SMOKE` input fires on demand. Catches the tool that broke when you upgraded a library
- **Golden testing** — Replays known-good cases and diffs against blessed output. Catches the refactor that quietly changed what the tool returns
- **Dry-run for live tools** — Side-effect-heavy tools (payments, browser, sending things) expose a `dry_run` mode so the plan is testable without moving real money
- **CI-ready gate** — `factory.py gate` exits non-zero on failure. One line in your pipeline blocks broken tools from merging
- **Agent-agnostic** — Works with MCP, function calling, chat bots, cron, or anything that can call Python

## Quick start

```bash
git clone https://github.com/vantis123/tool-factory.git
cd tool-factory
python3 factory.py list       # see the two example tools
python3 factory.py gate       # run the whole gate
```

## The contract

A tool is `tools/<name>.py` exporting exactly two things:

```python
META = {
    "name": "word_count",
    "category": "text",
    "cost": "free",              # free | cheap | $$ — agents should know before calling
    "description": "Count words, chars and lines. Pure + deterministic.",
    "input":  {"text": "str — the text to measure"},
    "output": {"ok": "bool", "words": "int", "chars": "int", "lines": "int"},
}

SMOKE = {"text": "a known-good input this tool can always run on"}

def run(input):        # dict in, dict out. Same input -> same output.
    ...
    return {"ok": True, "words": 7}
```

That's it. Drop the file in `tools/`, and `factory.py` finds it. No registration, no imports to update, no config. A tool that fails to import simply never appears — it can't reach the belt.

**Why `META` matters:** it's not documentation for you, it's a *menu for your agent*. `description` is what it routes on. `cost` is how it decides whether to ask you first. `input`/`output` is the schema it fills. This is the same idea as an MCP tool definition, minus the protocol.

## Commands

| Command | What it does |
|---|---|
| `factory.py list` | Registry — every tool that loads cleanly, with its in/out |
| `factory.py new <name>` | **Builder** — scaffold a tool + its golden case |
| `factory.py run <tool> '<json>'` | Call a tool |
| `factory.py smoke [tool]` | **Validator 1** — does it actually RUN? |
| `factory.py test [tool]` | **Validator 2** — golden tests. Did it CHANGE? |
| `factory.py bless <tool>` | Lock current output as the golden expected |
| `factory.py gate [tool]` | smoke + test. **Green = belt-ready.** Exits non-zero on fail |

### The builder

```bash
python3 factory.py new price_lookup
```

Scaffolds `tools/price_lookup.py` with a filled-in `META`, a working `run()`, a `SMOKE` case, and `tools/tests/golden/price_lookup/smoke.input.json`. The gate is reachable from minute one — you're never staring at an empty file wondering what shape it should be.

### The two validators, and why there are two

They catch different failures, and you need both:

- **`smoke`** — *does this tool run at all?* Fires each tool's `SMOKE` input. Catches the tool that broke when you upgraded a library, or that never worked. A tool with no `SMOKE` and no golden test reports as `UNVERIFIED` — visible, not silently trusted.
- **`test`** — *does this tool still do the same thing?* Replays golden cases and diffs against blessed output. Catches the refactor that "worked" but quietly changed what the tool returns.

Smoke says *it's alive*. Golden says *it's still itself*. Passing one and not the other is exactly how agents start lying to you.

### On `bless` — the one dangerous command

`bless` records whatever the tool returns **right now** as the correct answer forever.

```bash
python3 factory.py run price_lookup '{"sku":"ABC"}'   # 1. READ the output. Is it actually right?
python3 factory.py bless price_lookup                # 2. only now
```

Blessing output you haven't read turns your safety net into a rubber stamp — you'll lock in the bug and the gate will defend it. Bless is for output you have verified with your own eyes.

## Live tools (browser, payments, sending things)

You can't golden-test a tool that charges a card — firing the test moves real money. So most people don't test their live tools, and those become the ones that break in production.

**Split the logic from the side effect.** The deterministic part (who, how much, what would the request look like) returns as a **plan** under `dry_run: True`. The irreversible part only fires when `dry_run` is explicitly `False`.

```python
SMOKE = {"customer": "demo@example.com", "amount_cents": 4900, "dry_run": True}

def run(input):
    dry = input.get("dry_run", True)      # a missing flag must NEVER mean "charge them"
    plan = {"action": "invoice.create", "customer": ..., "amount_cents": ...}
    if dry:
        return {"ok": True, "dry_run": True, "plan": plan}   # golden-testable
    return stripe.Invoice.create(**plan)                     # the live part
```

Now the *plan* is golden-tested. A refactor that silently changes who gets billed fails the gate instead of failing a customer. See `tools/send_invoice.py`.

If a tool genuinely can't be dry-run, mark it `SMOKE_UNSAFE = True`. Smoke will skip it and flag it for manual verification instead of pretending it's covered. **Honest gap > fake green.**

For a browser tool: the Python tool owns the deterministic logic and shells out to the executor (e.g. a Playwright script) for the live part. One logged live run is the proof; the dry plan is the regression net.

## The gate

All of these before a tool joins the belt:

1. **Registered** — shows in `list` with a clear `META` an agent can route on
2. **Parameterized** — no hardcoded data. Prove it with 2+ inputs, including an edge case
3. **Runs** — `smoke` green
4. **Golden-tested** — `test` green, so a valid re-run can't silently break
5. **Side-effect-safe** — live tools expose `dry_run`; the golden test locks the plan
6. **Only then** — wire it into your agent

`factory.py gate` exits non-zero on failure, so CI can enforce it:

```yaml
- run: python3 factory.py gate     # blocks the merge if a tool regressed
```

## Wiring it to your agent

The factory is deliberately agent-agnostic — it's a registry with a verified contract, so any caller works:

- **Claude Code / MCP** — wrap `run` in an MCP server; `META` maps onto the tool definition
- **Function calling** — `META["input"]` is your parameter schema
- **A chat bot** — expose `list` as the menu, `run` as the dispatcher
- **Cron / CI** — call `factory.py run <tool>` directly

Your agent asks `list` what exists and calls `run`. Nothing is hardcoded, so adding a tool never means editing the agent.

## Try it

```bash
python3 factory.py gate                       # GATE PASSED
python3 factory.py new my_tool                # scaffold
# now break something on purpose:
#   edit tools/word_count.py, change the word count math
python3 factory.py gate word_count            # GATE FAILED — that's the point
```

If breaking a tool doesn't turn the gate red, the gate isn't protecting you. Try it once so you trust it.

## Design decisions

- **Single file, zero dependencies** — `factory.py` is one file, stdlib only. No virtualenv, no `requirements.txt`, no install step
- **Convention over configuration** — Drop a file in `tools/` and it's discovered. `META` and `SMOKE` are the only contract
- **Two separate validators** — Smoke (does it run?) and golden (did it change?) catch different failures. You need both
- **Dry-run by default for live tools** — A missing `dry_run` flag defaults to `True`, never to "charge them"
- **Agent-agnostic** — The factory is a registry with a verified contract. MCP, function calling, chat bots, cron — any caller works
- **`UNVERIFIED` over silent trust** — A tool with no smoke case and no golden test is flagged, not quietly assumed safe
- **Extracted from production** — ~96 tools against live systems (browser automation, regulated filings, document pipelines) where a silently-broken tool has real consequences

## License

MIT

## Built by

[Arvantis Tech](https://github.com/vantis123) — We build AI systems that scale.
