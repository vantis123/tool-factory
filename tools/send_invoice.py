"""send_invoice — the LIVE tool pattern. Read this second.

The problem: you cannot golden-test a tool that charges a credit card. Firing the test
would move real money. So most people just... don't test their live tools. Then those
tools are the ones that break in production.

The fix: SPLIT THE LOGIC FROM THE SIDE EFFECT.
  - The deterministic part (who, how much, what does the request look like) → `dry_run`
  - The irreversible part (actually calling Stripe) → only when dry_run is False

`dry_run: True` returns the exact PLAN without touching the outside world. That plan IS
golden-testable — so a refactor that silently changes who gets billed fails the gate
instead of failing a customer.

This example fakes the live call. Wire your real API in where marked.
"""

META = {
    "name": "send_invoice",
    "category": "billing",
    "cost": "$$",  # agents should know a tool costs money BEFORE they call it
    "description": "Invoice a customer. Use dry_run:true to see the plan without charging.",
    "input": {
        "customer": "str — customer id or email",
        "amount_cents": "int — amount in cents",
        "dry_run": "bool — default TRUE. Must be explicitly false to actually send.",
    },
    "output": {"ok": "bool", "dry_run": "bool", "plan": "dict — what would be/was sent"},
}

# The smoke case is the DRY one — safe to fire automatically, forever.
SMOKE = {"customer": "demo@example.com", "amount_cents": 4900, "dry_run": True}


def run(input):
    customer = input.get("customer")
    amount = int(input.get("amount_cents", 0))
    # Default to dry. A missing flag must never mean "charge them".
    dry = input.get("dry_run", True)

    if not customer:
        return {"ok": False, "error": "customer is required"}
    if amount <= 0:
        return {"ok": False, "error": "amount_cents must be > 0"}

    plan = {
        "action": "invoice.create",
        "customer": customer,
        "amount_cents": amount,
        "currency": "usd",
        "description": f"Invoice for {customer} — ${amount / 100:.2f}",
    }

    if dry:
        # Deterministic, side-effect-free, golden-testable. This is the tested path.
        return {"ok": True, "dry_run": True, "plan": plan}

    # ── LIVE. Everything below this line is the irreversible part. ──
    # result = stripe.Invoice.create(**plan)
    # return {"ok": True, "dry_run": False, "plan": plan, "id": result.id}
    raise NotImplementedError("Wire your real billing API here, then verify with ONE logged live run.")


if __name__ == "__main__":
    import sys, json
    print(json.dumps(run(json.loads(sys.argv[1]) if len(sys.argv) > 1 else SMOKE), indent=2))
