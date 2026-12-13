#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Journal cryptographique pour le MCC — V52.

Deux modes :
    with_memory=True  : chaînage SHA-256.
    with_memory=False : empreinte indépendante par entrée.
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Dict, Any, Optional, Iterator


def _sha256(data: str | bytes) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def _canonique(data: Dict[str, Any]) -> str:
    """Sérialisation JSON déterministe et stricte."""
    return json.dumps(
        data,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def _valider_json(value: Any) -> None:
    """Refuse les valeurs non sérialisables ou non finies."""
    if value is None or isinstance(value, (str, bool, int)):
        return

    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("Valeur numérique non finie")
        return

    if isinstance(value, list):
        for item in value:
            _valider_json(item)
        return

    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise TypeError("Les clés JSON doivent être des chaînes")
            _valider_json(item)
        return

    raise TypeError(
        f"Type non sérialisable dans le journal : {type(value).__name__}"
    )


def verifier_entrees(
    entries: Iterator[Dict[str, Any]],
    with_memory: bool = True,
) -> tuple[Optional[str], int]:
    """Vérifie les empreintes et la chaîne d'un ensemble d'entrées."""
    previous_hash = None
    count = 0

    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("Entrée de journal invalide")

        if "hash" not in entry:
            raise ValueError("Hash manquant")

        record = dict(entry)
        recorded_hash = record.pop("hash")

        if not isinstance(recorded_hash, str):
            raise ValueError("Format de hash invalide")

        if len(recorded_hash) != 64:
            raise ValueError("Longueur de hash invalide")

        try:
            int(recorded_hash, 16)
        except ValueError as erreur:
            raise ValueError("Hash hexadécimal invalide") from erreur

        expected_previous = previous_hash if with_memory else None

        if record.get("prev_hash") != expected_previous:
            raise ValueError("Chaînage précédent incohérent")

        calculated_hash = _sha256(_canonique(record))

        if calculated_hash != recorded_hash:
            raise ValueError("Intégrité SHA-256 invalide")

        previous_hash = recorded_hash
        count += 1

    return previous_hash, count


class JournalMCC:
    """Journal append-only avec intégrité SHA-256."""

    def __init__(
        self,
        path: str | Path,
        with_memory: bool = True,
    ):
        if not isinstance(with_memory, bool):
            raise ValueError("with_memory doit être un booléen")

        self.path = Path(path)
        self.with_memory = with_memory
        self.previous_hash: Optional[str] = None
        self._count = 0
        self._file = None

        self.path.parent.mkdir(parents=True, exist_ok=True)

        if self.path.exists():
            entries = list(self.iterate(self.path))
            self.previous_hash, self._count = verifier_entrees(
                iter(entries),
                self.with_memory,
            )

        # Mode append : ne détruit jamais les entrées précédentes.
        self._file = open(
            self.path,
            "a",
            encoding="utf-8",
        )

    def log(self, state: Dict[str, Any]) -> str:
        """Ajoute une entrée et retourne son empreinte SHA-256."""
        if self._file is None or self._file.closed:
            raise RuntimeError("Journal fermé")

        if not isinstance(state, dict):
            raise TypeError("state doit être un dictionnaire")

        entry = dict(state)

        if "hash" in entry or "prev_hash" in entry:
            raise ValueError(
                "Les champs hash et prev_hash sont réservés au journal"
            )

        _valider_json(entry)

        entry["prev_hash"] = (
            self.previous_hash if self.with_memory else None
        )

        current_hash = _sha256(_canonique(entry))

        record = dict(entry)
        record["hash"] = current_hash

        serialized = _canonique(record) + "\n"

        self._file.write(serialized)
        self._file.flush()

        self.previous_hash = current_hash
        self._count += 1

        return current_hash

    def close(self) -> None:
        if self._file is not None and not self._file.closed:
            self._file.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    @property
    def count(self) -> int:
        return self._count

    @staticmethod
    def read(path: str | Path) -> list[Dict[str, Any]]:
        """Lit un journal existant."""
        return list(JournalMCC.iterate(path))

    @staticmethod
    def iterate(path: str | Path) -> Iterator[Dict[str, Any]]:
        """Itère sur un journal sans tout charger en mémoire."""
        with open(path, "r", encoding="utf-8") as file:
            for line_number, line in enumerate(file, 1):
                line = line.strip()

                if not line:
                    continue

                try:
                    entry = json.loads(line)
                except json.JSONDecodeError as erreur:
                    raise ValueError(
                        f"JSON invalide à la ligne {line_number}"
                    ) from erreur

                if not isinstance(entry, dict):
                    raise ValueError(
                        f"Entrée invalide à la ligne {line_number}"
                    )

                yield entry
