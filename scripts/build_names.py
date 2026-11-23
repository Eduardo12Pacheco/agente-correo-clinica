#!/usr/bin/env python3
"""Generate the committed ``sample_data/names.json`` pool (T8).

The seed only needs a stable pool of Spanish first names and Ecuadorian-style
surnames.  Faker is a dev-only dependency (D4); this script is run once and its
output is committed so the runtime never depends on Faker or on version-specific
Faker behaviour (CLINIC.md deviation 5).

Usage: ``uv run python scripts/build_names.py``
"""

from __future__ import annotations

import json
import random
from pathlib import Path

from faker import Faker

SEED = 20261122
TARGET_FIRST_NAMES = 120
TARGET_SURNAMES = 96
MAX_ATTEMPTS = 5_000

# Hand-written Ecuadorian-style surnames (CLINIC.md: "Faker es_ES names adapted
# with an Ecuadorian surname list bundled in the repo").
SURNAMES = (
    "Alvarado",
    "Andrade",
    "Arévalo",
    "Arias",
    "Arroyo",
    "Avilés",
    "Bajaña",
    "Baque",
    "Barreiro",
    "Bastidas",
    "Bermeo",
    "Bonilla",
    "Borja",
    "Bravo",
    "Briones",
    "Burbano",
    "Cabrera",
    "Cáceres",
    "Calderón",
    "Camacho",
    "Cando",
    "Carrasco",
    "Cárdenas",
    "Carvajal",
    "Castillo",
    "Castro",
    "Cedeño",
    "Cerezo",
    "Chávez",
    "Chicaiza",
    "Choez",
    "Coello",
    "Contreras",
    "Cordero",
    "Cornejo",
    "Cortez",
    "Crespo",
    "Cuenca",
    "Delgado",
    "Espinoza",
    "Estrada",
    "Falconí",
    "Farfán",
    "Figueroa",
    "Flores",
    "Franco",
    "Gálvez",
    "García",
    "Garzón",
    "Giler",
    "Gómez",
    "Gonzaga",
    "González",
    "Guamán",
    "Guerrero",
    "Guevara",
    "Haro",
    "Herrera",
    "Hidalgo",
    "Holguín",
    "Icaza",
    "Intriago",
    "Jaramillo",
    "Jácome",
    "Jiménez",
    "Lara",
    "León",
    "Loor",
    "Loayza",
    "López",
    "Macías",
    "Maldonado",
    "Mancheno",
    "Mendoza",
    "Merino",
    "Miño",
    "Molina",
    "Moncayo",
    "Montenegro",
    "Mora",
    "Morales",
    "Moreira",
    "Mosquera",
    "Naranjo",
    "Navarrete",
    "Núñez",
    "Ochoa",
    "Ordoñez",
    "Orellana",
    "Ortega",
    "Pacheco",
    "Palacios",
    "Paredes",
    "Parrales",
    "Pazmiño",
    "Peñafiel",
    "Pérez",
    "Pico",
    "Piedra",
    "Ponce",
    "Preciado",
    "Quezada",
    "Quiñónez",
    "Ramírez",
    "Ramos",
    "Reinoso",
    "Reyes",
    "Rivadeneira",
    "Rivera",
    "Robles",
    "Rodríguez",
    "Rojas",
    "Romero",
    "Rosales",
    "Ruiz",
    "Salazar",
    "Salinas",
    "Sánchez",
    "Santana",
    "Sarmiento",
    "Segovia",
    "Solís",
    "Sornoza",
    "Suárez",
    "Tapia",
    "Terán",
    "Torres",
    "Triviño",
    "Valarezo",
    "Valdiviezo",
    "Valencia",
    "Valle",
    "Vargas",
    "Vásquez",
    "Vega",
    "Velasco",
    "Veliz",
    "Vera",
    "Villalba",
    "Villamar",
    "Vinueza",
    "Yánez",
    "Zambrano",
    "Zapata",
    "Zavala",
)

OUTPUT = (
    Path(__file__).resolve().parents[1]
    / "src"
    / "clinic_email_agent"
    / "sample_data"
    / "names.json"
)


def build_names() -> dict[str, list[str]]:
    """Return the deterministic first-name and surname pools."""
    faker = Faker("es_ES")
    Faker.seed(SEED)
    random.seed(SEED)
    first_names: set[str] = set()
    attempts = 0
    while len(first_names) < TARGET_FIRST_NAMES and attempts < MAX_ATTEMPTS:
        attempts += 1
        candidate = faker.first_name().strip()
        if candidate and all(character.isalpha() or character in " -" for character in candidate):
            first_names.add(candidate)
    if len(first_names) < TARGET_FIRST_NAMES:
        raise RuntimeError("could not generate enough first names")
    surnames = sorted({surname.strip() for surname in SURNAMES if surname.strip()})
    if len(surnames) < TARGET_SURNAMES:
        raise RuntimeError(f"need at least {TARGET_SURNAMES} surnames")
    return {
        "first_names": sorted(first_names),
        "surnames": surnames,
    }


def main() -> None:
    payload = build_names()
    OUTPUT.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(
        f"wrote {OUTPUT} with {len(payload['first_names'])} first names "
        f"and {len(payload['surnames'])} surnames"
    )


if __name__ == "__main__":
    main()
