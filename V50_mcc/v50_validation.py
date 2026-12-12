#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""V50.5 — Tests d'intégration et de non-interférence."""

import json

import numpy as np
import pytest

from v50_noyau import (
    Config,
    build_W,
    construire_profil,
    simuler,
)

from v50_2_mcc import (
    MCCJournal,
    verifier_journal,
)

from v50_memoire import (
    MemoireCirconstancielle,
    Trace,
)

from v50_couplage import (
    CouplageCirconstanciel,
    RegleCouplage,
)


def test_non_interference():
    """
    Vérifie que l'ajout d'un observateur ne modifie pas
    les résultats numériques du noyau.
    """
    cfg = Config(
        n_graines=1,
        n_stress=20,
        n_recup=5
    )

    profil = construire_profil(
        'chronique',
        cfg.n_stress,
        cfg.n_recup
    )

    bruit = np.random.default_rng(123).normal(
        0,
        cfg.bruit_interne,
        size=(25, 2)
    )

    W = build_W(0.0)

    resultat_sans_observateur = simuler(
        cfg,
        W,
        0.8,
        profil,
        2.0,
        bruit
    )

    captures = []

    resultat_avec_observateur = simuler(
        cfg,
        W,
        0.8,
        profil,
        2.0,
        bruit,
        observer=lambda *args: captures.append(args)
    )

    assert len(captures) == 25

    cles_numeriques = (
        'dose_reelle',
        'F_min',
        'F_final',
        'x1_final',
        'x2_final',
        'distance_stress',
        'distance_finale',
        'max_residu',
        'max_erreur_couplage'
    )

    for cle in cles_numeriques:
        assert cle in resultat_sans_observateur
        assert cle in resultat_avec_observateur

        np.testing.assert_allclose(
            resultat_sans_observateur[cle],
            resultat_avec_observateur[cle],
            rtol=1e-12,
            atol=1e-12,
            err_msg=f'Non-interférence échouée : {cle}'
        )


def test_journal(tmp_path):
    """
    Vérifie l'écriture, la chaîne SHA-256 et
    la progression des étapes du journal.
    """
    chemin = tmp_path / 'j.jsonl'

    journal = MCCJournal(
        chemin,
        'TEST'
    )

    journal.capturer(0, {'x': 0.5})
    journal.capturer(1, {'x': 0.4})

    resultat = verifier_journal(chemin)

    assert resultat['valide'] is True
    assert resultat['nombre'] == 2
    assert resultat['run_id'] == 'TEST'
    assert resultat['derniere_etape'] == 1
    assert len(resultat['dernier_hash']) == 64


def test_journal_corrompu(tmp_path):
    """Vérifie qu'une modification du journal est détectée."""
    chemin = tmp_path / 'corrompu.jsonl'

    journal = MCCJournal(
        chemin,
        'TEST-CORRUPTION'
    )

    journal.capturer(0, {'x': 0.5})

    lignes = chemin.read_text(
        encoding='utf8'
    ).splitlines()

    enregistrement = json.loads(lignes[0])
    enregistrement['system_state']['x'] = 0.9

    chemin.write_text(
        json.dumps(enregistrement, ensure_ascii=False) + '\n',
        encoding='utf8'
    )

    with pytest.raises(ValueError):
        verifier_journal(chemin)


def test_memoire(tmp_path):
    """
    Vérifie l'activation, la décroissance et la
    sauvegarde/relecture d'une trace.
    """
    chemin = tmp_path / 'memoire.json'

    memoire = MemoireCirconstancielle(chemin)

    memoire.ajouter(
        Trace(
            'T',
            0,
            {'event': 'test'},
            'observe',
            'test',
            1.0,
            0.01
        )
    )

    assert memoire.activation('T', 0) == 1.0

    activation_10 = memoire.activation('T', 10)
    activation_100 = memoire.activation('T', 100)

    assert activation_10 < 1.0
    assert activation_100 < activation_10

    memoire.sauvegarder()

    memoire_rechargee = MemoireCirconstancielle(chemin)
    memoire_rechargee.charger()

    assert 'T' in memoire_rechargee.traces

    np.testing.assert_allclose(
        memoire_rechargee.activation('T', 10),
        activation_10,
        rtol=1e-12,
        atol=1e-12
    )


def test_couplage_inactif():
    """
    Vérifie que le couplage ne transmet aucun paramètre
    au moteur lorsqu'il est désactivé.
    """
    regle = RegleCouplage(
        'r',
        'f',
        'decay',
        0.02,
        0.1,
        0.0,
        0.5
    )

    resultat = CouplageCirconstanciel(
        [regle],
        actif=False
    ).evaluer({
        'f': 0.5
    })

    assert resultat['couplage_actif'] is False
    assert resultat['parametres_proposes'] == {}
    assert len(resultat['audit']) == 1
    assert resultat['audit'][0]['applique'] is False


def test_couplage_actif():
    """
    Vérifie le calcul d'une proposition lorsque le
    couplage est explicitement activé.
    """
    regle = RegleCouplage(
        'r',
        'f',
        'decay',
        0.02,
        0.1,
        0.0,
        0.5
    )

    resultat = CouplageCirconstanciel(
        [regle],
        actif=True
    ).evaluer({
        'f': 0.5
    })

    assert resultat['couplage_actif'] is True

    np.testing.assert_allclose(
        resultat['parametres_proposes']['decay'],
        0.11,
        rtol=1e-12,
        atol=1e-12
    )


def main():
    """Point d'entrée autonome des validations principales."""
    tests = {
        'non_interference': test_non_interference,
        'integrite_journal': None,
        'journal_corrompu': None,
        'memoire': None,
        'couplage_inactif': test_couplage_inactif,
        'couplage_actif': test_couplage_actif
    }

    # Les tests nécessitant tmp_path sont exécutés par pytest.
    # Le point d'entrée autonome exécute les autres contrôles.
    resultats = {}

    for nom, fonction in tests.items():
        if fonction is None:
            continue

        try:
            fonction()
            resultats[nom] = True
        except Exception as erreur:
            resultats[nom] = False
            print(f'{nom}: FAIL — {erreur}')

    for nom, resultat in resultats.items():
        print(f'{nom}: {"PASS" if resultat else "FAIL"}')

    print(
        'GLOBAL:',
        'PASS' if all(resultats.values()) else 'FAIL'
    )

    if not all(resultats.values()):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
