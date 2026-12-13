#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Moteur de Cohérence Contextuelle (MCC) — Version 52.

États internes :
    M_c  : Charge (accumulation de friction)
    M_r  : Régulation (protection produite)
    C    : Cohérence / contexte
    sigma: Stress résiduel max(0, M_c - M_r)

Le moteur est déterministe pour une séquence d'entrées donnée.
Il conserve un état interne mutable.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, asdict
from typing import Dict, Any, Callable, List, Optional


def _valider_reel(
    valeur: float,
    nom: str,
    minimum: Optional[float] = None,
) -> float:
    """Valide une valeur numérique réelle et finie."""
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)):
        raise ValueError(f"{nom} doit être numérique")

    valeur = float(valeur)

    if not math.isfinite(valeur):
        raise ValueError(f"{nom} doit être fini")

    if minimum is not None and valeur < minimum:
        raise ValueError(f"{nom} doit être supérieur ou égal à {minimum}")

    return valeur


def _valider_entier_non_negatif(valeur: int, nom: str) -> int:
    """Valide un entier non négatif."""
    if isinstance(valeur, bool) or not isinstance(valeur, int):
        raise ValueError(f"{nom} doit être un entier")

    if valeur < 0:
        raise ValueError(f"{nom} doit être positif ou nul")

    return valeur


@dataclass
class State:
    t: float
    M_c: float
    M_r: float
    C: float
    sigma: float
    step: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class MCCEngine:
    """
    Simulateur déterministe de cohérence contextuelle.

    Les mises à jour sont effectuées localement puis validées
    avant modification de l'état interne.
    """

    def __init__(
        self,
        dt: float = 0.1,
        friction_gain: float = 1.0,
        protection_gain: float = 0.8,
        stress_threshold: float = 0.5,
        context_decay: float = 0.05,
    ):
        self.dt = _valider_reel(dt, 'dt', minimum=0.0)

        if self.dt == 0.0:
            raise ValueError('dt doit être strictement positif')

        self.friction_gain = _valider_reel(
            friction_gain, 'friction_gain', minimum=0.0
        )

        self.protection_gain = _valider_reel(
            protection_gain, 'protection_gain', minimum=0.0
        )

        self.stress_threshold = _valider_reel(
            stress_threshold, 'stress_threshold', minimum=0.0
        )

        self.context_decay = _valider_reel(
            context_decay, 'context_decay', minimum=0.0
        )

        self.reset()

    def reset(self) -> None:
        """Restaure l'état initial du moteur."""
        self.M_c = 0.5
        self.M_r = 0.3
        self.C = 1.0
        self.t = 0.0
        self._step_count = 0

    def step(
        self,
        friction_externe: float,
        protection_demandee: float,
    ) -> State:
        """Effectue un pas de simulation validé."""

        friction = _valider_reel(
            friction_externe,
            'friction_externe',
            minimum=0.0,
        )

        protection = _valider_reel(
            protection_demandee,
            'protection_demandee',
            minimum=0.0,
        )

        # Calculs locaux : aucune mutation avant validation complète.
        nouveau_M_c = (
            self.M_c
            + friction * self.friction_gain * self.dt
        )

        protection_produite = (
            protection * self.C * self.protection_gain
        )

        nouveau_M_r = (
            self.M_r
            + protection_produite * self.dt
        )

        sigma = max(0.0, nouveau_M_c - nouveau_M_r)

        nouveau_C = self.C

        if sigma > self.stress_threshold:
            nouveau_C -= self.context_decay * self.dt

        nouveau_C = max(0.1, min(1.0, nouveau_C))

        nouveau_t = self.t + self.dt
        nouveau_step = self._step_count + 1

        valeurs = {
            'M_c': nouveau_M_c,
            'M_r': nouveau_M_r,
            'C': nouveau_C,
            'sigma': sigma,
            't': nouveau_t,
        }

        for nom, valeur in valeurs.items():
            if not math.isfinite(valeur):
                raise OverflowError(
                    f"Résultat numérique non fini : {nom}"
                )

        # Commit atomique de l'état.
        self.M_c = nouveau_M_c
        self.M_r = nouveau_M_r
        self.C = nouveau_C
        self.t = nouveau_t
        self._step_count = nouveau_step

        return State(
            t=round(nouveau_t, 4),
            M_c=round(nouveau_M_c, 6),
            M_r=round(nouveau_M_r, 6),
            C=round(nouveau_C, 6),
            sigma=round(sigma, 6),
            step=nouveau_step,
        )

    def run(
        self,
        n_steps: int,
        friction_fn: Optional[Callable[[int], float]] = None,
        protection_fn: Optional[Callable[[int], float]] = None,
    ) -> List[State]:
        """Exécute une simulation depuis l'état courant."""

        n_steps = _valider_entier_non_negatif(
            n_steps,
            'n_steps',
        )

        if friction_fn is None:
            friction_fn = lambda s: 0.3 + 0.1 * (s % 5 == 0)

        if protection_fn is None:
            protection_fn = lambda s: 0.7

        if not callable(friction_fn):
            raise TypeError('friction_fn doit être appelable')

        if not callable(protection_fn):
            raise TypeError('protection_fn doit être appelable')

        history = []

        for s in range(1, n_steps + 1):
            friction = friction_fn(s)
            protection = protection_fn(s)

            state = self.step(
                friction,
                protection,
            )

            history.append(state)

        return history
