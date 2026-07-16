#!/usr/bin/env python3
import sys as _s; _s.dont_write_bytecode = True
"""
Tool Factory — the gate every agent tool passes before it reaches the belt.

  python factory.py list              → registry: every tool that loads cleanly (in/out)
  python factory.py new <name>        → BUILDER: scaffold a new tool + its golden test
  python factory.py run <tool> [args] → run a tool
  python factory.py smoke [tool]      → VALIDATOR 1: does every tool actually RUN?
  python factory.py test [tool]       → VALIDATOR 2: golden tests — the regression net
  python factory.py bless <tool>      → lock current output as golden (ONLY when verified)
  python factory.py gate [tool]       → smoke + test together: the full belt gate

Contract: a tool is tools/<name>.py exporting META (dict) + run(input) -> dict.
Golden cases: tools/tests/golden/<name>/<case>.input.(txt|json) + <case>.expected.json

Zero dependencies. Python 3.8+. Standard library only, on purpose.
"""
import sys, os, json, glob, importlib.util, runpy

ROOT = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(ROOT, "tools")
GOLDEN = os.path.join(TOOLS, "tests", "golden")


# ─────────────────────────────────────────────── registry

def load_tools():
    """Import every tools/*.py that exports META + run. A tool that raises on import
    is silently skipped — it simply never reaches the belt. That's the point."""
    tools = {}
    for f in sorted(glob.glob(os.path.join(TOOLS, "*.py"))):
        name = os.path.basename(f)[:-3]
        if name.startswith("_"):
            continue
        spec = importlib.util.spec_from_file_location(name, f)
        m = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(m)
        except Exception:
            continue
        if hasattr(m, "META") and hasattr(m, "run"):
            tools[m.META["name"]] = (m, f)
    return tools


def cmd_list(tools):
    print(f"\nTool Factory — {len(tools)} tool(s)\n" + "-" * 48)
    for name, (m, _) in tools.items():
        meta = m.META
        print(f"• {name}   [{meta.get('category','')}]   {meta.get('cost','')}")
        print(f"    {meta['description']}")
        print(f"    in : {meta['input']}")
        print(f"    out: {meta['output']}\n")


def _load_input(path):
    return open(path).read() if path.endswith(".txt") else json.load(open(path))


# ─────────────────────────────────────────────── the builder

TEMPLATE = '''"""{name} — one job, stated in one line.

Rule: no hardcoded data. Everything that changes between runs comes in via `input`.
"""

META = {{
    "name": "{name}",
    "category": "general",       # group it on the belt
    "cost": "free",              # free | cheap | $$ — agents should know before calling
    "description": "TODO: what this does, in one line an agent can route on.",
    "input": {{"example_field": "str — what it means"}},
    "output": {{"ok": "bool", "result": "what comes back"}},
}}

# The smoke case: a known-good input this tool can ALWAYS run on, with no side effects.
# `factory.py smoke` fires this. No SMOKE + no golden test = UNVERIFIED = not belt-ready.
SMOKE = {{"example_field": "hello"}}

# If this tool touches the outside world (browser, network write, a sheet, a payment),
# uncomment the next line and give it a dry_run instead — see README "Live tools".
# SMOKE_UNSAFE = True


def run(input):
    """Take a dict, return a dict. Deterministic: same input -> same output."""
    value = input.get("example_field", "")
    return {{"ok": True, "result": value.upper()}}


if __name__ == "__main__":
    import sys, json
    print(json.dumps(run(json.loads(sys.argv[1]) if len(sys.argv) > 1 else SMOKE), indent=2))
'''

GOLDEN_INPUT = '{\n  "example_field": "hello"\n}\n'


def cmd_new(name):
    """BUILDER — scaffold a tool + its golden case so the gate is reachable from minute one."""
    path = os.path.join(TOOLS, f"{name}.py")
    if os.path.exists(path):
        print(f"❌ {path} already exists — edit it, don't clobber it.")
        return False
    os.makedirs(TOOLS, exist_ok=True)
    open(path, "w").write(TEMPLATE.format(name=name))

    d = os.path.join(GOLDEN, name)
    os.makedirs(d, exist_ok=True)
    open(os.path.join(d, "smoke.input.json"), "w").write(GOLDEN_INPUT)

    print(f"""
🔨 Built {name}

   tool   : tools/{name}.py
   golden : tools/tests/golden/{name}/smoke.input.json

   Next, in order:
     1. Edit tools/{name}.py     — write META + run(), delete the example logic
     2. python factory.py run {name} '{{"example_field":"hi"}}'   — see it work
     3. python factory.py smoke {name}     — prove it runs
     4. python factory.py bless {name}     — lock the output as golden (ONLY if correct!)
     5. python factory.py gate {name}      — the full gate. Green = belt-ready.
""")
    return True


# ─────────────────────────────────────────────── validator 1: smoke

def cmd_smoke(tools, only=None):
    """Verify-before-add gate: every tool must actually RUN on a known input and return
    sane output. A tool declares SMOKE = {input}. Side-effecting tools set SMOKE_UNSAFE = True
    (verified by a logged live run instead of auto-firing). Neither + no golden = UNVERIFIED."""
    print("\n🔬 smoke — does each tool actually run + return sane output?\n" + "-" * 52)
    ok = warn = none = fail = 0
    for name, (m, _) in tools.items():
        if only and name != only:
            continue
        has_golden = os.path.isdir(os.path.join(GOLDEN, name))
        smoke = getattr(m, "SMOKE", None)
        covered = getattr(m, "SMOKE_COVERED", None)
        if getattr(m, "SMOKE_UNSAFE", False):
            print(f"  ⚠️  {name}: side-effects → verify by live run (auto-smoke skipped)"); warn += 1; continue
        if covered:
            print(f"  ✅ {name}: exercised by {covered}'s smoke"); ok += 1; continue
        if smoke is None:
            if has_golden:
                print(f"  ✅ {name}: covered by golden test"); ok += 1
            else:
                print(f"  ❓ {name}: NO smoke + NO golden — UNVERIFIED"); none += 1
            continue
        try:
            out = m.run(smoke)
            if isinstance(out, dict):
                print(f"  ✅ {name}: ran → keys {list(out)[:5]}"); ok += 1
            else:
                print(f"  ❌ {name}: returned non-dict ({type(out).__name__})"); fail += 1
        except Exception as e:
            print(f"  ❌ {name}: EXCEPTION — {e}"); fail += 1
    print(f"\n  {ok} ok · {warn} manual-verify · {none} UNVERIFIED · {fail} FAIL")
    if none or fail:
        print("  → fix UNVERIFIED/FAIL before trusting them in the belt.")
    return fail == 0 and none == 0


# ─────────────────────────────────────────────── validator 2: golden

def cmd_test(tools, only=None):
    total = passed = 0
    fails = []
    for name, (m, _) in tools.items():
        if only and name != only:
            continue
        d = os.path.join(GOLDEN, name)
        if not os.path.isdir(d):
            continue
        for inp in sorted(glob.glob(os.path.join(d, "*.input.*"))):
            case = os.path.basename(inp).split(".input.")[0]
            exp = os.path.join(d, case + ".expected.json")
            if not os.path.exists(exp):
                continue
            total += 1
            try:
                got = m.run(_load_input(inp))
            except Exception as e:
                fails.append((name, case, f"ERROR: {e}")); continue
            if got == json.load(open(exp)):
                passed += 1
            else:
                fails.append((name, case, "output != expected (something changed)"))
    icon = "✅" if not fails else "❌"
    print(f"\n{icon} Golden tests: {passed}/{total} passed")
    for n, c, why in fails:
        print(f"   ❌ {n} / {c}: {why}")
    return not fails


def cmd_bless(tools, name):
    d = os.path.join(GOLDEN, name)
    if name not in tools:
        print(f"❌ unknown tool: {name}"); return False
    if not os.path.isdir(d):
        print(f"❌ no golden dir for {name} — add {d}/<case>.input.json first"); return False
    m = tools[name][0]
    for inp in sorted(glob.glob(os.path.join(d, "*.input.*"))):
        case = os.path.basename(inp).split(".input.")[0]
        got = m.run(_load_input(inp))
        json.dump(got, open(os.path.join(d, case + ".expected.json"), "w"), indent=2)
        print(f"🔒 blessed {name} / {case}")
    print("   ⚠️  bless locks in whatever it returned NOW. Only bless output you've actually read.")
    return True


# ─────────────────────────────────────────────── the gate

def cmd_gate(tools, only=None):
    """The full belt gate: it must RUN (smoke) and it must not have CHANGED (golden)."""
    a = cmd_smoke(tools, only)
    b = cmd_test(tools, only)
    print("\n" + "=" * 52)
    print("  🟢 GATE PASSED — belt-ready." if (a and b) else "  🔴 GATE FAILED — do not add to the belt.")
    print("=" * 52 + "\n")
    return a and b


def cmd_run(tools, name, args):
    if name not in tools:
        print(f"❌ unknown tool: {name}\n   run `python factory.py list` to see what exists.")
        sys.exit(1)
    sys.argv = [name] + args
    runpy.run_path(tools[name][1], run_name="__main__")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "list"
    arg = sys.argv[2] if len(sys.argv) > 2 else None
    if cmd == "new":
        if not arg:
            print("usage: python factory.py new <tool_name>"); sys.exit(1)
        sys.exit(0 if cmd_new(arg) else 1)
    tools = load_tools()
    if cmd == "list": cmd_list(tools)
    elif cmd == "smoke": sys.exit(0 if cmd_smoke(tools, arg) else 1)
    elif cmd == "test": sys.exit(0 if cmd_test(tools, arg) else 1)
    elif cmd == "gate": sys.exit(0 if cmd_gate(tools, arg) else 1)
    elif cmd == "bless":
        if not arg:
            print("usage: python factory.py bless <tool_name>"); sys.exit(1)
        sys.exit(0 if cmd_bless(tools, arg) else 1)
    elif cmd == "run": cmd_run(tools, sys.argv[2], sys.argv[3:])
    else: print(__doc__)
