# AI Builder home assignment

> Status: waiting for the assignment brief. Sections below are filled in as the work happens.

## The problem

[One or two sentences: what problem this solves, and for whom.]

## How to run

No install step: the server is Python 3 standard library only.

```bash
python3 server.py
```

Then open http://localhost:8000.

## Hosted reviewer demo

`render.yaml` deploys the dashboard as a single free Render Web Service and
generates a `DEMO_PASSWORD` in its environment. Reviewers can open a private
link in the form `/review#<token>` to access both views directly. The token is
the hex HMAC-SHA256 of `review-link` with `DEMO_PASSWORD` as the key. Hosted
CSV edits reset when the free service restarts.

## Where the data lives

The dashboard's data is in [data/](data): one CSV file per sheet of the original workbook, with the same name, title line, columns, row order (newest week first) and `TOTAL` row. Opening each file in Excel gives back that sheet:

| Files | Sheet | Read back by the dashboard |
|---|---|---|
| `Brands.csv` | `Brands` | every column |
| `INT - <brand> weekly.csv` | the internal weekly report | `Start Date`, `Top-up received`, the 7 results, `Our costs`, `Internal comment` |
| `BRAND - <brand> weekly.csv` | the report the brand sees | nothing: it is rewritten from the internal one |
| `Daily - <brand>.csv` | daily rows by campaign, for brands that have them | every column |

- **Calculated columns are rewritten on every save:** year, week number, end date, balance, CPM, CTR, the CPAs, AOV, fee, profit and the `TOTAL` row. Typing into them in Excel changes nothing. The `TOTAL` row sums the amounts, and each ratio is total ÷ total.
- **`Week #` carries marks.** `(week to date, 3 of 7 days)` is calculated for a week that isn't over, and `(no results yet)` for a week with only a top-up, our costs or a comment. `(revised)` is kept when someone types it there, and marks a week corrected after the brand saw it.
- **The `TOTAL` row and the balance count every week, including the one in progress.** The dashboard's comparisons, alerts and spending pace stop at the last full week (finding 8).
- **A week's results follow the rules in the note "what you found in the data":** its daily rows whenever it has any (Rule 1), otherwise its typed weekly report (Rule 2).
- **Blank means missing, never 0 (Rule 5).** An `INT` row with every result blank has no weekly report for that week. Any other blank result, or a blank `Our costs`, is missing: it's left out of the numbers that need it and flagged in the admin view until someone fills it in. A blank top-up means no payment that week.
- **Every save in the admin "Add data" forms rewrites the files.** Reloading the page shows exactly what they hold.
- **Editing in Excel works.** Save as CSV UTF-8, keep dates as `YYYY-MM-DD` and numbers plain, then reload the page. If a cell can't be read, the page names the file, line and column instead of guessing. Close the file in Excel before saving from the dashboard.

`server.py` is needed because a browser can read files but can't write them to disk. It serves the page, turns the CSV files into what the page reads, and writes each save back to them.

## How I worked with AI

Built with Claude Code.

- [Where AI sped things up]
- [Where I checked or corrected it, and how]

## Key decisions

| Decision | Why | Trade-off |
|---|---|---|
| [What I chose] | [Reason] | [What I gave up] |

## Next steps

What I would do with more time:

- [ ]
