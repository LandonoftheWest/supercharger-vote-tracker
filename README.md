# Supercharger Vote Tracker

A weekly tracker for [Tesla Supercharger location voting](https://www.tesla.com/supercharger-voting). Give it a list of sites you are watching, plus a leaderboard snapshot you captured from Tesla, and it prints each site's North America rank and its week-over-week vote and rank change. It can also flag status news such as winner, permitted, under construction, or open.

Built with Grok Bot.

In practice, Grok Bot runs this every Monday. Only Tesla's own sources are used: [tesla.com/supercharger-voting](https://www.tesla.com/supercharger-voting), Tesla's Find Us map at [tesla.com/findus](https://www.tesla.com/findus), and Tesla accounts on X such as [@TeslaCharging](https://x.com/TeslaCharging).

## What it does

- Ranks sites in the United States, Canada, and Mexico only. It never assigns a global rank.
- Compares this week's snapshot with last week's to show vote and rank change.
- Prints status notes from a simple status file.
- Does **not** estimate a cutoff, and does **not** say how many votes a site is "short" of a threshold.

Tesla's voting page blocks plain scripts, so this tool does not scrape the site. You (or Grok Bot) capture a snapshot as JSON or CSV and pass that file in.

The snapshot files in `examples/snapshots/` are **example data** for a demo report. They are not live Tesla vote counts.

## How it works

1. Load your watch list from JSON.
2. Load the current leaderboard snapshot (and the previous one, if you have it).
3. Keep only North America sites and sort them by votes. Equal totals share a rank, and the next rank skips ahead (two sites tied at 3 means the next rank is 5).
4. Print each watched site's votes, North America rank, week-over-week change, and any status note.

## How to run it

Python 3.10 or later. Standard library only; no packages to install.

```bash
python3 tracker.py \
  --sites examples/sites.json \
  --current examples/snapshots/2026-12-07.json \
  --previous examples/snapshots/2026-11-30.json \
  --status examples/status.json
```

`--previous` and `--status` are optional. Snapshots may be `.json` or `.csv`.

JSON snapshot shape:

```json
{
  "as_of": "2026-12-07",
  "sites": [
    {"id": "leadville-north-co", "name": "Leadville North, CO", "country": "US", "votes": 13200}
  ]
}
```

CSV columns: `id` (optional), `name`, `country`, `votes`, and optional `as_of`.

Run the tests:

```bash
python3 tests.py
```

## Example output

The command above prints this report from the example files (sample data, not live Tesla figures):

```
Tesla Supercharger Vote Tracker
North America (United States, Canada, and Mexico)
Week of 2026-12-07  (vs 2026-11-30)
Source: tesla.com/supercharger-voting
Sites ranked in this snapshot: 25

Watched sites
-------------

Leadville North, CO
  Votes:    13,200  (+1,100)
  NA rank:  #9  (up 2)
  Status:   —

Fairplay, CO
  Votes:    11,020  (+160)
  NA rank:  #14  (unchanged)
  Status:   under construction as of 2026-11-20

CO 135 Crested Butte, CO
  Votes:    10,650  (+1,230)
  NA rank:  #15  (up 2)
  Status:   —

Rocky Point (Puerto Penasco), Mexico
  Votes:    9,250  (+1,270)
  NA rank:  #18  (up 3)
  Status:   —

Cuba, NM
  Votes:    7,650  (+1,550)
  NA rank:  #23  (up 2)
  Status:   permitted as of 2026-12-01

Status news
-----------
- Fairplay, CO: under construction (as of 2026-11-20) — Example note: Tesla marked this site under construction.
- Cuba, NM: permitted (as of 2026-12-01) — Example note: Tesla listed this site as permitted.

Ranks are North America only. This report does not estimate a cutoff or how many votes a site still needs.
```

The watch list in `examples/sites.json` uses public Tesla vote locations as a sample. Replace it with your own list, and replace the snapshots with files captured from tesla.com/supercharger-voting.

## License

MIT
