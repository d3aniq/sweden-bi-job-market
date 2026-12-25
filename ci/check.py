"""Jämför det dbt byggde av ci/fixture.py med facit.

dbt:s egna tester säger att datan hänger ihop. Det här säger att den är
rätt: att varje fälla i ordlistan gav exakt de termer den skulle, och att
besluten i silver (dubbletter, komplettering, avvisade annonser,
personuppgifter) blev som de är beskrivna.
"""
from __future__ import annotations

import sys

import duckdb

from fixture import DATA_DIR, FILLERS, TRAPS

con = duckdb.connect(str(DATA_DIR / "warehouse_sample.duckdb"), read_only=True)
failures = 0


def expect(name: str, got, want) -> None:
    global failures
    ok = got == want
    failures += not ok
    print(f"{'ok ' if ok else 'FEL'} {name}" + ("" if ok else f": fick {got!r}, väntade {want!r}"))


def one(sql: str):
    return con.execute(sql).fetchone()


for i, (name, _, _, terms) in enumerate(TRAPS):
    rows = con.execute("select term_id from silver.ad_term_matches where ad_id = ?", [f"trap-{i}"]).fetchall()
    expect(f"ordlistan: {name}", {r[0] for r in rows}, terms)

is_data_ad = dict(con.execute("select ad_id, is_data_ad from silver.ad_classification").fetchall())
names = {t[0]: f"trap-{i}" for i, t in enumerate(TRAPS)}
expect("bara SQL Server räcker inte för en dataannons", is_data_ad[names["sql server är både och"]], False)
expect("ett datalager räcker", is_data_ad[names["datalager på svenska"]], True)
expect("terapi är ingen dataannons", is_data_ad[names["dbt är terapi"]], False)

expect("antal unika annonser", one("select count(*) from silver.job_ads")[0], len(TRAPS) + FILLERS + 3 + 1 + 20)
expect("dubbletten räknas en gång, med första datumet",
       one("select count(*), min(published_date)::varchar from silver.job_ads where ad_id = 'dubblett'"),
       (1, "2024-11-01"))
expect("annonsen från 2099 är avvisad med orsak",
       con.execute("select ad_id, reason from silver.rejected_ads").fetchall(),
       [("framtid", "publicerad efter filens period")])
expect("2018 har fått ort och yrke från kompletteringen",
       con.execute("select distinct municipality_code, region_code, ssyk4, location_source, occupation_source "
                   "from silver.job_ads where year(published_date) = 2018").fetchall(),
       [("0180", "01", "5321", "komplettering", "komplettering")])
expect("en enskild näringsidkares nummer når aldrig gold",
       one("select employer_type, employer_key from gold.fact_job_ad where ad_id = 'enskild'"),
       ("enskild näringsidkare", None))
expect("berikningen ensam om Power BI i en annons",
       one("select n_enrichment_only from gold.fact_term_source where term_id = 'power_bi' and year = 2024")[0], 1)
expect("SCB: BAS används från 2020, RAMS före",
       con.execute("select distinct year, source_table from gold.fact_employment order by 1").fetchall(),
       [(2018, "YREG60"), (2019, "YREG60N"), (2020, "YREG60BAS"), (2024, "YREG60BAS")])

leaks = [f.name for f in (DATA_DIR / "bronze").rglob("*.parquet")
         if con.execute(f"select count(*) from read_parquet('{f.as_posix()}') t "
                        "where t::varchar like '%hemlig@exempel.se%'").fetchone()[0]]
expect("kontaktuppgifter läses aldrig in i bronze", leaks, [])

print(f"\n{failures} fel" if failures else "\nAllt stämmer med facit")
sys.exit(1 if failures else 0)
