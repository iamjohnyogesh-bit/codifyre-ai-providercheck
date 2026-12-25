import unittest

from providercheck import npi as npi_tools


class CheckDigitTests(unittest.TestCase):
    def test_known_valid_npi(self):
        # 1234567893 is the canonical valid test NPI.
        self.assertTrue(npi_tools.is_valid("1234567893"))

    def test_check_digit_reproduces_known_value(self):
        self.assertEqual(npi_tools.check_digit("123456789"), "3")

    def test_every_generated_example_is_valid(self):
        for value in npi_tools.examples(5):
            self.assertTrue(npi_tools.is_valid(value), value)

    def test_luhn_sum_of_a_valid_npi_is_a_multiple_of_ten(self):
        value = npi_tools.examples(1)[0]
        self.assertEqual(npi_tools.luhn_sum(npi_tools.PREFIX + value) % 10, 0)


class ValidateTests(unittest.TestCase):
    def test_individual(self):
        result = npi_tools.validate("1234567893")
        self.assertTrue(result.valid)
        self.assertEqual(result.kind, npi_tools.INDIVIDUAL)

    def test_organisation(self):
        value = "2" + "34567891" + npi_tools.check_digit("234567891")
        result = npi_tools.validate(value)
        self.assertTrue(result.valid)
        self.assertEqual(result.kind, npi_tools.ORGANISATION)

    def test_wrong_check_digit(self):
        result = npi_tools.validate("1234567890")
        self.assertFalse(result.valid)
        self.assertIn("check digit is 0, should be 3", result.reason)

    def test_nine_digits(self):
        result = npi_tools.validate("123456789")
        self.assertFalse(result.valid)
        self.assertIn("9 digits", result.reason)

    def test_eleven_digits(self):
        result = npi_tools.validate("12345678931")
        self.assertFalse(result.valid)
        self.assertIn("11 digits", result.reason)

    def test_wrong_first_digit(self):
        result = npi_tools.validate("3234567899")
        self.assertFalse(result.valid)
        self.assertIn("must start with 1", result.reason)

    def test_missing(self):
        self.assertIn("missing", npi_tools.validate("").reason)

    def test_no_digits_at_all(self):
        self.assertIn("no digits", npi_tools.validate("n/a").reason)

    def test_punctuation_and_spaces_are_stripped(self):
        self.assertTrue(npi_tools.validate("123-456-7893").valid)
        self.assertTrue(npi_tools.validate(" 123 456 7893 ").valid)

    def test_spreadsheet_apostrophe_is_stripped(self):
        self.assertEqual(npi_tools.normalise("'1234567893"), "1234567893")

    def test_fix_returns_the_corrected_npi(self):
        self.assertEqual(npi_tools.fix("1234567890"), "1234567893")

    def test_fix_gives_up_on_the_wrong_length(self):
        self.assertIsNone(npi_tools.fix("12345"))

    def test_fix_gives_up_on_the_wrong_first_digit(self):
        self.assertIsNone(npi_tools.fix("3234567899"))

    def test_kind_of(self):
        self.assertEqual(npi_tools.kind_of("1234567893"), npi_tools.INDIVIDUAL)
        self.assertIsNone(npi_tools.kind_of("nope"))


if __name__ == "__main__":
    unittest.main()
