import csv
import json
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
REGISTRY_FILE = BASE_DIR / "company_boards.json"
PUBLIC_BOARDS_CSV = BASE_DIR / "public_boards.csv"

SUPPORTED_SOURCES = ["greenhouse", "lever", "ashby"]


def load_company_boards():
    if not REGISTRY_FILE.exists():
        raise FileNotFoundError("company_boards.json file not found.")

    with REGISTRY_FILE.open("r", encoding="utf-8") as file:
        data = json.load(file)

    if not isinstance(data, dict):
        raise ValueError("Invalid company registry format.")

    for source in SUPPORTED_SOURCES:
        if source not in data:
            data[source] = []

        if not isinstance(data[source], list):
            raise ValueError(f"{source} must contain a list.")

    return data


def validate_registry():
    data = load_company_boards()
    valid_entries = []
    errors = []
    seen = set()

    source_entries = [
        (source, index, entry)
        for source in SUPPORTED_SOURCES
        for index, entry in enumerate(data[source], start=1)
    ]

    # Optional public board directory CSV.
    # Required columns: ats_vendor, company_name, board_slug.
    if PUBLIC_BOARDS_CSV.exists():
        with PUBLIC_BOARDS_CSV.open(
            "r",
            encoding="utf-8-sig",
            newline=""
        ) as file:
            reader = csv.DictReader(file)
            required = {"ats_vendor", "company_name", "board_slug"}

            if not reader.fieldnames or not required.issubset(
                set(reader.fieldnames)
            ):
                errors.append(
                    "public_boards.csv must contain ats_vendor, "
                    "company_name, and board_slug columns."
                )
            else:
                for line_number, row in enumerate(reader, start=2):
                    source_entries.append((
                        (row.get("ats_vendor") or "").strip().lower(),
                        line_number,
                        {
                            "company": row.get("company_name"),
                            "board": row.get("board_slug")
                        }
                    ))

    for source, index, entry in source_entries:
        if source not in SUPPORTED_SOURCES:
            errors.append(
                f"Unsupported ATS source '{source}' at entry {index}."
            )
            continue

        if not isinstance(entry, dict):
            errors.append(
                f"{source}: Entry {index} must be an object."
            )
            continue

        company = entry.get("company")
        board = entry.get("board")

        if not isinstance(company, str) or not company.strip():
            errors.append(
                f"{source}: Company name missing at entry {index}."
            )
            continue

        if not isinstance(board, str) or not board.strip():
            errors.append(
                f"{source}: Board ID missing at entry {index}."
            )
            continue

        company = company.strip()
        board = board.strip()
        key = (source, board.lower())

        # The JSON file and CSV may contain the same board.
        if key in seen:
            continue

        seen.add(key)
        valid_entries.append({
            "source": source,
            "company": company,
            "board": board
        })

    return valid_entries, errors


def get_all_company_boards():
    entries, errors = validate_registry()

    if errors:
        raise ValueError("\n".join(errors))

    return entries


if __name__ == "__main__":
    entries, errors = validate_registry()

    print("\nCareerIntel Company Registry")
    print("----------------------------")

    for source in SUPPORTED_SOURCES:
        count = sum(
            1 for entry in entries
            if entry["source"] == source
        )
        print(f"{source.title()}: {count} companies")

    print("----------------------------")
    print("Total companies:", len(entries))

    if errors:
        for error in errors:
            print("ERROR:", error)
    else:
        print("Registry structure is valid.")
