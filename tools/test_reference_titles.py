"""Regression test for the titles in the two published reference exports."""
import csv
import gzip
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import generate


class ReferenceTitlesTest(unittest.TestCase):
    def test_titles_follow_host_across_reference_statuses(self):
        parsed = {
            "A": {"meta": {"citeertitel": "Short A", "title": "Long A", "type": "wet"},
                  "nodes": [], "counts": {}},
            "B": {"meta": {"citeertitel": "", "title": "Long B", "type": "wet"},
                  "nodes": [], "counts": {}},
        }
        rows = [
            dict(host=host, site="artikel 1", ctx="law", status=status,
                 text="artikel 2", target="B artikel 2", reason="", link="",
                 **{"class": "external"})
            for host, status in [("A", "ok"), ("A", "dangling"), ("B", "ok")]
        ]
        index = {"regs": [{"id": host} for host in parsed]}
        with tempfile.TemporaryDirectory() as root, patch.object(generate, "ROOT", root):
            generate.write_results(parsed, list(parsed), rows, [], index, [], [])
            for name, expected in [("all-tagged-refs", ["Short A", "Short A", "Long B"]),
                                   ("dangling-refs", ["Short A"])]:
                with self.subTest(export=name), gzip.open(
                    Path(root, "results", name + ".csv.gz"), "rt", encoding="utf-8"
                ) as stream:
                    self.assertEqual([r["citeertitel"] for r in csv.DictReader(stream)], expected)


if __name__ == "__main__":
    unittest.main()
