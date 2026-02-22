#!/usr/bin/env python3
"""Generate a realistic NYC real estate demo dataset for SRA benchmarking."""

from __future__ import annotations

import argparse
import os
import random
from datetime import date, timedelta
from pathlib import Path


def _resolve_workspace_root() -> Path:
    preferred = Path(os.path.expanduser("~/workspace"))
    if preferred.exists():
        return preferred
    return Path(__file__).resolve().parents[2]


WORKSPACE_ROOT = _resolve_workspace_root()

BOROUGH_NEIGHBORHOODS = {
    "Manhattan": [
        ("Upper West Side", "10024", 40.7870, -73.9754, 1850),
        ("Chelsea", "10011", 40.7465, -74.0014, 1950),
        ("Harlem", "10027", 40.8116, -73.9465, 1250),
        ("SoHo", "10012", 40.7233, -74.0030, 2400),
    ],
    "Brooklyn": [
        ("Williamsburg", "11211", 40.7081, -73.9571, 1200),
        ("Park Slope", "11215", 40.6720, -73.9770, 1100),
        ("Bedford-Stuyvesant", "11216", 40.6872, -73.9418, 820),
        ("Brooklyn Heights", "11201", 40.6960, -73.9950, 1300),
    ],
    "Queens": [
        ("Astoria", "11102", 40.7644, -73.9235, 820),
        ("Long Island City", "11101", 40.7447, -73.9485, 980),
        ("Forest Hills", "11375", 40.7181, -73.8448, 700),
        ("Flushing", "11354", 40.7675, -73.8331, 760),
    ],
    "Bronx": [
        ("Riverdale", "10471", 40.9006, -73.9067, 640),
        ("Fordham", "10458", 40.8612, -73.8900, 520),
        ("Mott Haven", "10454", 40.8080, -73.9222, 590),
    ],
    "Staten Island": [
        ("St. George", "10301", 40.6437, -74.0736, 520),
        ("Great Kills", "10308", 40.5521, -74.1515, 470),
        ("Tottenville", "10307", 40.5120, -74.2510, 440),
    ],
}

PROPERTY_WEIGHTS = {
    "Manhattan": [("Condo", 0.38), ("Co-op", 0.35), ("Townhouse", 0.10), ("Multi-Family", 0.07), ("Commercial", 0.10)],
    "Brooklyn": [("Condo", 0.26), ("Co-op", 0.10), ("Townhouse", 0.17), ("Multi-Family", 0.32), ("Commercial", 0.15)],
    "Queens": [("Condo", 0.20), ("Co-op", 0.08), ("Townhouse", 0.08), ("Multi-Family", 0.44), ("Commercial", 0.20)],
    "Bronx": [("Condo", 0.10), ("Co-op", 0.06), ("Townhouse", 0.08), ("Multi-Family", 0.56), ("Commercial", 0.20)],
    "Staten Island": [("Condo", 0.12), ("Co-op", 0.05), ("Townhouse", 0.11), ("Multi-Family", 0.50), ("Commercial", 0.22)],
}

STREET_NAMES = [
    "Bedford", "Atlantic", "Lexington", "Madison", "Broadway", "Canal", "Grand", "Nassau", "Kent", "Wythe",
    "Franklin", "Clinton", "Union", "Fulton", "Greene", "Prospect", "Park", "Dean", "Montague", "Roosevelt",
]
STREET_TYPES = ["Ave", "St", "Blvd", "Pl", "Rd", "Ln", "Way"]

FIRST_NAMES = [
    "Ava", "Liam", "Noah", "Sophia", "Maya", "Ethan", "Olivia", "Mason", "Isabella", "Lucas", "Harper", "Elijah",
    "Grace", "Logan", "Amelia", "Zoe", "Daniel", "Carter", "Nina", "Priya", "Marcus", "Jaden", "Henry", "Ella",
]
LAST_NAMES = [
    "Chen", "Singh", "Kapoor", "Rodriguez", "Kim", "Patel", "Bennett", "Hughes", "Sullivan", "Foster", "Wright",
    "Taylor", "Campbell", "Diaz", "Brooks", "Henderson", "Morgan", "Rossi", "Khan", "Price", "Nguyen", "James",
]

BROKERAGES = [
    "Compass NYC", "Corcoran Group", "Douglas Elliman", "Serhant", "Sotheby's International Realty",
    "Brown Harris Stevens", "Keller Williams NYC", "Nest Seekers", "The Agency New York", "Halstead",
]

POWER_BUYER_CONTROLLERS = [
    "M. Rossi", "L. Kaplan", "A. Chen", "S. Bennett", "P. Singh", "R. Foster", "D. Kim", "N. Patel", "T. Morgan", "J. Diaz",
    "G. Wright", "E. Sullivan", "C. Henderson", "K. Hughes", "B. James",
]

DESCRIPTION_OPENERS = [
    "This {ptype} sits on a quiet block in {neighborhood}.",
    "A rare {ptype} opportunity in {neighborhood} with strong upside.",
    "Positioned in the heart of {neighborhood}, this {ptype} blends character and function.",
]
DESCRIPTION_FEATURES = [
    "The interior offers generous proportions, high ceilings, and warm natural light.",
    "Recent updates include modern mechanicals and thoughtfully refreshed finishes.",
    "Classic details remain intact, including pre-war millwork and exposed brick accents.",
    "The layout supports flexible living with room for a home office or guest suite.",
    "Investors will appreciate the value-add potential and durable rent demand.",
    "The property has a turnkey feel, with renovated kitchens and upgraded baths.",
]
DESCRIPTION_CLOSES = [
    "Near parks, transit, and neighborhood favorites.",
    "Minutes from major subway lines and local retail corridors.",
    "A strong fit for end-users and long-hold investors alike.",
]


def _pick_weighted(options):
    labels, weights = zip(*options)
    return random.choices(labels, weights=weights, k=1)[0]


def _random_person() -> str:
    return f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"


def _random_llc(seed_name: str | None = None) -> str:
    stem = seed_name or random.choice(LAST_NAMES)
    suffix = random.choice(["Holdings", "Capital", "Investments", "Realty", "Properties", "Management"])
    return f"{stem} {suffix} LLC"


def _sale_date_with_seasonality() -> date:
    start = date(2020, 1, 1)
    years = [2020, 2021, 2022, 2023, 2024, 2025]
    year = random.choices(years, weights=[0.12, 0.14, 0.16, 0.18, 0.21, 0.19], k=1)[0]
    month_weights = {
        1: 0.55, 2: 0.60, 3: 0.95, 4: 1.20, 5: 1.35, 6: 1.30,
        7: 1.18, 8: 1.10, 9: 1.06, 10: 0.95, 11: 0.82, 12: 0.74,
    }
    month = random.choices(list(month_weights.keys()), weights=list(month_weights.values()), k=1)[0]
    day = random.randint(1, 28)
    _ = start
    return date(year, month, day)


def _sqft_for_type(ptype: str) -> int:
    ranges = {
        "Condo": (550, 1800),
        "Co-op": (500, 1600),
        "Townhouse": (1600, 4200),
        "Multi-Family": (1800, 6800),
        "Commercial": (900, 9000),
    }
    low, high = ranges[ptype]
    return int(random.randint(low, high))


def _description(ptype: str, neighborhood: str) -> str:
    opener = random.choice(DESCRIPTION_OPENERS).format(ptype=ptype.lower(), neighborhood=neighborhood)
    features = random.sample(DESCRIPTION_FEATURES, k=2)
    closer = random.choice(DESCRIPTION_CLOSES)
    return " ".join([opener, *features, closer])


def generate_demo(rows: int, output: Path, seed: int = 42) -> Path:
    try:
        import numpy as np  # noqa: WPS433
        import pandas as pd  # noqa: WPS433
    except ModuleNotFoundError as exc:  # pragma: no cover - environment dependent
        raise RuntimeError(
            "Missing dependency for generate_demo. Install requirements-sra.txt first."
        ) from exc

    random.seed(seed)
    np.random.seed(seed)

    output.parent.mkdir(parents=True, exist_ok=True)

    # Build LLC network map: each controller manages 2-4 LLC shells.
    llc_networks: dict[str, list[str]] = {}
    for controller in POWER_BUYER_CONTROLLERS:
        llcs = [_random_llc(seed_name=controller.split(".")[-1].strip()) for _ in range(random.randint(2, 4))]
        llc_networks[controller] = sorted(set(llcs))

    power_targets: dict[str, int] = {
        controller: random.randint(5, 20) for controller in POWER_BUYER_CONTROLLERS
    }

    records: list[dict] = []

    boroughs = list(BOROUGH_NEIGHBORHOODS.keys())
    borough_weights = [0.23, 0.33, 0.24, 0.12, 0.08]

    for idx in range(rows):
        listing_id = f"NYC{idx + 1:06d}"

        borough = random.choices(boroughs, weights=borough_weights, k=1)[0]
        neighborhood, zip_code, base_lat, base_lng, base_ppsf = random.choice(BOROUGH_NEIGHBORHOODS[borough])
        property_type = _pick_weighted(PROPERTY_WEIGHTS[borough])

        street_num = random.randint(10, 9999)
        street = random.choice(STREET_NAMES)
        street_type = random.choice(STREET_TYPES)
        unit = f" Apt {random.randint(1, 40)}{random.choice(['A', 'B', 'C', ''])}" if random.random() < 0.35 else ""
        address = f"{street_num} {street} {street_type}{unit}".strip()

        latitude = float(np.random.normal(base_lat, 0.0045))
        longitude = float(np.random.normal(base_lng, 0.0045))

        sqft = _sqft_for_type(property_type)
        bedrooms = max(0, min(8, int(round(sqft / random.uniform(420, 700)))))
        bathrooms = max(1, min(6, int(round(bedrooms * random.uniform(0.7, 1.2))) or 1))
        year_built = random.randint(1895, 2023)

        ppsf_multiplier = {
            "Condo": 1.10,
            "Co-op": 0.92,
            "Townhouse": 1.22,
            "Multi-Family": 0.86,
            "Commercial": 0.95,
        }[property_type]
        ppsf = base_ppsf * ppsf_multiplier * np.random.normal(1.0, 0.12)
        sale_price = int(max(120_000, round((sqft * ppsf) / 1000) * 1000))
        assessed_value = int(max(90_000, round(sale_price * np.random.uniform(0.62, 0.84) / 1000) * 1000))

        sale_dt = _sale_date_with_seasonality()

        seller_name = _random_person() if random.random() < 0.65 else _random_llc()

        use_power_buyer = random.random() < 0.28 and any(v > 0 for v in power_targets.values())
        buyer_controller = ""
        buyer_network_id = ""
        if use_power_buyer:
            active = [k for k, v in power_targets.items() if v > 0]
            buyer_controller = random.choice(active)
            power_targets[buyer_controller] -= 1
            buyer_network_id = buyer_controller.replace(" ", "").replace(".", "").lower()
            if random.random() < 0.78:
                buyer_name = random.choice(llc_networks[buyer_controller])
            else:
                buyer_name = buyer_controller
        else:
            if random.random() < 0.58:
                buyer_name = _random_person()
            else:
                buyer_name = _random_llc()

        agent_name = _random_person()
        brokerage = random.choice(BROKERAGES)
        description = _description(property_type, neighborhood)

        record = {
            "listing_id": listing_id,
            "address": address,
            "borough": borough,
            "neighborhood": neighborhood,
            "zip_code": zip_code,
            "latitude": round(latitude, 6),
            "longitude": round(longitude, 6),
            "property_type": property_type,
            "bedrooms": bedrooms,
            "bathrooms": bathrooms,
            "sqft": sqft,
            "year_built": year_built,
            "sale_price": sale_price,
            "assessed_value": assessed_value,
            "sale_date": sale_dt.isoformat(),
            "seller_name": seller_name,
            "buyer_name": buyer_name,
            "buyer_controller": buyer_controller,
            "buyer_network_id": buyer_network_id,
            "agent_name": agent_name,
            "brokerage": brokerage,
            "description": description,
        }
        records.append(record)

    frame = pd.DataFrame.from_records(records)
    frame.to_csv(output, index=False)
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate NYC real estate demo dataset")
    parser.add_argument("--rows", type=int, default=50000, help="Number of rows (default: 50000)")
    parser.add_argument("--seed", type=int, default=42, help="Random seed")
    parser.add_argument("--output", help="Output CSV path")
    args = parser.parse_args()

    default_output = WORKSPACE_ROOT / "sra-data" / "demo" / "nyc_real_estate_50k.csv"
    output_path = Path(args.output).expanduser() if args.output else default_output

    output = generate_demo(rows=args.rows, output=output_path, seed=args.seed)
    print(f"Demo dataset generated: {output}")
    print(f"Rows: {args.rows:,}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
