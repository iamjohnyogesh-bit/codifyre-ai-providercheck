"""Write the sample provider roster used in the README.

Valid NPIs are computed with the package's own check digit, so the sample is
honest: only the rows meant to fail fail.

    python3 examples/make_example.py
"""

from __future__ import annotations

import csv
import datetime as dt
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from providercheck.npi import check_digit  # noqa: E402


def npi(seed: str) -> str:
    return seed + check_digit(seed)


ROWS = [
    # npi seed, name, tin, taxonomy, type, effective, termination
    # clean individuals (seed starts with 1)
    (npi("124531959"), "Ada Lovelace MD", "123456789", "207Q00000X", "individual", "-400", ""),
    (npi("153812345"), "Grace Hopper MD", "234567891", "207R00000X", "individual", "-900", ""),
    (npi("192204351"), "Katherine Johnson MD", "345678912", "208600000X", "individual", "-250", ""),
    (npi("167957672"), "Radia Perlman MD", "456789123", "207W00000X", "individual", "-120", ""),
    # clean organisations (seed starts with 2)
    (npi("235630522"), "Northside Family Practice LLC", "567891234", "261QP2300X", "organisation", "-1500", ""),
    (npi("279987654"), "Riverbend Imaging PC", "678912345", "261QR0200X", "organisation", "-800", ""),
    (npi("298765432"), "Sunrise Pediatrics PA", "789123456", "261QP2300X", "organisation", "-600", ""),
    (npi("245678901"), "Harbor Physical Therapy LLC", "891234567", "261QP2000X", "organisation", "-300", ""),
    # a transposed check digit: the classic payer rejection
    (npi("123456789")[:-1] + "0", "Margaret Hamilton MD", "912345678", "207Q00000X", "individual", "-500", ""),
    # nine digits, missing the last one
    ("123456789", "Dorothy Vaughan MD", "223456789", "207Q00000X", "individual", "-200", ""),
    # starts with 3, so not an NPI at all
    ("323456789" + check_digit("323456789"), "Mary Jackson MD", "323456781", "207Q00000X", "individual", "-100", ""),
    # duplicate NPI, same person twice
    (npi("124531959"), "Ada Lovelace MD", "123456789", "207Q00000X", "individual", "-400", ""),
    # one NPI under two different names
    (npi("192204351"), "K. Johnson MD", "345678912", "208600000X", "individual", "-250", ""),
    # one TIN, two NPIs, one name: a group billing under several providers
    (npi("210402476"), "Northside Family Practice LLC", "567891234", "261QP2300X", "organisation", "-1500", ""),
    # terminated last year, still on the roster
    (npi("265934567"), "Bayview Cardiology PC", "445566778", "261QP2300X", "organisation", "-2000", "-380"),
    # effective next month
    (npi("274038299"), "Lakeside Dermatology LLC", "556677889", "261QP2300X", "organisation", "40", ""),
    # type mismatch: the NPI is an individual, the roster says organisation
    (npi("147759283"), "Priya Raman MD", "667788990", "207Q00000X", "organisation", "-300", ""),
    # no name at all
    (npi("159876543"), "", "778899001", "207Q00000X", "individual", "-100", ""),
    # TIN with 8 digits
    (npi("186543210"), "Omar Haddad MD", "12345678", "207Q00000X", "individual", "-150", ""),
    # taxonomy that is not a 10-character code
    (npi("132456789"), "Sofia Marino MD", "889900112", "207Q", "individual", "-90", ""),
    # no TIN
    (npi("141234567"), "Daniel Okafor MD", "", "207Q00000X", "individual", "-60", ""),
    # a clean organisation to finish on
    (npi("274567890"), "Cedar Park Urgent Care LLC", "990011223", "261QU0200X", "organisation", "-45", ""),
]


def main() -> None:
    today = dt.date.today()
    path = HERE / "roster.csv"
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["npi", "name", "tin", "taxonomy", "type", "effective_date", "termination_date"])
        for seed, name, tin, taxonomy, kind, effective, termination in ROWS:
            effective_date = (today + dt.timedelta(days=int(effective))).isoformat() if effective else ""
            termination_date = (today + dt.timedelta(days=int(termination))).isoformat() if termination else ""
            writer.writerow([seed, name, tin, taxonomy, kind, effective_date, termination_date])
    print(f"wrote {path} ({len(ROWS)} providers)")


if __name__ == "__main__":
    main()
