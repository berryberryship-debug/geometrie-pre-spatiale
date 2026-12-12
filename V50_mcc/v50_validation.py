#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""V50.5 — Tests d'intégration et de non-interférence."""

import tempfile

import numpy as np

from v50_1_noyau import (
    Config,
    build_W,
    construire_profil,
    simuler,
)
from v50_2_mcc import MCCJournal, verifier_journal
from v50_3_memoire import MemoireCirconstancielle, Trace
from v50_4_couplage import CouplageCirconstanciel, RegleCouplage


def test_non_interference():
    c = Config(n_graines=1, n_stress=20, n_recup=5)
    p = construire_profil("chronique", 20, 5)
    b = np.random.default_rng(123).normal(
        0, c.bruit_interne, (25, 2)
    )
    W = build_W(0.)

    resultat_sans_observation = simuler(c, W, .8, p, 2., b)

    captures = []
    resultat_avec_observation = simuler(
        c, W, .8, p, 2., b,
        observer=lambda *x: captures.append(x),
    )

    assert len(captures) == 25

    cles = (
        "dose_reelle",
        "F_min",
        "F_final",
        "x1_final",
        "x2_final",
        "distance_stress",
        "distance_finale",
        "max_residu",
        "max_erreur_couplage",
    )

    for cle in cles:
        assert resultat_sans_observation[cle] == resultat_avec_observation[cle]


def test_journal():
    with tempfile.TemporaryDirectory() as d:
        journal = MCCJournal(f"{d}/j.jsonl", "TEST")
        journal.capturer(0, {"x": .5})
        journal.capturer(1, {"x": .4})

        resultat = verifier_journal(journal.path)

        assert resultat["valide"] is True
        assert resultat["nombre"] == 2
        assert resultat["derniere_etape"] == 1


def test_memoire():
    memoire = MemoireCirconstancielle()
    memoire.ajouter(
        Trace("T", 0, {}, "observe", "test", 1., .01)
    )

    activation_initiale = memoire.activation("T", 0)
    activation_10 = memoire.activation("T", 10)
    activation_100 = memoire.activation("T", 100)

    assert activation_initiale == 1.
    assert activation_100 < activation_10
    assert activation_10 < activation_initiale


def test_couplage():
    regle = RegleCouplage(
        "r", "f", "decay", .02, .1, 0., .5
    )

    resultat = CouplageCirconstanciel(
        [regle], actif=False
    ).evaluer({"f": .5})

    assert resultat["parametres_proposes"] == {}
    assert resultat["couplage_actif"] is False


def main():
    tests = {
        "non_interference": test_non_interference,
        "integrite_journal": test_journal,
        "memoire": test_memoire,
        "couplage_inactif": test_couplage,
    }

    echecs = []

    for nom, fonction in tests.items():
        try:
            fonction()
            print(f"{nom}: PASS")
        except Exception as exc:
            echecs.append(nom)
            print(f"{nom}: FAIL — {exc}")

    print(
        "GLOBAL:",
        "PASS" if not echecs else "FAIL"
    )

    if echecs:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
