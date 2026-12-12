#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""V50.3 — Mémoire de traces circonstancielles, sans rétroaction moteur."""

from dataclasses import dataclass, asdict
from pathlib import Path
import json
import math


STATUTS_VALIDES = {'observe', 'rapporte', 'infere'}


def _valider_entier_non_negatif(valeur, nom):
    """Valide un entier non négatif, sans accepter les booléens."""
    if isinstance(valeur, bool) or not isinstance(valeur, int):
        raise ValueError(f'{nom} doit être un entier')
    if valeur < 0:
        raise ValueError(f'{nom} doit être positif ou nul')


def _valider_reel(valeur, nom, minimum=None, maximum=None):
    """Valide un réel fini, sans accepter les booléens."""
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)):
        raise ValueError(f'{nom} doit être numérique')

    valeur = float(valeur)

    if not math.isfinite(valeur):
        raise ValueError(f'{nom} doit être fini')

    if minimum is not None and valeur < minimum:
        raise ValueError(f'{nom} doit être supérieur ou égal à {minimum}')

    if maximum is not None and valeur > maximum:
        raise ValueError(f'{nom} doit être inférieur ou égal à {maximum}')

    return valeur


@dataclass
class Trace:
    trace_id: str
    origine_step: int
    contenu: object
    statut: str
    provenance: str
    persistance: float = 1.0
    taux_extinction: float = 0.0

    def __post_init__(self):
        if not isinstance(self.trace_id, str) or not self.trace_id.strip():
            raise ValueError('Identifiant de trace obligatoire')

        _valider_entier_non_negatif(self.origine_step, 'origine_step')

        if self.statut not in STATUTS_VALIDES:
            raise ValueError('Statut invalide')

        if not isinstance(self.provenance, str) or not self.provenance.strip():
            raise ValueError('Provenance obligatoire')

        self.persistance = _valider_reel(
            self.persistance,
            'persistance',
            minimum=0.0,
            maximum=1.0
        )

        self.taux_extinction = _valider_reel(
            self.taux_extinction,
            'taux_extinction',
            minimum=0.0
        )


class MemoireCirconstancielle:

    def __init__(self, path='memoire_v50_3.json'):
        self.path = Path(path)
        self.traces = {}

    def ajouter(self, t):
        """Ajoute une trace sans modifier le moteur de simulation."""
        if not isinstance(t, Trace):
            raise TypeError('Une instance de Trace est requise')

        # Nouvelle validation pour détecter une éventuelle mutation
        # de l'objet depuis sa construction.
        t.__post_init__()

        if t.trace_id in self.traces:
            raise ValueError('Identifiant déjà utilisé')

        self.traces[t.trace_id] = t

    def activation(self, trace_id, step):
        """Calcule l'activation d'une trace à une étape donnée."""
        _valider_entier_non_negatif(step, 'step')

        if not isinstance(trace_id, str) or not trace_id:
            raise ValueError('Identifiant de trace invalide')

        if trace_id not in self.traces:
            raise KeyError(f'Trace inconnue : {trace_id}')

        t = self.traces[trace_id]

        if step < t.origine_step:
            return 0.0

        delta = step - t.origine_step

        return float(
            t.persistance *
            math.exp(-t.taux_extinction * delta)
        )

    def actives(self, step, seuil=0.0):
        """Retourne les traces dont l'activation dépasse le seuil."""
        _valider_entier_non_negatif(step, 'step')

        seuil = _valider_reel(
            seuil,
            'seuil',
            minimum=0.0,
            maximum=1.0
        )

        resultat = []

        for trace_id, trace in self.traces.items():
            activation = self.activation(trace_id, step)

            if activation > seuil:
                resultat.append({
                    **asdict(trace),
                    'activation': activation,
                    'step_interrogation': step
                })

        return resultat

    def sauvegarder(self):
        """Sauvegarde les traces au format JSON V50.3."""
        donnees = {
            'version': 'V50.3',
            'traces': [
                asdict(trace)
                for trace in self.traces.values()
            ]
        }

        # Sérialisation préalable : une erreur de contenu ne doit pas
        # provoquer l'écriture d'un document JSON incomplet.
        contenu_json = json.dumps(
            donnees,
            ensure_ascii=False,
            indent=2,
            allow_nan=False
        )

        self.path.parent.mkdir(parents=True, exist_ok=True)

        self.path.write_text(
            contenu_json,
            encoding='utf8'
        )

    def charger(self):
        """Charge et valide intégralement une mémoire V50.3."""
        donnees = json.loads(
            self.path.read_text(encoding='utf8')
        )

        if not isinstance(donnees, dict):
            raise ValueError('Format de mémoire invalide')

        if donnees.get('version') != 'V50.3':
            raise ValueError('Version incompatible')

        traces_source = donnees.get('traces')

        if not isinstance(traces_source, list):
            raise ValueError('La liste des traces est invalide')

        # Construction temporaire : la mémoire existante n'est pas
        # remplacée tant que toutes les traces ne sont pas validées.
        nouvelles_traces = {}

        for donnees_trace in traces_source:
            if not isinstance(donnees_trace, dict):
                raise ValueError('Structure de trace invalide')

            trace = Trace(**donnees_trace)

            if trace.trace_id in nouvelles_traces:
                raise ValueError(
                    f'Identifiant de trace dupliqué : {trace.trace_id}'
                )

            nouvelles_traces[trace.trace_id] = trace

        self.traces = nouvelles_traces


if __name__ == '__main__':
    memoire = MemoireCirconstancielle()

    memoire.ajouter(
        Trace(
            'T1',
            0,
            {'event': 'test'},
            'observe',
            'test',
            1.0,
            0.01
        )
    )

    print(memoire.actives(20))
