#!/usr/bin/env python3
"""Weekly Tesla Supercharger vote tracker for North America.

Reads a watch list, a current leaderboard snapshot, an optional previous
snapshot, and an optional status file. Prints each watched site's North
America rank plus week-over-week vote and rank change.

Snapshots are captured from tesla.com/supercharger-voting (Tesla's site
blocks plain scripts). Rankings include only the United States, Canada,
and Mexico. This tool never estimates a cutoff or how many votes a site
is short of a threshold.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

NA_COUNTRIES = {
    "US",
    "USA",
    "UNITED STATES",
    "UNITED STATES OF AMERICA",
    "CA",
    "CAN",
    "CANADA",
    "MX",
    "MEX",
    "MEXICO",
}

VALID_STATUSES = ("winner", "permitted", "under construction", "open")


@dataclass(frozen=True)
class SiteVotes:
    site_id: str
    name: str
    country: str
    votes: int


@dataclass(frozen=True)
class RankedSite:
    site: SiteVotes
    rank: int


@dataclass(frozen=True)
class StatusUpdate:
    site_id: str
    status: str
    note: str
    as_of: str


@dataclass(frozen=True)
class WatchedSite:
    site_id: str
    name: str
    country: str


class SnapshotError(ValueError):
    """The snapshot file is missing fields or cannot be parsed."""


def normalize_country(country: str) -> str:
    return " ".join(country.strip().upper().split())


def is_north_america(country: str) -> bool:
    return normalize_country(country) in NA_COUNTRIES


def slug(name: str) -> str:
    raw = name.strip().lower()
    out = []
    prev_dash = False
    for ch in raw:
        if ch.isalnum():
            out.append(ch)
            prev_dash = False
        elif not prev_dash:
            out.append("-")
            prev_dash = True
    return "".join(out).strip("-")


def load_json(path: Path) -> object:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def _row_id(row: dict) -> str:
    if row.get("id"):
        return str(row["id"]).strip()
    if row.get("name"):
        return slug(str(row["name"]))
    raise SnapshotError("A site row is missing both 'id' and 'name'.")


def parse_site_votes(rows: Iterable[dict]) -> list[SiteVotes]:
    sites: list[SiteVotes] = []
    for row in rows:
        if not isinstance(row, dict):
            raise SnapshotError("Each site row must be an object with name, country, and votes.")
        try:
            votes = int(row["votes"])
        except (KeyError, TypeError, ValueError) as exc:
            raise SnapshotError("Each site row needs an integer 'votes' field.") from exc
        name = str(row.get("name") or "").strip()
        if not name:
            raise SnapshotError("Each site row needs a 'name'.")
        country = str(row.get("country") or "").strip()
        if not country:
            raise SnapshotError(f"Site '{name}' is missing a country.")
        sites.append(
            SiteVotes(
                site_id=_row_id(row),
                name=name,
                country=country,
                votes=votes,
            )
        )
    return sites


def load_snapshot(path: Path) -> tuple[str, list[SiteVotes]]:
    """Load a JSON or CSV leaderboard snapshot.

    JSON shape: {"as_of": "YYYY-MM-DD", "sites": [{"id", "name", "country", "votes"}, ...]}
    CSV columns: id (optional), name, country, votes, and optional as_of.
    """
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return _load_snapshot_csv(path)
    if suffix in {".json", ""}:
        data = load_json(path)
        if not isinstance(data, dict) or "sites" not in data:
            raise SnapshotError(f"{path} must be an object with a 'sites' list.")
        as_of = str(data.get("as_of") or "unknown date")
        return as_of, parse_site_votes(data["sites"])
    raise SnapshotError(f"Unsupported snapshot format: {path.suffix} (use .json or .csv).")


def _load_snapshot_csv(path: Path) -> tuple[str, list[SiteVotes]]:
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
    if not rows:
        raise SnapshotError(f"{path} has no data rows.")
    as_of = "unknown date"
    if "as_of" in (reader.fieldnames or []) and rows[0].get("as_of"):
        as_of = str(rows[0]["as_of"]).strip()
    return as_of, parse_site_votes(rows)


def rank_north_america(sites: list[SiteVotes]) -> list[RankedSite]:
    """Competition ranking among US, Canada, and Mexico sites only.

    Equal vote totals share a rank, and the next rank skips ahead
    (two sites tied at rank 3 means the next rank is 5). Sites outside
    North America are omitted, not given a global rank.
    """
    na_sites = [site for site in sites if is_north_america(site.country)]
    ordered = sorted(na_sites, key=lambda site: (-site.votes, site.name.lower()))
    ranked: list[RankedSite] = []
    last_votes: int | None = None
    last_rank = 0
    for index, site in enumerate(ordered, start=1):
        if last_votes is not None and site.votes == last_votes:
            rank = last_rank
        else:
            rank = index
            last_votes = site.votes
            last_rank = rank
        ranked.append(RankedSite(site=site, rank=rank))
    return ranked


def index_by_id(ranked: list[RankedSite]) -> dict[str, RankedSite]:
    return {item.site.site_id: item for item in ranked}


def load_watch_list(path: Path) -> list[WatchedSite]:
    data = load_json(path)
    if not isinstance(data, dict) or "sites" not in data:
        raise SnapshotError(f"{path} must be an object with a 'sites' list.")
    watched: list[WatchedSite] = []
    for row in data["sites"]:
        name = str(row.get("name") or "").strip()
        if not name:
            raise SnapshotError("Each watched site needs a 'name'.")
        country = str(row.get("country") or "").strip()
        site_id = str(row.get("id") or slug(name)).strip()
        watched.append(WatchedSite(site_id=site_id, name=name, country=country))
    return watched


def load_status(path: Path | None) -> dict[str, StatusUpdate]:
    if path is None:
        return {}
    data = load_json(path)
    if not isinstance(data, dict):
        raise SnapshotError(f"{path} must be a JSON object.")
    updates = data.get("updates") or data.get("statuses") or []
    result: dict[str, StatusUpdate] = {}
    for row in updates:
        site_id = str(row.get("id") or "").strip()
        status = " ".join(str(row.get("status") or "").strip().lower().split())
        if not site_id or status not in VALID_STATUSES:
            raise SnapshotError(
                f"Status rows need an 'id' and a status of: {', '.join(VALID_STATUSES)}."
            )
        result[site_id] = StatusUpdate(
            site_id=site_id,
            status=status,
            note=str(row.get("note") or "").strip(),
            as_of=str(row.get("as_of") or "").strip(),
        )
    return result


def format_int(value: int) -> str:
    return f"{value:,}"


def format_vote_change(delta: int | None) -> str:
    if delta is None:
        return "first snapshot"
    if delta > 0:
        return f"+{format_int(delta)}"
    if delta < 0:
        return format_int(delta)
    return "no change"


def format_rank_change(previous_rank: int | None, current_rank: int) -> str:
    if previous_rank is None:
        return "first snapshot"
    delta = previous_rank - current_rank
    if delta > 0:
        return f"up {delta}"
    if delta < 0:
        return f"down {abs(delta)}"
    return "unchanged"


def build_report(
    watch_list: list[WatchedSite],
    current_as_of: str,
    current_ranked: list[RankedSite],
    previous_as_of: str | None,
    previous_ranked: list[RankedSite] | None,
    status_by_id: dict[str, StatusUpdate],
) -> str:
    current_index = index_by_id(current_ranked)
    previous_index = index_by_id(previous_ranked or [])
    na_count = len(current_ranked)

    lines: list[str] = [
        "Tesla Supercharger Vote Tracker",
        "North America (United States, Canada, and Mexico)",
    ]
    if previous_as_of:
        lines.append(f"Week of {current_as_of}  (vs {previous_as_of})")
    else:
        lines.append(f"As of {current_as_of}")
    lines.append("Source: tesla.com/supercharger-voting")
    lines.append(f"Sites ranked in this snapshot: {na_count}")
    lines.append("")
    lines.append("Watched sites")
    lines.append("-------------")

    for watched in watch_list:
        lines.append("")
        lines.append(watched.name)
        current = current_index.get(watched.site_id)
        if current is None:
            lines.append("  Not found in the current North America snapshot.")
            continue
        previous = previous_index.get(watched.site_id)
        vote_delta = None if previous is None else current.site.votes - previous.site.votes
        prev_rank = None if previous is None else previous.rank
        lines.append(f"  Votes:    {format_int(current.site.votes)}  ({format_vote_change(vote_delta)})")
        lines.append(
            f"  NA rank:  #{current.rank}  ({format_rank_change(prev_rank, current.rank)})"
        )
        update = status_by_id.get(watched.site_id)
        if update:
            as_of = f" as of {update.as_of}" if update.as_of else ""
            lines.append(f"  Status:   {update.status}{as_of}")
        else:
            lines.append("  Status:   —")

    flagged = [
        status_by_id[watched.site_id]
        for watched in watch_list
        if watched.site_id in status_by_id
    ]
    if flagged:
        lines.append("")
        lines.append("Status news")
        lines.append("-----------")
        for update in flagged:
            name = next(w.name for w in watch_list if w.site_id == update.site_id)
            as_of = f" (as of {update.as_of})" if update.as_of else ""
            note = f" — {update.note}" if update.note else ""
            lines.append(f"- {name}: {update.status}{as_of}{note}")

    lines.append("")
    lines.append(
        "Ranks are North America only. This report does not estimate a cutoff "
        "or how many votes a site still needs."
    )
    return "\n".join(lines) + "\n"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Print a weekly North America Tesla Supercharger vote report "
            "from snapshots captured at tesla.com/supercharger-voting."
        )
    )
    parser.add_argument(
        "--sites",
        required=True,
        type=Path,
        help="JSON watch list of voted sites.",
    )
    parser.add_argument(
        "--current",
        required=True,
        type=Path,
        help="Current leaderboard snapshot (JSON or CSV).",
    )
    parser.add_argument(
        "--previous",
        type=Path,
        help="Previous week's snapshot for week-over-week change.",
    )
    parser.add_argument(
        "--status",
        type=Path,
        help="Optional JSON status file (winner, permitted, under construction, open).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        watch_list = load_watch_list(args.sites)
        current_as_of, current_sites = load_snapshot(args.current)
        current_ranked = rank_north_america(current_sites)
        previous_as_of = None
        previous_ranked = None
        if args.previous:
            previous_as_of, previous_sites = load_snapshot(args.previous)
            previous_ranked = rank_north_america(previous_sites)
        status_by_id = load_status(args.status)
    except (OSError, json.JSONDecodeError, SnapshotError, csv.Error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    sys.stdout.write(
        build_report(
            watch_list,
            current_as_of,
            current_ranked,
            previous_as_of,
            previous_ranked,
            status_by_id,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
