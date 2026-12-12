#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
V50.6 — Orchestrateur MCC

Exécution complète du plan expérimental :
- modes chronique et aigu ;
- combinaisons alpha / gain ;
- graines reproductibles ;
- journalisation MCC de chaque simulation ;
- validation bloquante de tous les journaux.

Les simulations sont exécutées par l'adaptateur existant.
Le noyau scientifique n'est pas dupliqué ici.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from v50_noyau import Config
from v50_2_1_adaptateur import executer
from v50_2_mcc import verifier_journal


class OrchestrateurV50:
    """Coordonne les simulations et contrôle leur traçabilité."""

    MODES: tuple[str, ...] = ("chronique", "aigu")

    def __init__(
        self,
        cfg_base: Config | None = None,
        dossier: str | Path = "journaux",
    ) -> None:
        self.cfg = cfg_base if cfg_base is not None else Config()
        if not isinstance(self.cfg, Config):
            raise TypeError("cfg_base doit être une instance de Config.")

        self.dossier = Path(dossier)
        self.historique: list[dict[str, Any]] = []
        self.journaux: list[Path] = []

    def _generer_graines(self) -> list[int]:
        """Produit une séquence reproductible de graines."""
        if self.cfg.n_graines < 1:
            raise ValueError("n_graines doit être supérieur ou égal à 1.")

        generateur = np.random.default_rng(self.cfg.seed)

        valeurs = generateur.integers(
            0,
            np.iinfo(np.int32).max,
            size=self.cfg.n_graines,
        )

        return [int(valeur) for valeur in valeurs]

    def _enregistrer_resultat(
        self,
        resultat: dict[str, Any],
        mode: str,
        alpha: float,
        gain: float,
        seed: int,
    ) -> None:
        """Conserve les métriques et les références de traçabilité."""
        if not isinstance(resultat, dict):
            raise TypeError("Le résultat de simulation doit être un dictionnaire.")

        chemin = resultat.get("journal")
        run_id = resultat.get("run_id")

        if chemin is None or run_id is None:
            raise RuntimeError(
                f"CRITIQUE : Identifiant de run ou chemin absent dans le résultat "
                f"(mode={mode}, alpha={alpha}, gain={gain}, seed={seed})."
            )

        cles_metriques = (
            "dose_reelle",
            "F_min",
            "F_final",
            "x1_final",
            "x2_final",
            "distance_stress",
            "distance_finale",
            "amelioration_recuperation",
            "max_residu",
            "max_erreur_couplage",
        )

        entree: dict[str, Any] = {
            "mode": mode,
            "alpha": float(alpha),
            "gain": float(gain),
            "seed": int(seed),
            "amplitude_calibree": resultat.get("amplitude_calibree"),
            "run_id": str(run_id),
            "journal": str(chemin),
        }

        for cle in cles_metriques:
            if cle in resultat:
                entree[cle] = resultat[cle]

        self.historique.append(entree)
        self.journaux.append(Path(chemin))

    def _valider_journaux(self) -> dict[str, Any]:
        """
        Validation bloquante de tous les journaux attendus.

        Un journal absent, corrompu, incomplet ou associé à un
        mauvais run interrompt immédiatement l'orchestration.
        """
        etapes_attendues = self.cfg.n_stress + self.cfg.n_recup
        derniere_etape_attendue = etapes_attendues - 1

        if len(self.journaux) != len(self.historique):
            raise RuntimeError(
                f"CRITIQUE : Incohérence interne — {len(self.journaux)} journaux "
                f"pour {len(self.historique)} simulations enregistrées."
            )

        total_enregistrements = 0

        for index, j_path in enumerate(self.journaux):
            if not j_path.is_file():
                raise RuntimeError(f"CRITIQUE : Journal manquant ! {j_path}")

            try:
                validation = verifier_journal(j_path)
            except (ValueError, OSError, RuntimeError) as erreur:
                raise RuntimeError(
                    f"CRITIQUE : Impossible de valider le journal {j_path} : {erreur}"
                ) from erreur

            if not validation.get("valide", False):
                raise RuntimeError(f"CRITIQUE : Journal corrompu ou invalide ! {j_path}")

            nombre_trouve = validation.get("nombre")
            if nombre_trouve != etapes_attendues:
                raise RuntimeError(
                    f"CRITIQUE : Nombre d'enregistrements incorrect ! {j_path} "
                    f"(Trouvé : {nombre_trouve}, attendu : {etapes_attendues})"
                )

            derniere_trouvee = validation.get("derniere_etape")
            if derniere_trouvee != derniere_etape_attendue:
                raise RuntimeError(
                    f"CRITIQUE : Dernière étape incorrecte ! {j_path} "
                    f"(Trouvée : {derniere_trouvee}, attendue : {derniere_etape_attendue})"
                )

            run_id_trouve = validation.get("run_id")
            run_id_attendu = self.historique[index].get("run_id")

            if run_id_trouve != run_id_attendu:
                raise RuntimeError(
                    f"CRITIQUE : Identifiant run_id incohérent pour {j_path} "
                    f"(Trouvé : {run_id_trouve}, attendu : {run_id_attendu})"
                )

            total_enregistrements += nombre_trouve

        return {
            "valide": True,
            "nombre_journaux": len(self.journaux),
            "nombre_simulations": len(self.historique),
            "nombre_enregistrements": total_enregistrements,
            "etapes_par_simulation": etapes_attendues,
        }

    def executer_plan(self) -> dict[str, Any]:
        """Exécute l'ensemble du plan expérimental."""
        self.dossier.mkdir(parents=True, exist_ok=True)

        # Réinitialisation propre pour garantir l'idempotence
        self.historique.clear()
        self.journaux.clear()

        graines = self._generer_graines()

        for mode in self.MODES:
            for gain in self.cfg.gains:
                for alpha in self.cfg.alphas:
                    for seed in graines:
                        try:
                            resultat = executer(
                                cfg=self.cfg,
                                mode=mode,
                                alpha=alpha,
                                gain=gain,
                                seed=seed,
                                dossier=str(self.dossier),
                            )
                        except Exception as erreur:
                            raise RuntimeError(
                                f"ÉCHEC RUN : mode={mode}, gain={gain}, "
                                f"alpha={alpha}, seed={seed} — {erreur}"
                            ) from erreur

                        self._enregistrer_resultat(
                            resultat=resultat,
                            mode=mode,
                            alpha=alpha,
                            gain=gain,
                            seed=seed,
                        )

        validation = self._valider_journaux()

        return {
            "version": "V50.6",
            "historique": list(self.historique),
            "journaux": [str(path) for path in self.journaux],
            "validation": validation,
        }


def main() -> None:
    """Point d'entrée de l'orchestrateur."""
    orchestrateur = OrchestrateurV50()
    resultat = orchestrateur.executer_plan()

    print("\n=== ORCHESTRATION V50.6 ===")
    print(f"Simulations : {resultat['validation']['nombre_simulations']}")
    print(f"Journaux : {resultat['validation']['nombre_journaux']}")
    print(f"Enregistrements : {resultat['validation']['nombre_enregistrements']}")
    print(f"Validation : {resultat['validation']['valide']}")


if __name__ == "__main__":
    main()
