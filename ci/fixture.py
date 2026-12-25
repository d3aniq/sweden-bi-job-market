"""Bygger en liten påhittad datamängd som hela pipelinen kan köras mot.

    python ci/fixture.py                 # korrekt data
    python ci/fixture.py --broken        # en terapiannons som ska stoppa bygget

Filerna läggs i landing i samma format som JobTechs och SCB:s, så att den
riktiga inläsningen (ingest/load_bronze.py) och hela dbt-projektet körs
oförändrade. Alla annonser, arbetsgivare och tal är påhittade.

TRAPS är facit för ordlistan: kända fällor och deras riktiga motsvarigheter,
med exakt de termer som ska hittas. ci/check.py jämför med vad dbt byggde.
"""
from __future__ import annotations

import argparse
import json
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "ingest"))
from common import DATA_DIR, LANDING, record  # noqa: E402

CARE = ("u1", "Undersköterska", "5321", "Undersköterskor", "Hälso- och sjukvård")
THERAPY = ("p1", "Psykolog", "2241", "Psykologer", "Hälso- och sjukvård")
SYSTEM = ("s1", "Systemutvecklare", "2512", "Mjukvaru- och systemutvecklare", "Data/IT")
OFFICE = ("k1", "Administratör", "4119", "Övriga kontorsassistenter", "Administration")

# (namn, yrke, annonstext, termer som ska hittas)
TRAPS = [
    ("powerbi i ett ord", SYSTEM, "Vi söker dig som kan PowerBI", {"power_bi"}),
    ("dax är ett språk", SYSTEM, "Mått i DAX för Power BI", {"dax", "power_bi"}),
    ("dax är ett aktieindex", OFFICE, "Du följer DAX och andra index", set()),
    ("dbt är ett verktyg", SYSTEM, "Modeller i dbt och Snowflake", {"dbt", "snowflake"}),
    ("dbt är terapi", THERAPY, "DBT, dialektisk beteendeterapi. Statistik i SQL", {"sql"}),
    ("dbt är bröstdiagnostik", CARE, "Mammografi med DBT. Skript i Python", {"python"}),
    ("dbt är ett dövblindteam", CARE, "DBT är vårt dövblindteam, med en egen pipeline", set()),
    ("dbt utan sammanhang räknas inte", OFFICE, "Meriterande: dbt", set()),
    ("sas är ett program", SYSTEM, "Statistik i SAS samt SPSS", {"sas", "spss"}),
    ("sas är ett flygbolag", OFFICE, "Kabinpersonal till SAS, med analys av flygtider", set()),
    ("fabric är en plattform", SYSTEM, "Vi bygger i Microsoft Fabric", {"fabric"}),
    ("service fabric är något annat", SYSTEM, "Tjänster i Azure Service Fabric", {"azure"}),
    ("fabric är tyg", OFFICE, "Sömnad i fabric och skinn", set()),
    ("airflow är ett verktyg", SYSTEM, "Flöden i Apache Airflow, köer i Kafka", {"airflow", "kafka"}),
    ("airflow är ventilation", OFFICE, "Montör: ventilation och airflow", set()),
    ("synapse är en plattform", SYSTEM, "Lager i Azure Synapse", {"azure", "synapse"}),
    ("synapse är ett företag", OFFICE, "Synapse söker receptionist", set()),
    ("r kräver sammanhang", SYSTEM, "Du skriver Python och R", {"python", "r"}),
    ("r är en avdelning", OFFICE, "Avdelning R söker vikarie", set()),
    ("excellent är inte excel", OFFICE, "Excellent service till våra gäster", set()),
    ("excel är excel", OFFICE, "Du behärskar Excel", {"excel"}),
    ("sql server är både och", SYSTEM, "Drift av SQL Server", {"sql", "sql_server"}),
    ("datalager på svenska", SYSTEM, "Vårt datalager och dess ETL", {"data_warehouse", "etl"}),
    ("bi-utvecklare är en roll", SYSTEM, "Teamet söker en BI-utvecklare", {"bi_role"}),
]

# Annonser utöver fällorna. Så många behövs för att EN avvisad annons ska
# rymmas under gränsen 1 på 10 000 i rejected_ads_are_few.
FILLERS = 12_000

PLACES = [("1480", "Göteborg", "14", "Västra Götalands län"),
          ("0180", "Stockholm", "01", "Stockholms län"),
          ("1280", "Malmö", "12", "Skåne län")]


def ad(ad_id: str, date: str, occupation=CARE, text: str = "Välkommen med din ansökan", place=PLACES[0],
       org: str = "5560000001", **extra) -> dict:
    concept, label, ssyk4, group, field = occupation
    code, municipality, region_code, region = place
    return {
        "id": f"id-{ad_id}", "original_id": ad_id, "headline": "Ledigt jobb",
        "description": {"text": text},
        "publication_date": f"{date}T08:00:00", "last_publication_date": f"{date}T23:59:59",
        "number_of_vacancies": 1, "source_type": "VIA_ANNONSERA",
        "employer": {"name": "Exempelbolaget AB", "organization_number": org,
                     "email": "hemlig@exempel.se"},
        "application_contacts": [{"email": "hemlig@exempel.se", "telephone": "000"}],
        "workplace_address": {"municipality": municipality, "municipality_code": code,
                              "region": region, "region_code": region_code},
        "occupation": [{"concept_id": concept, "label": label}],
        "occupation_group": [{"legacy_ams_taxonomy_id": ssyk4, "label": group}],
        "occupation_field": [{"label": field}],
        "employment_type": [{"label": "Vanlig anställning"}],
        "working_hours_type": {"label": "Heltid"},
        "scope_of_work": {"min": 100, "max": 100},
        "keywords": {"enriched": {"skill": []}},
        **extra,
    }


def write_zip(folder: str, name: str, rows: list[dict]) -> None:
    path = LANDING / "jobtech" / folder / f"{name}_jsonl.zip"
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(f"{name}.jsonl", "\n".join(json.dumps(r, ensure_ascii=False) for r in rows))
    record("fixture", folder, "ci/fixture.py", path)


def scb() -> None:
    """Tre tabeller med samma metodbyten som hos SCB. Länen summerar till riket."""
    years = {"YREG60": [2018], "YREG60N": [2019, 2020], "YREG60BAS": [2020, 2024]}
    for table, ys in years.items():
        counties = {"01": 300, "12": 100, "14": 200, "99": 5}
        cells = []
        for y in ys:
            for ssyk4 in ("2512", "5321"):
                for region, n in {**counties, "00": sum(counties.values())}.items():
                    cells.append({"key": [region, ssyk4, str(y)], "values": [str(n)]})
        path = LANDING / "scb" / f"{table}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"columns": [], "comments": [], "data": cells}), encoding="utf-8")
        record("fixture", "all", "ci/fixture.py", path)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--broken", action="store_true")
    broken = ap.parse_args().broken

    ads_2024 = [ad(f"trap-{i}", "2024-03-01", occ, text) for i, (_, occ, text, _) in enumerate(TRAPS)]
    ads_2024 += [ad(f"fyll-{i}", f"2024-{i % 12 + 1:02d}-{i % 28 + 1:02d}", place=PLACES[i % 3])
                 for i in range(FILLERS)]
    ads_2024 += [
        # Samma annons igen i nästa fil: den tidigaste ska vinna
        ad("dubblett", "2024-11-01"),
        # Siffra 3–4 i organisationsnumret är 13: under 20, alltså en enskild näringsidkare
        ad("enskild", "2024-05-01", SYSTEM, "Kan du Power BI?", org="8513000000"),
        # Berikningen hittar Power BI i en annons där ordlistan inte gör det
        ad("berikad", "2024-05-02", keywords={"enriched": {"skill": ["power bi"]}}),
    ]
    if broken:
        # Terapi utan ett enda av ordlistans undantagsord
        ads_2024.append(ad("fel", "2024-06-01", THERAPY, "Du håller grupper i DBT och för statistik i SQL"))
    write_zip("sample", "2024_beta1_1_percent", ads_2024)
    write_zip("sample", "2026-Q1_beta1_1_percent", [
        ad("dubblett", "2026-01-15"),
        ad("framtid", "2099-01-01"),
        ad("ny", "2026-02-01", SYSTEM, "Databricks och Power BI"),
    ])

    # 2018 saknar ort och yrke i stickprovet och kompletteras från en egen fil
    empty = dict.fromkeys(["workplace_address", "occupation", "occupation_group", "occupation_field", "source_type"])
    write_zip("sample", "2018_beta1_1_percent", [ad(f"gammal-{i}", "2018-04-01") | empty for i in range(20)])
    patch = [ad(f"gammal-{i}", "2018-04-01", place=PLACES[1]) for i in range(20)]
    write_zip("location_patch", "2018_municipality_patched_beta1_metadata", patch)
    scb()
    print(f"Påhittad data i {LANDING}: {len(TRAPS)} fällor, {FILLERS} utfyllnadsannonser")


if __name__ == "__main__":
    main()
