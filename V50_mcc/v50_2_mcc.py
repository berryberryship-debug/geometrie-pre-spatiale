#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""V50.2 — Collecteur passif et journal append-only chaîné SHA-256."""

import copy
import hashlib
import json
import math

from pathlib import Path
from datetime import datetime, timezone


DIMENSIONS = (
    "acteurs",
    "relations",
    "situation",
    "environnement",
    "traces_historiques",
    "facteurs_momentanes",
)

STATUTS = {"observe", "rapporte", "infere"}


def normaliser(v):
    if v is None or isinstance(v, (str, bool, int)):
        return v

    if isinstance(v, float):
        if not math.isfinite(v):
            raise ValueError("NaN/inf interdits")
        return v

    if hasattr(v, "tolist"):
        return normaliser(v.tolist())

    if hasattr(v, "item"):
        return normaliser(v.item())

    if isinstance(v, dict):
        return {
            str(k): normaliser(x)
            for k, x in v.items()
        }

    if isinstance(v, (list, tuple)):
        return [normaliser(x) for x in v]

    raise TypeError(type(v).__name__)


def canonique(x):
    return json.dumps(
        normaliser(x),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def digest(x):
    return hashlib.sha256(
        canonique(x).encode("utf-8")
    ).hexdigest()


def verifier_journal(path):
    p = Path(path)

    prev = "0" * 64
    seq = 1
    rid = None
    last = -1

    if not p.exists():
        return {
            "valide": True,
            "nombre": 0,
            "dernier_hash": prev,
            "run_id": None,
            "derniere_etape": -1,
        }

    with p.open(encoding="utf8") as f:
        for n, line in enumerate(f, 1):
            if not line.strip():
                continue

            try:
                rec = json.loads(line)

                if not isinstance(rec, dict):
                    raise ValueError("Enregistrement non dictionnaire")

                h = rec.pop("hash", None)

                if not isinstance(h, str):
                    raise ValueError("Hash absent ou invalide")

                if rec.get("sequence") != seq:
                    raise ValueError("Séquence incorrecte")

                if rec.get("previous_hash") != prev:
                    raise ValueError("Hash précédent incorrect")

                if digest(rec) != h:
                    raise ValueError("Empreinte SHA-256 incorrecte")

                current_run = rec.get("run_id")

                if not isinstance(current_run, str) or not current_run:
                    raise ValueError("run_id absent ou invalide")

                if rid is None:
                    rid = current_run
                elif rid != current_run:
                    raise ValueError("run_id incohérent")

                step = rec.get("step")

                if (
                    isinstance(step, bool)
                    or not isinstance(step, int)
                    or step < 0
                    or step <= last
                ):
                    raise ValueError("Étape invalide ou non croissante")

                last = step
                prev = h
                seq += 1

            except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
                raise ValueError(
                    f"Journal invalide ligne {n}: {exc}"
                ) from exc

    return {
        "valide": True,
        "nombre": seq - 1,
        "dernier_hash": prev,
        "run_id": rid,
        "derniere_etape": last,
    }


def valider_evenement(e):
    req = {
        "categorie",
        "contenu",
        "statut",
        "provenance",
    }

    if not isinstance(e, dict) or not req.issubset(e):
        raise ValueError(f"Événement incomplet: {req}")

    x = normaliser(e)

    if not isinstance(x["categorie"], str) or not x["categorie"].strip():
        raise ValueError("Catégorie obligatoire")

    if x["statut"] not in STATUTS:
        raise ValueError("Statut épistémique invalide")

    if x["provenance"] in ("", None, {}, []):
        raise ValueError("Provenance obligatoire")

    inc = x.get("incertitude")

    if inc is not None:
        if (
            isinstance(inc, bool)
            or not isinstance(inc, (int, float))
            or not math.isfinite(inc)
            or not 0 <= inc <= 1
        ):
            raise ValueError("Incertitude hors [0,1]")

    x.setdefault("incertitude", None)
    x.setdefault("liens", [])
    x.setdefault("validite_debut", None)
    x.setdefault("validite_fin", None)

    return x


class MCCJournal:

    def __init__(self, path, run_id):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

        self.run_id = str(run_id)

        if not self.run_id:
            raise ValueError("run_id obligatoire")

        a = verifier_journal(self.path)

        if a["run_id"] not in (None, self.run_id):
            raise ValueError("Journal d’un autre run")

        self.seq = a["nombre"] + 1
        self.prev = a["dernier_hash"]
        self.last = a["derniere_etape"]

        self.event_seq = 0

        if self.path.exists():
            with self.path.open(encoding="utf8") as f:
                for line in f:
                    if line.strip():
                        rec = json.loads(line)
                        self.event_seq += len(rec.get("events", []))

    def capturer(
        self,
        step,
        system_state,
        configuration=None,
        evenements=None,
        metadata=None,
    ):
        if (
            isinstance(step, bool)
            or not isinstance(step, int)
            or step < 0
            or step <= self.last
        ):
            raise ValueError("Étape invalide/non croissante")

        cfg = configuration or {}

        if not isinstance(cfg, dict):
            raise TypeError("configuration doit être un dictionnaire")

        events = []
        next_event_seq = self.event_seq

        for e in evenements or []:
            x = valider_evenement(e)
            next_event_seq += 1

            x["event_id"] = (
                f"{self.run_id}:E{next_event_seq:08d}"
            )

            events.append(x)

        payload = {
            "version": "V50.2",
            "run_id": self.run_id,
            "sequence": self.seq,
            "step": step,
            "timestamp_utc": datetime.now(
                timezone.utc
            ).isoformat(),
            "system_state": normaliser(
                copy.deepcopy(system_state)
            ),
            "configuration": {
                d: normaliser(copy.deepcopy(cfg.get(d)))
                for d in DIMENSIONS
            },
            "events": events,
            "metadata": normaliser(metadata or {}),
            "previous_hash": self.prev,
        }

        h = digest(payload)
        rec = dict(payload, hash=h)

        with self.path.open("a", encoding="utf8") as f:
            f.write(canonique(rec) + "\n")
            f.flush()

        # Mise à jour de l'état interne après écriture réussie.
        self.prev = h
        self.seq += 1
        self.last = step
        self.event_seq = next_event_seq

        return h


if __name__ == "__main__":
    import tempfile

    with tempfile.TemporaryDirectory() as d:
        j = MCCJournal(
            Path(d) / "test.jsonl",
            "TEST",
        )

        j.capturer(0, {"x": 1.0})
        print(verifier_journal(j.path))
