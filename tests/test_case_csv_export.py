import csv
import io
import unittest

from backend.exports import case_matches_csv


class CaseCsvExportTests(unittest.TestCase):
    def test_export_contains_match_rows_and_escapes_spreadsheet_formulas(self):
        rows = [{
            "video_id": 7,
            "filename": "=HYPERLINK(\"https://example.invalid\")",
            "video_status": "done",
            "match_id": 31,
            "frame_timestamp": 12.5,
            "confidence_pct": 88.2,
            "verification_status": "confirmed",
            "verified_by": "+cmd",
            "verified_at": "2027-01-01 12:00:00",
            "quality_score": 34.0,
        }]

        output = case_matches_csv(4, "@case", rows)
        parsed = list(csv.reader(io.StringIO(output.lstrip("\ufeff"))))

        self.assertEqual(parsed[0][0], "case_id")
        self.assertEqual(parsed[1][0:6], [
            "4", "'@case", "7",
            "'=HYPERLINK(\"https://example.invalid\")", "done", "31",
        ])
        self.assertEqual(parsed[1][9], "'+cmd")
        self.assertEqual(parsed[1][6], "12.5")

    def test_video_without_matches_still_appears_in_export(self):
        rows = [{
            "video_id": 8,
            "filename": "no-matches.mp4",
            "video_status": "done",
            "match_id": None,
            "frame_timestamp": None,
            "confidence_pct": None,
            "verification_status": None,
            "verified_by": None,
            "verified_at": None,
            "quality_score": None,
        }]

        parsed = list(csv.reader(io.StringIO(case_matches_csv(4, "Case", rows).lstrip("\ufeff"))))

        self.assertEqual(parsed[1][3], "no-matches.mp4")
        self.assertEqual(parsed[1][5], "")


if __name__ == "__main__":
    unittest.main()
