import datetime as dt
import json
import unittest

from providercheck.npi import check_digit
from providercheck.render import build_html, render_csv, render_json, render_text
from providercheck.roster import build_report

AS_OF = dt.date(2026, 12, 25)
ADA = "123456789" + check_digit("123456789")


def report():
    rows = [
        {"npi": ADA, "name": "Ada Lovelace MD", "tin": "123456789", "taxonomy": "207Q00000X",
         "type": "individual"},
        {"npi": "1234567890", "name": "Margaret Hamilton MD", "tin": "912345678"},
        {"npi": "", "name": "", "tin": "12"},
    ]
    return build_report(rows, as_of=AS_OF)


class TextTests(unittest.TestCase):
    def test_header_and_counts(self):
        text = render_text(report())
        self.assertIn("providercheck 1.0.0  as of 2026-12-25", text)
        self.assertIn("3 providers", text)
        self.assertIn("verdict: fix the errors before loading", text)

    def test_findings_are_readable(self):
        text = render_text(report())
        self.assertIn("bad NPI", text)
        self.assertIn("missing name", text)

    def test_clean_verdict(self):
        clean = build_report([{"npi": ADA, "name": "Ada", "tin": "123456789"}], as_of=AS_OF)
        self.assertIn("verdict: ready to load", render_text(clean))


class JsonTests(unittest.TestCase):
    def setUp(self):
        self.payload = json.loads(render_json(report()))

    def test_totals(self):
        self.assertEqual(self.payload["tool"], "providercheck")
        self.assertEqual(self.payload["totals"]["providers"], 3)
        self.assertFalse(self.payload["totals"]["ready"])

    def test_provider_findings(self):
        provider = [p for p in self.payload["providers"] if p["npi"] == "1234567890"][0]
        self.assertEqual(provider["findings"][0]["code"], "bad_npi")
        self.assertFalse(provider["clean"])

    def test_by_code(self):
        codes = {item["code"] for item in self.payload["by_code"]}
        self.assertIn("bad_npi", codes)


class CsvTests(unittest.TestCase):
    def test_one_line_per_finding(self):
        lines = render_csv(report()).strip().splitlines()
        self.assertTrue(lines[0].startswith("row,npi,name,tin,severity"))
        self.assertEqual(len(lines), 5)  # header plus four findings

    def test_clean_rows_do_not_appear(self):
        clean = build_report([{"npi": ADA, "name": "Ada", "tin": "123456789"}], as_of=AS_OF)
        self.assertEqual(len(render_csv(clean).strip().splitlines()), 1)


class HtmlTests(unittest.TestCase):
    def test_self_contained_and_light_first(self):
        page = build_html(report(), source="roster.csv", generated_at=dt.datetime(2026, 12, 25, 21, 0))
        self.assertTrue(page.startswith("<!DOCTYPE html>"))
        self.assertIn("Codifyre AI", page)
        self.assertIn("theme-toggle", page)
        self.assertIn("codifyre-providercheck-theme", page)
        self.assertNotIn('<body class="dark"', page)

    def test_cards_and_panels(self):
        page = build_html(report())
        self.assertIn("Verdict", page)
        self.assertIn("Findings by type", page)
        self.assertIn("what is wrong", page)

    def test_status_pills(self):
        page = build_html(report())
        self.assertIn('class="pill error"', page)

    def test_escapes_data(self):
        rows = [{"npi": ADA, "name": "<script>x</script>", "tin": "123456789"}]
        page = build_html(build_report(rows, as_of=AS_OF))
        self.assertNotIn("<script>x</script>", page)
        self.assertIn("&lt;script&gt;x&lt;/script&gt;", page)

    def test_only_external_assets_are_fonts(self):
        page = build_html(report())
        self.assertNotIn("<img", page)
        self.assertEqual(page.count("https://"), 3)


if __name__ == "__main__":
    unittest.main()
