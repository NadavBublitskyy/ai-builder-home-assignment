# AI Builder home assignment

Home assignment for AffsMedia (AI Builder, Marketing Technology).
Built for the media-buying team: [one sentence on the problem this solves].
Time box: [X hours]. Scope is defined in SPEC.md; anything not there is out of scope.

## How to work
1. Read SPEC.md before writing code. If a request is not covered by it, ask; do not guess.
2. Build the smallest version that runs end to end first, then improve.
3. Before saying a task is done: run the tests and show the output.
4. Keep the code simple and readable: a reviewer will read every line.
   Prefer the standard library; ask before adding any dependency.
5. Small commits with clear messages, one change each.

## Decisions
When you make a non-obvious choice (library, data model, trade-off), end your reply with:
Decision: <what> | Options: <a, b, c> | Why: <reason> | Trade-off: <what we gave up>

## Domain glossary
- Spend: ad cost per campaign per day (from Google Ads / Meta).
- Revenue: commission paid by the advertiser, reported by postback.
- ROAS = revenue / spend. EPC = revenue / clicks. CPA = spend / conversions.
- Postback: a server-to-server call from the advertiser when a conversion happens.

## Data rules
- Joining spend to revenue: use LEFT JOIN from spend. A campaign with spend and no revenue
  must still appear (ROAS = 0), never disappear.
- Never divide by zero: return null / "n/a" and show it explicitly.
- Money in [currency], stored as decimals, not floats. Dates in [timezone].
- Missing or malformed rows: log and skip, never crash silently.

## Tests
- Every calculation (ROAS, EPC, CPA, aggregations) has a unit test.
- Edge cases to cover: spend without revenue, revenue without spend, zero clicks,
  duplicate postbacks, empty input file.

## Commands
- Run: [one command]
- Test: [one command]
- Lint: [one command]

## Never
- Commit secrets. Use `.env` (git-ignored) and keep `.env.example` up to date.
- Add features outside SPEC.md. Suggest them under "Next steps" in the README instead.
