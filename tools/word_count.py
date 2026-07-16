"""word_count — count words, chars and lines in a blob of text.

The simplest possible shape of a factory tool: pure, deterministic, no side effects.
Read this one first. It's the whole contract in 30 lines.
"""

META = {
    "name": "word_count",
    "category": "text",
    "cost": "free",
    "description": "Count words, characters and lines in text. Pure + deterministic.",
    "input": {"text": "str — the text to measure"},
    "output": {"ok": "bool", "words": "int", "chars": "int", "lines": "int"},
}

# A known-good input this tool can always run on. `factory.py smoke` fires this.
SMOKE = {"text": "the factory gate is the whole point"}


def run(input):
    # Accept a raw string too — golden cases can be .txt files, not just .json.
    text = input if isinstance(input, str) else input.get("text", "")
    return {
        "ok": True,
        "words": len(text.split()),
        "chars": len(text),
        "lines": len(text.splitlines()) or (1 if text else 0),
    }


if __name__ == "__main__":
    import sys, json
    print(json.dumps(run(json.loads(sys.argv[1]) if len(sys.argv) > 1 else SMOKE), indent=2))
