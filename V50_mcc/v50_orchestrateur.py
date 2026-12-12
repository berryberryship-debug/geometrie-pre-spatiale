# VALIDATION STRICTE (BLOQUANTE)

for journal_attendu in journaux_attendus:

    j_path = Path(journal_attendu)

    if not j_path.is_file():
        raise RuntimeError(
            f"CRITIQUE : Journal manquant ! {j_path}"
        )

    try:
        validation = verifier_journal(j_path)
    except (ValueError, OSError, json.JSONDecodeError) as erreur:
        raise RuntimeError(
            f"CRITIQUE : Journal corrompu ou illisible ! "
            f"{j_path} — {erreur}"
        ) from erreur

    if not validation['valide']:
        raise RuntimeError(
            f"CRITIQUE : Journal invalide ! {j_path}"
        )

    etapes_attendues = (
        self.cfg_base.n_stress
        + self.cfg_base.n_recup
    )

    if validation['nombre'] != etapes_attendues:
        raise RuntimeError(
            f"CRITIQUE : Nombre d'enregistrements incorrect ! "
            f"{j_path} "
            f"(Trouvé : {validation['nombre']}, "
            f"attendu : {etapes_attendues})"
        )

    derniere_etape_attendue = etapes_attendues - 1

    if validation['derniere_etape'] != derniere_etape_attendue:
        raise RuntimeError(
            f"CRITIQUE : Dernière étape incorrecte ! "
            f"{j_path} "
            f"(Trouvé : {validation['derniere_etape']}, "
            f"attendu : {derniere_etape_attendue})"
        )

return historique
