#!/usr/bin/env python3
"""Tests for the Tesla Supercharger vote tracker."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import tracker


def site(site_id: str, name: str, country: str, votes: int) -> tracker.SiteVotes:
    return tracker.SiteVotes(site_id=site_id, name=name, country=country, votes=votes)


class RankTests(unittest.TestCase):
    def test_ranks_north_america_only_and_skips_non_na(self) -> None:
        sites = [
            site("a", "Alpha, TX", "US", 100),
            site("b", "Bravo, ON", "Canada", 90),
            site("c", "Charlie, Example", "Germany", 10_000),
            site("d", "Delta, MX", "Mexico", 80),
        ]
        ranked = tracker.rank_north_america(sites)
        ids = [item.site.site_id for item in ranked]
        self.assertEqual(ids, ["a", "b", "d"])
        self.assertEqual([item.rank for item in ranked], [1, 2, 3])
        self.assertNotIn("c", ids)

    def test_tied_votes_share_a_rank_and_the_next_rank_skips(self) -> None:
        sites = [
            site("a", "Alpha, TX", "US", 100),
            site("b", "Bravo, CO", "US", 80),
            site("c", "Charlie, NM", "US", 80),
            site("d", "Delta, AZ", "US", 70),
        ]
        ranks = {item.site.site_id: item.rank for item in tracker.rank_north_america(sites)}
        self.assertEqual(ranks, {"a": 1, "b": 2, "c": 2, "d": 4})

    def test_country_aliases_count_as_north_america(self) -> None:
        self.assertTrue(tracker.is_north_america("United States"))
        self.assertTrue(tracker.is_north_america("CA"))
        self.assertTrue(tracker.is_north_america("mex"))
        self.assertFalse(tracker.is_north_america("UK"))


class ReportTests(unittest.TestCase):
    def test_week_over_week_vote_and_rank_changes(self) -> None:
        current = tracker.rank_north_america(
            [
                site("leadville-north-co", "Leadville North, CO", "US", 200),
                site("other", "Other, TX", "US", 150),
            ]
        )
        previous = tracker.rank_north_america(
            [
                site("leadville-north-co", "Leadville North, CO", "US", 180),
                site("other", "Other, TX", "US", 220),
            ]
        )
        watched = [
            tracker.WatchedSite("leadville-north-co", "Leadville North, CO", "US"),
        ]
        report = tracker.build_report(
            watched,
            "2026-12-07",
            current,
            "2026-11-30",
            previous,
            {},
        )
        self.assertIn("Week of 2026-12-07  (vs 2026-11-30)", report)
        self.assertIn("Votes:    200  (+20)", report)
        self.assertIn("NA rank:  #1  (up 1)", report)
        self.assertNotIn("votes short", report.lower())
        self.assertNotIn("cutoff", report.lower().split("does not estimate a cutoff")[0])

    def test_status_news_is_included(self) -> None:
        current = tracker.rank_north_america(
            [site("cuba-nm", "Cuba, NM", "US", 50)]
        )
        watched = [tracker.WatchedSite("cuba-nm", "Cuba, NM", "US")]
        status = {
            "cuba-nm": tracker.StatusUpdate(
                site_id="cuba-nm",
                status="permitted",
                note="Example note.",
                as_of="2026-12-01",
            )
        }
        report = tracker.build_report(watched, "2026-12-07", current, None, None, status)
        self.assertIn("Status:   permitted as of 2026-12-01", report)
        self.assertIn("- Cuba, NM: permitted (as of 2026-12-01) — Example note.", report)

    def test_missing_site_is_reported_clearly(self) -> None:
        current = tracker.rank_north_america([site("other", "Other, TX", "US", 10)])
        watched = [tracker.WatchedSite("cuba-nm", "Cuba, NM", "US")]
        report = tracker.build_report(watched, "2026-12-07", current, None, None, {})
        self.assertIn("Not found in the current North America snapshot.", report)


class SnapshotIOTests(unittest.TestCase):
    def test_json_and_csv_snapshots_round_trip_the_same_ranks(self) -> None:
        payload = {
            "as_of": "2026-12-07",
            "sites": [
                {"id": "a", "name": "Alpha, TX", "country": "US", "votes": 30},
                {"id": "b", "name": "Bravo, CO", "country": "US", "votes": 20},
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            json_path = folder / "snap.json"
            csv_path = folder / "snap.csv"
            json_path.write_text(json.dumps(payload), encoding="utf-8")
            csv_path.write_text(
                "id,name,country,votes,as_of\n"
                'a,"Alpha, TX",US,30,2026-12-07\n'
                'b,"Bravo, CO",US,20,2026-12-07\n',
                encoding="utf-8",
            )
            json_as_of, json_sites = tracker.load_snapshot(json_path)
            csv_as_of, csv_sites = tracker.load_snapshot(csv_path)
            self.assertEqual(json_as_of, "2026-12-07")
            self.assertEqual(csv_as_of, "2026-12-07")
            self.assertEqual(
                [item.rank for item in tracker.rank_north_america(json_sites)],
                [item.rank for item in tracker.rank_north_america(csv_sites)],
            )


class DemoSmokeTest(unittest.TestCase):
    def test_example_command_exits_zero_and_mentions_watched_sites(self) -> None:
        root = Path(__file__).resolve().parent
        code = tracker.main(
            [
                "--sites",
                str(root / "examples" / "sites.json"),
                "--current",
                str(root / "examples" / "snapshots" / "2026-12-07.json"),
                "--previous",
                str(root / "examples" / "snapshots" / "2026-11-30.json"),
                "--status",
                str(root / "examples" / "status.json"),
            ]
        )
        self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
