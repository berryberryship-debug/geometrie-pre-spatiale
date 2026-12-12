#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""V50.4 — Propositions de couplage causal, désactivées par défaut."""

from dataclasses import dataclass, asdict
import math


STATUT_COUPLAGE = 'hypothese_a_tester'


def _reel_fini(valeur, nom):
    """Valide une valeur numérique réelle et finie."""
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)):
        raise ValueError(f'{nom} doit être numérique')

    valeur = float(valeur)

    if not math.isfinite(valeur):
        raise ValueError(f'{nom} doit être fini')

    return valeur


@dataclass(frozen=True)
class RegleCouplage:
    nom: str
    facteur: str
    parametre_cible: str
    coefficient: float
    valeur_reference: float
    minimum: float
    maximum: float
    statut: str = STATUT_COUPLAGE

    def __post_init__(self):
        for champ in ('nom', 'facteur', 'parametre_cible'):
            valeur = getattr(self, champ)

            if not isinstance(valeur, str) or not valeur.strip():
                raise ValueError(f'{champ} obligatoire')

        coefficient = _reel_fini(self.coefficient, 'coefficient')
        reference = _reel_fini(
            self.valeur_reference,
            'valeur_reference'
        )
        minimum = _reel_fini(self.minimum, 'minimum')
        maximum = _reel_fini(self.maximum, 'maximum')

        if minimum > maximum:
            raise ValueError('Bornes invalides')

        if not minimum <= reference <= maximum:
            raise ValueError('Valeur de référence hors bornes')

        if self.statut != STATUT_COUPLAGE:
            raise ValueError(
                'Statut causal doit rester hypothétique'
            )

        # Les champs sont déjà numériques et finis ; aucune conversion
        # n'est nécessaire pour préserver les valeurs originales.


class CouplageCirconstanciel:

    def __init__(self, regles=(), actif=False):
        if not isinstance(actif, bool):
            raise ValueError('actif doit être un booléen')

        self.regles = tuple(regles)

        if not all(isinstance(r, RegleCouplage) for r in self.regles):
            raise TypeError(
                'Toutes les règles doivent être des RegleCouplage'
            )

        noms = [r.nom for r in self.regles]

        if len(noms) != len(set(noms)):
            raise ValueError('Noms de règles dupliqués')

        self.actif = actif

    def evaluer(self, facteurs):
        """
        Évalue les règles circonstancielles.

        Lorsque le couplage est inactif, les propositions sont calculées
        et auditées, mais aucun paramètre n'est transmis au moteur.
        """
        if not isinstance(facteurs, dict):
            raise TypeError('facteurs doit être un dictionnaire')

        propositions = {}
        audit = []

        for regle in self.regles:

            if regle.facteur not in facteurs:
                audit.append({
                    'regle': regle.nom,
                    'statut': 'facteur_absent'
                })
                continue

            facteur = _reel_fini(
                facteurs[regle.facteur],
                regle.facteur
            )

            if not 0.0 <= facteur <= 1.0:
                raise ValueError(
                    f'{regle.facteur} doit être normalisé dans [0,1]'
                )

            valeur_proposee = (
                regle.valeur_reference
                + regle.coefficient * facteur
            )

            valeur_proposee = min(
                regle.maximum,
                max(regle.minimum, valeur_proposee)
            )

            entree_audit = {
                **asdict(regle),
                'facteur': facteur,
                'valeur_proposee': valeur_proposee,
                'applique': self.actif
            }

            audit.append(entree_audit)

            if self.actif:
                propositions[regle.parametre_cible] = valeur_proposee

        return {
            'couplage_actif': self.actif,
            'parametres_proposes': propositions,
            'audit': audit,
            'statut': (
                'hypothèses à tester, non causalité démontrée'
            )
        }


if __name__ == '__main__':
    regle = RegleCouplage(
        'exposition_decay',
        'exposition',
        'decay',
        0.02,
        0.1,
        0.0,
        0.5
    )

    resultat = CouplageCirconstanciel(
        [regle],
        actif=False
    ).evaluer({'exposition': 0.7})

    print(resultat)
