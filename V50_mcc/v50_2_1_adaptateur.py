#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""V50.2.1 — Calibre puis journalise un seul run nominal."""

import argparse
import json
import math
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from v50_noyau import (
    Config,
    build_W,
    construire_profil,
    calibrer_dose,
    simuler,
)

from v50_2_mcc import MCCJournal


def _valider_reel(valeur, nom):
    """Vérifie qu'une valeur est numérique et finie."""
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)):
        raise ValueError(f'{nom} doit être numérique')

    valeur = float(valeur)

    if not math.isfinite(valeur):
        raise ValueError(f'{nom} doit être fini')

    return valeur


def _valider_seed(seed):
    """Valide une graine entière non négative."""
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError('seed doit être un entier')

    if seed < 0:
        raise ValueError('seed doit être positif ou nul')

    return seed


def executer(
    cfg,
    mode,
    alpha,
    gain,
    seed,
    dossier='journaux'
):
    """
    Exécute un run nominal.

    La calibration est réalisée avant toute création de journal.
    Le journal capture ensuite chaque étape de la simulation.
    """
    if mode not in ('chronique', 'aigu'):
        raise ValueError('Mode invalide')

    seed = _valider_seed(seed)
    alpha = _valider_reel(alpha, 'alpha')
    gain = _valider_reel(gain, 'gain')

    if not isinstance(cfg, Config):
        raise TypeError('cfg doit être une instance de Config')

    if not isinstance(dossier, (str, Path)):
        raise TypeError('dossier doit être un chemin valide')

    dossier = Path(dossier)

    rng = np.random.default_rng(seed)

    profil = construire_profil(
        mode,
        cfg.n_stress,
        cfg.n_recup
    )

    bruit = rng.normal(
        0,
        cfg.bruit_interne,
        size=(len(profil), 2)
    )

    W = build_W(alpha)

    # Calibration sans écriture dans le journal.
    amplitude, calibration = calibrer_dose(
        cfg,
        W,
        gain,
        profil,
        bruit
    )

    amplitude = _valider_reel(amplitude, 'amplitude')

    if not isinstance(calibration, dict):
        raise TypeError('Résultat de calibration invalide')

    if 'dose_reelle' not in calibration:
        raise ValueError(
            'La calibration ne contient pas dose_reelle'
        )

    dose_reelle = _valider_reel(
        calibration['dose_reelle'],
        'dose_reelle'
    )

    stamp = datetime.now(timezone.utc).strftime(
        '%Y%m%dT%H%M%S_%fZ'
    )

    run_id = (
        f'{mode}-a{alpha:.3f}-g{gain:.3f}-'
        f'seed{seed}-{stamp}'
    )

    chemin_journal = dossier / f'{run_id}.jsonl'

    journal = MCCJournal(
        chemin_journal,
        run_id
    )

    def observer(step, state, bilan, ctx):
        """Capture passive de l'état et du contexte à chaque étape."""

        conf = {
            'situation': {
                'phase': ctx['phase'],
                'mode': mode
            },
            'relations': {
                'matrice_W': ctx['W']
            },
            'facteurs_momentanes': {
                'profil_t': ctx['profil_t'],
                'amplitude': amplitude,
                'gain': gain,
                'alpha': alpha
            },
            'acteurs': None,
            'environnement': None,
            'traces_historiques': None
        }

        events = []

        if step == 0:
            events.append({
                'categorie': 'demarrage_run',
                'contenu': {
                    'mode': mode,
                    'alpha': alpha,
                    'gain': gain,
                    'seed': seed,
                    'amplitude': amplitude,
                    'dose_calibree': dose_reelle
                },
                'statut': 'observe',
                'provenance': (
                    'paramètres et résultat du calibrateur'
                ),
                'incertitude': 0.0
            })

        journal.capturer(
            step,
            state,
            conf,
            events,
            {
                'bilan': bilan,
                'version_noyau': 'V50.1 / V49.6.1-H'
            }
        )

    result = simuler(
        cfg,
        W,
        gain,
        profil,
        amplitude,
        bruit,
        observer=observer
    )

    if not isinstance(result, dict):
        raise TypeError(
            'Le noyau doit retourner un dictionnaire de résultats'
        )

    result.update({
        'amplitude_calibree': float(amplitude),
        'seed': seed,
        'run_id': run_id,
        'journal': str(chemin_journal)
    })

    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()

    parser.add_argument(
        '--seed',
        type=int,
        default=42
    )

    parser.add_argument(
        '--mode',
        choices=['chronique', 'aigu'],
        default='chronique'
    )

    parser.add_argument(
        '--alpha',
        type=float,
        default=0.0
    )

    parser.add_argument(
        '--gain',
        type=float,
        default=0.8
    )

    args = parser.parse_args()

    resultat = executer(
        Config(n_graines=1),
        args.mode,
        args.alpha,
        args.gain,
        args.seed
    )

    print(
        json.dumps(
            {
                k: v
                for k, v in resultat.items()
                if k not in ('phases', 'etat_stress')
            },
            indent=2,
            ensure_ascii=False
        )
    )
