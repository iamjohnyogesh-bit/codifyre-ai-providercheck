import contextlib
import io
import json
import os
import tempfile
import unittest

from providercheck.cli import main
from providercheck.npi import check_digit

ADA = "123456789" + check_digit("123456789")
ROSTER = f"""npi,name,tin,taxonomy,type,effective_date
{ADA},Ada Lovelace MD,123456789,207Q00000X,individual,2025-01-01
1234567890,Margaret Hamilton MD,912345678,207Q00000X,individual,2025-01-01
"""

CLEAN = f"""npi,name,tin,taxonomy,type
{ADA},Ada Lovelace MD,123456789,207Q00000X,individual
"""


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.path = os.path.join(self.tmp, "roster.csv")
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write(ROSTER)
        self.clean_path = os.path.join(self.tmp, "clean.csv")
        with open(self.clean_path, "w", encoding="utf-8") as handle:
            handle.write(CLEAN)

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_text_output(self):
        code, out, _ = self.run_cli(self.path, "--as-of", "2026-12-25")
        self.assertEqual(code, 1)  # errors found
        self.assertIn("2 providers", out)

    def test_json_output(self):
        code, out, _ = self.run_cli(self.path, "--as-of", "2026-12-25", "--format", "json", "--fail-on", "never")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["totals"]["providers"], 2)

    def test_csv_output(self):
        code, out, _ = self.run_cli(self.path, "--as-of", "2026-12-25", "--format", "csv", "--fail-on", "never")
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("row,npi,name,tin,severity"))

    def test_html_written(self):
        target = os.path.join(self.tmp, "report.html")
        code, _, err = self.run_cli(self.path, "--as-of", "2026-12-25", "--html", target, "--fail-on", "never")
        self.assertEqual(code, 0)
        self.assertIn("Codifyre AI", open(target, encoding="utf-8").read())
        self.assertIn("wrote", err)

    def test_quiet_writes_html_only(self):
        target = os.path.join(self.tmp, "quiet.html")
        code, out, _ = self.run_cli(self.path, "--as-of", "2026-12-25", "--html", target, "--quiet",
                                    "--fail-on", "never")
        self.assertEqual(code, 0)
        self.assertEqual(out, "")
        self.assertTrue(os.path.exists(target))

    def test_clean_out_writes_only_clean_rows(self):
        target = os.path.join(self.tmp, "load.csv")
        code, _, err = self.run_cli(self.path, "--as-of", "2026-12-25", "--clean-out", target,
                                    "--fail-on", "never")
        self.assertEqual(code, 0)
        text = open(target, encoding="utf-8").read()
        self.assertIn(ADA, text)
        self.assertNotIn("1234567890", text)
        self.assertIn("wrote", err)

    def test_fail_on_error_is_the_default(self):
        code, _, err = self.run_cli(self.path, "--as-of", "2026-12-25")
        self.assertEqual(code, 1)
        self.assertIn("provider(s) with errors", err)

    def test_fail_on_warning(self):
        warn_path = os.path.join(self.tmp, "warn.csv")
        with open(warn_path, "w", encoding="utf-8") as handle:
            handle.write(f"npi,name,tin\n{ADA},Ada Lovelace MD,\n")
        code, _, err = self.run_cli(warn_path, "--as-of", "2026-12-25", "--fail-on", "warning")
        self.assertEqual(code, 1)
        self.assertIn("at or above warning", err)

    def test_fail_on_never(self):
        code, _, _ = self.run_cli(self.path, "--as-of", "2026-12-25", "--fail-on", "never")
        self.assertEqual(code, 0)

    def test_clean_roster_exits_zero(self):
        code, out, _ = self.run_cli(self.clean_path, "--as-of", "2026-12-25")
        self.assertEqual(code, 0)
        self.assertIn("ready to load", out)

    def test_missing_file_exits_two(self):
        code, _, err = self.run_cli(os.path.join(self.tmp, "nope.csv"))
        self.assertEqual(code, 2)
        self.assertIn("providercheck:", err)

    def test_missing_npi_column_exits_two(self):
        thin = os.path.join(self.tmp, "thin.csv")
        with open(thin, "w", encoding="utf-8") as handle:
            handle.write("name,tin\nAda,123456789\n")
        code, _, err = self.run_cli(thin)
        self.assertEqual(code, 2)
        self.assertIn("npi", err)

    def test_bad_as_of_exits_two(self):
        with self.assertRaises(SystemExit) as caught:
            main([self.path, "--as-of", "yesterday"])
        self.assertEqual(caught.exception.code, 2)

    def test_bad_date_row_is_reported_on_stderr(self):
        mixed = os.path.join(self.tmp, "mixed.csv")
        with open(mixed, "w", encoding="utf-8") as handle:
            handle.write(
                "npi,name,tin,taxonomy,type,effective_date\n"
                f"{ADA},Ada Lovelace MD,123456789,207Q00000X,individual,2025-01-01\n"
                f"{ADA},Ada Lovelace MD,123456789,207Q00000X,individual,not-a-date\n"
            )
        code, out, err = self.run_cli(mixed, "--as-of", "2026-12-25")
        self.assertEqual(code, 1)  # the duplicate NPI and the bad date are both errors
        self.assertIn("bad date", out)
        self.assertIn("duplicate NPI", out)
        self.assertIn("2 providers", out)


if __name__ == "__main__":
    unittest.main()
