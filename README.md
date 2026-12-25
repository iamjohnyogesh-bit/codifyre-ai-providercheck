# providercheck

**Catch the bad NPI before the payer does.**

Point it at a provider roster. It runs the real NPI check digit, spots duplicates and the same NPI under two names, catches TINs with the wrong number of digits, and flags providers who are terminated or not yet effective. Terminal, JSON, CSV, or a single-file dashboard.

Built by **Codifyre AI**. Python 3.9+, standard library only.

---

## Why

A transposed digit in an NPI does not look wrong. It is ten digits, it sits in the right column, and the claim goes out. Three weeks later it comes back as a rejection that reads like a payer problem, and someone spends an afternoon on a data entry error. The check digit is arithmetic, so a machine should do it: the tenth digit of every NPI is a Luhn check over the number with 80840 in front.

providercheck does that, plus the roster hygiene around it: duplicates, one NPI under two names, one TIN across several NPIs, missing names and TINs, terminated providers, future effective dates, and type mismatches between what the roster says and what the NPI's first digit actually is.

## Quickstart

```bash
git clone https://github.com/iamjohnyogesh-bit/codifyre-ai-providercheck.git
cd codifyre-ai-providercheck

python3 examples/make_example.py
python3 -m providercheck examples/roster.csv
```

```
providercheck 1.0.0  as of 2026-12-25
22 providers: 9 errors, 7 warnings, 6 clean
verdict: fix the errors before loading

1598765430  (1598765430)
  error   missing name: provider name is missing

Bayview Cardiology PC  (2659345674)
  error   terminated: terminated 2025-12-10, before 2026-12-25

Dorothy Vaughan MD  (123456789)
  error   bad NPI: NPI has 9 digits, needs 10

K. Johnson MD  (1922043512)
  error   one NPI, different names: NPI 1922043512 is on 2 rows with different names

Katherine Johnson MD  (1922043512)
  error   one NPI, different names: NPI 1922043512 is on 2 rows with different names

Margaret Hamilton MD  (1234567890)
  error   bad NPI: check digit is 0, should be 3 (with a corrected check digit it would be 1234567893)

Mary Jackson MD  (3234567899)
  error   bad NPI: NPI starts with 3; it must start with 1 (individual) or 2 (organisation)
```

Dashboard, one self-contained file, light by default with a dark toggle:

```bash
python3 -m providercheck examples/roster.csv --html report.html
```

The load file, holding only the rows with no errors:

```bash
python3 -m providercheck examples/roster.csv --clean-out clean_roster.csv
```

## The roster

Only `npi` is required.

| column | required | meaning |
| --- | --- | --- |
| `npi` | yes | the 10-digit NPI; spaces, dashes and a spreadsheet apostrophe are stripped |
| `name` | no | provider or group name; missing is an error |
| `tin` | no | 9 digits; missing is a warning, the wrong length is an error |
| `taxonomy` | no | 10-character code; anything else is a warning |
| `type` | no | `individual` or `organisation`; checked against the NPI's first digit |
| `effective_date` | no | `YYYY-MM-DD` or `MM/DD/YYYY`; a future date is a warning |
| `termination_date` | no | a past date is an error |
| `group` | no | carried through to the clean file |

## What is checked

| finding | severity | meaning |
| --- | --- | --- |
| `bad_npi` | error | wrong length, non-numeric, wrong first digit, or a failed check digit, with the corrected NPI suggested when one exists |
| `missing_name` | error | the row has no provider name |
| `bad_tin` | error | the TIN is not 9 digits |
| `missing_tin` | warning | no TIN on the row |
| `type_mismatch` | error | the roster says individual, the NPI is an organisation, or the reverse |
| `duplicate_npi` | warning | the same NPI on more than one row under the same name |
| `npi_shared_by_different_names` | error | one NPI, two different names |
| `same_tin_same_name` | warning | one TIN spread across several NPIs under one name |
| `terminated` | error | termination date is in the past |
| `not_yet_active` | warning | effective date is in the future |
| `dates_reversed` | error | termination before effective |
| `bad_date` | error | a date that does not parse |
| `odd_taxonomy` | warning | not a 10-character alphanumeric code |
| `odd_type` | warning | `type` is neither individual nor organisation |

## Options

```
providercheck ROSTER.csv
  --as-of YYYY-MM-DD    judge dates against this day (default: today)
  --format text|json|csv
  --html PATH           also write the dashboard
  --clean-out PATH      write the rows with no errors
  --fail-on error|warning|never   exit 1 at this level (default: error)
  --quiet               no stdout (pair with --html)
  --version
```

Exit codes: `0` fine, `1` findings at the level you asked for, `2` bad input.

In a load pipeline, so a bad roster never reaches the claims:

```bash
python3 -m providercheck roster.csv --clean-out load.csv --fail-on error
```

## What it does not do

This checks the data, not the enrollment. A valid NPI can still be out of network, a TIN can be right and unenrolled, and an NPI that passes the check digit is not proof that the provider exists in the payer's directory. For that, query NPPES and the payer's own provider lookup. Treat a clean run as "the arithmetic and the obvious hygiene are right", which is exactly the class of error that used to cost an afternoon.

## Layout

```
providercheck/
  npi.py       Luhn check digit over the 80840 prefix, normalising, fixing
  roster.py    CSV in, findings out, plus the clean-load CSV
  render.py    text, JSON, CSV, single-file HTML dashboard
  cli.py       the command line
tests/         80 tests
examples/      make_example.py writes the sample roster
```

## Tests

```bash
python3 -m unittest discover -s tests -t .
```

80 tests: the check digit against the canonical valid NPI, every failure reason, every roster check with its severity, the duplicate rules in all three shapes, the clean-file filter, every renderer, HTML escaping, and the CLI including each exit code.

## License

MIT, Copyright (c) 2026 Yogesh Ramasubbu.
