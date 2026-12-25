import datetime as dt
import os
import tempfile
import unittest

from providercheck.npi import check_digit
from providercheck.roster import (
    Finding,
    RosterError,
    build_report,
    check_row,
    clean_csv,
    normalise_tin,
    parse_date,
    read_rows,
)

AS_OF = dt.date(2026, 12, 25)
ADA = "123456789" + check_digit("123456789")
GRACE = "153812345" + check_digit("153812345")
ORG = "235630522" + check_digit("235630522")


def row(**overrides):
    base = {"npi": ADA, "name": "Ada Lovelace MD", "tin": "123456789", "taxonomy": "207Q00000X",
            "type": "individual"}
    base.update(overrides)
    return base


def codes(provider):
    return [finding.code for finding in provider.findings]


class DateTests(unittest.TestCase):
    def test_iso(self):
        self.assertEqual(parse_date("2026-12-25"), AS_OF)

    def test_us(self):
        self.assertEqual(parse_date("12/25/2026"), AS_OF)

    def test_bad(self):
        with self.assertRaises(ValueError):
            parse_date("Christmas")

    def test_tin_normalising(self):
        self.assertEqual(normalise_tin("12-3456789"), "123456789")
        self.assertEqual(normalise_tin("'123456789"), "123456789")


class FindingTests(unittest.TestCase):
    def test_bad_severity_rejected(self):
        with self.assertRaises(ValueError):
            Finding("fatal", "x", "npi", "y")


class CheckRowTests(unittest.TestCase):
    def test_clean_row(self):
        provider = check_row(row(), 2, AS_OF)
        self.assertTrue(provider.clean)
        self.assertEqual(provider.kind, "individual")
        self.assertEqual(provider.label, "Ada Lovelace MD")

    def test_bad_npi_gets_the_fix_suggestion(self):
        provider = check_row(row(npi="1234567890"), 2, AS_OF)
        self.assertEqual(codes(provider), ["bad_npi"])
        self.assertIn("1234567893", provider.findings[0].message)

    def test_missing_name(self):
        self.assertIn("missing_name", codes(check_row(row(name=""), 2, AS_OF)))

    def test_missing_tin_is_a_warning(self):
        provider = check_row(row(tin=""), 2, AS_OF)
        self.assertEqual([f.severity for f in provider.findings], ["warning"])

    def test_short_tin_is_an_error(self):
        provider = check_row(row(tin="12345678"), 2, AS_OF)
        self.assertIn("bad_tin", codes(provider))

    def test_odd_taxonomy_is_a_warning(self):
        provider = check_row(row(taxonomy="207Q"), 2, AS_OF)
        self.assertEqual(provider.findings[0].code, "odd_taxonomy")
        self.assertEqual(provider.findings[0].severity, "warning")

    def test_type_mismatch(self):
        provider = check_row(row(type="organisation"), 2, AS_OF)
        self.assertIn("type_mismatch", codes(provider))
        self.assertIn("individual", provider.findings[0].message)

    def test_unknown_type_word(self):
        self.assertIn("odd_type", codes(check_row(row(type="person"), 2, AS_OF)))

    def test_terminated_provider(self):
        provider = check_row(row(termination_date="2025-01-01"), 2, AS_OF)
        self.assertIn("terminated", codes(provider))
        self.assertEqual(provider.termination, dt.date(2025, 1, 1))

    def test_future_effective_date_is_a_warning(self):
        provider = check_row(row(effective_date="2027-01-01"), 2, AS_OF)
        self.assertEqual(provider.findings[0].code, "not_yet_active")
        self.assertEqual(provider.findings[0].severity, "warning")

    def test_dates_reversed(self):
        provider = check_row(row(effective_date="2026-06-01", termination_date="2026-01-01"), 2, AS_OF)
        self.assertIn("dates_reversed", codes(provider))

    def test_bad_date(self):
        self.assertIn("bad_date", codes(check_row(row(effective_date="soon"), 2, AS_OF)))

    def test_label_falls_back_to_the_npi(self):
        self.assertEqual(check_row(row(name=""), 9, AS_OF).label, ADA)

    def test_label_falls_back_to_the_row(self):
        self.assertEqual(check_row(row(name="", npi=""), 9, AS_OF).label, "row 9")


class DuplicateTests(unittest.TestCase):
    def test_same_npi_same_name_is_a_warning(self):
        report = build_report([row(), row()], as_of=AS_OF)
        self.assertEqual([p.findings[0].code for p in report.providers], ["duplicate_npi", "duplicate_npi"])
        self.assertEqual(report.providers[0].findings[0].severity, "warning")

    def test_same_npi_different_names_is_an_error(self):
        report = build_report([row(), row(name="Someone Else")], as_of=AS_OF)
        self.assertEqual(report.providers[0].findings[0].code, "npi_shared_by_different_names")
        self.assertEqual(report.providers[0].findings[0].severity, "error")

    def test_one_tin_many_npis_one_name(self):
        rows = [row(npi=ORG, name="Northside LLC", type="organisation"),
                row(npi="279987654" + check_digit("279987654"), name="Northside LLC", type="organisation")]
        report = build_report(rows, as_of=AS_OF)
        self.assertIn("same_tin_same_name", codes(report.providers[0]))

    def test_different_tins_are_not_duplicates(self):
        rows = [row(), row(npi=GRACE, tin="987654321", name="Grace Hopper MD")]
        report = build_report(rows, as_of=AS_OF)
        self.assertEqual(len(report.clean_providers()), 2)


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.report = build_report([
            row(),
            row(npi="1234567890", name="Margaret Hamilton MD", tin="912345678"),
            row(npi=ORG, name="Northside LLC", type="organisation", termination_date="2025-01-01"),
        ], as_of=AS_OF)

    def test_counts(self):
        counts = self.report.counts()
        self.assertEqual(counts["error"], 2)

    def test_ready_is_false_with_errors(self):
        self.assertFalse(self.report.ready())

    def test_clean_providers(self):
        self.assertEqual(len(self.report.clean_providers()), 1)

    def test_sorted_puts_errors_first(self):
        first = self.report.sorted_providers()[0]
        self.assertTrue(first.errors)

    def test_by_code(self):
        self.assertIn(("bad_npi", 1), self.report.by_code())

    def test_clean_csv_skips_rows_with_errors(self):
        text = clean_csv(self.report)
        lines = text.strip().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertIn(ADA, lines[1])
        self.assertNotIn("1234567890", text)

    def test_clean_csv_uses_the_npi_kind_when_type_is_blank(self):
        report = build_report([row(type="")], as_of=AS_OF)
        self.assertIn(",individual,", clean_csv(report))

    def test_empty_roster(self):
        report = build_report([], as_of=AS_OF)
        self.assertTrue(report.ready())
        self.assertEqual(report.counts(), {})


class ReadRowsTests(unittest.TestCase):
    def _write(self, text):
        handle, path = tempfile.mkstemp(suffix=".csv")
        os.close(handle)
        with open(path, "w", encoding="utf-8") as stream:
            stream.write(text)
        self.addCleanup(os.unlink, path)
        return path

    def test_reads_and_normalises(self):
        path = self._write("NPI,Name\n1234567893,Ada\n")
        rows = read_rows(path)
        self.assertEqual(rows[0]["name"], "Ada")

    def test_blank_rows_skipped(self):
        path = self._write("npi,name\n1234567893,Ada\n,\n")
        self.assertEqual(len(read_rows(path)), 1)

    def test_missing_npi_column(self):
        path = self._write("name,tin\nAda,123456789\n")
        with self.assertRaises(RosterError) as caught:
            read_rows(path)
        self.assertIn("npi", str(caught.exception))

    def test_empty_file(self):
        with self.assertRaises(RosterError):
            read_rows(self._write(""))


if __name__ == "__main__":
    unittest.main()
