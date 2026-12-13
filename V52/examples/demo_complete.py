#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Démonstration complète du MCC v52.

Génère une exécution isolée, produit les journaux,
crée et signe le manifeste, puis vérifie l'intégrité
et la détection d'une falsification.
"""

from __future__ import annotations

import getpass
import json
import sys
import uuid
from pathlib import Path


# Ajoute le package V52 au chemin Python.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mcc import (
    MCCEngine,
    JournalMCC,
    KeyPair,
    create_manifest,
    sign_manifest,
    verify_manifest,
    save_signature,
    verify_journal,
    full_audit,
)


def demander_mot_de_passe() -> bytes:
    """Demande et confirme le mot de passe de la clé privée."""
    mot_de_passe = getpass.getpass(
        "Mot de passe de protection de la clé privée : "
    )
    confirmation = getpass.getpass(
        "Confirmer le mot de passe : "
    )

    if not mot_de_passe:
        raise ValueError("Le mot de passe ne peut pas être vide.")

    if mot_de_passe != confirmation:
        raise ValueError("Les mots de passe ne correspondent pas.")

    return mot_de_passe.encode("utf-8")


def creer_journal_falsifie(
    source: Path,
    destination: Path,
) -> None:
    """Modifie une donnée sans recalculer son empreinte."""
    lignes = source.read_text(encoding="utf-8").splitlines()

    if len(lignes) < 6:
        raise RuntimeError(
            "Journal trop court pour effectuer le test de falsification."
        )

    entree = json.loads(lignes[5])

    if not isinstance(entree, dict):
        raise RuntimeError(
            "L'entrée sélectionnée n'est pas un objet JSON."
        )

    if "M_c" not in entree:
        raise RuntimeError(
            "Le champ M_c est absent de l'entrée sélectionnée."
        )

    # Modification volontaire : le hash existant est conservé.
    entree["M_c"] = 999.0

    lignes[5] = json.dumps(
        entree,
        ensure_ascii=False,
    )

    destination.write_text(
        "\n".join(lignes) + "\n",
        encoding="utf-8",
    )


def main() -> int:
    print("=" * 70)
    print("  MCC v52 — Démonstration complète")
    print("=" * 70)

    # Répertoire indépendant pour chaque exécution.
    out = (
        Path("demo_output")
        / f"run_{uuid.uuid4().hex[:12]}"
    )
    out.mkdir(parents=True, exist_ok=False)

    print(f"\nRépertoire de cette exécution : {out}")

    # 1. Génération des clés.
    print("\n[1] Génération des clés Ed25519...")

    password = demander_mot_de_passe()
    keypair = KeyPair.generate()

    private_path = out / "private_key.pem"
    public_path = out / "public_key.pem"

    keypair.save(
        private_path=private_path,
        public_path=public_path,
        password=password,
    )

    del password

    print("    Clés sauvegardées.")
    print("    La clé privée est protégée par mot de passe.")

    # 2. Simulation.
    print("\n[2] Simulation du moteur MCC (20 pas)...")

    engine = MCCEngine()
    history = engine.run(n_steps=20)

    if len(history) != 20:
        raise RuntimeError(
            f"Nombre d'états incorrect : {len(history)} au lieu de 20."
        )

    print(f"    États générés : {len(history)}")
    print(
        f"    État final : "
        f"C={history[-1].C:.4f} "
        f"sigma={history[-1].sigma:.4f}"
    )

    # 3. Journaux.
    print("\n[3] Écriture des journaux...")

    path_avec = out / "journal_avec_memoire.jsonl"
    path_sans = out / "journal_sans_memoire.jsonl"

    with JournalMCC(path_avec, with_memory=True) as journal:
        for state in history:
            journal.log(state.to_dict())

    with JournalMCC(path_sans, with_memory=False) as journal:
        for state in history:
            journal.log(state.to_dict())

    print(f"    {path_avec.name}")
    print(f"    {path_sans.name}")

    # 4. Manifeste et signature.
    print("\n[4] Création et signature du manifeste...")

    manifest = create_manifest(
        name="MCC_V52_DEMO",
        journals={
            "avec_memoire": path_avec,
            "sans_memoire": path_sans,
        },
        protocol_steps=20,
    )

    manifest_path = out / "manifest.json"
    signature_path = out / "manifest.sig"

    manifest.save(manifest_path)

    signature = sign_manifest(manifest, keypair)
    save_signature(signature, signature_path)

    print("    Manifeste créé.")
    print("    Signature Ed25519 enregistrée.")

    # 5. Vérification nominale.
    print("\n[5] Vérification nominale...")

    ok_avec, err_avec = verify_journal(
        path_avec,
        with_memory=True,
        expected_lines=20,
    )

    ok_sans, err_sans = verify_journal(
        path_sans,
        with_memory=False,
        expected_lines=20,
    )

    sig_ok = verify_manifest(
        manifest,
        signature,
        keypair,
    )

    print(
        f"    Journal avec mémoire : "
        f"{'OK' if ok_avec else 'ÉCHEC'}"
    )
    print(
        f"    Journal sans mémoire : "
        f"{'OK' if ok_sans else 'ÉCHEC'}"
    )
    print(
        f"    Signature Ed25519    : "
        f"{'OK' if sig_ok else 'ÉCHEC'}"
    )

    if err_avec:
        for erreur in err_avec:
            print(f"      - {erreur}")

    if err_sans:
        for erreur in err_sans:
            print(f"      - {erreur}")

    # 6. Test de falsification.
    print("\n[6] Test de détection de falsification...")

    path_falsifie = out / "journal_falsifie.jsonl"

    creer_journal_falsifie(
        path_avec,
        path_falsifie,
    )

    ok_f, err_f = verify_journal(
        path_falsifie,
        with_memory=True,
        expected_lines=20,
    )

    falsification_detectee = not ok_f

    print(
        f"    Falsification détectée : "
        f"{'OUI' if falsification_detectee else 'NON'}"
    )

    for erreur in err_f:
        print(f"      - {erreur}")

    # 7. Audit complet.
    print("\n[7] Audit complet...")

    report = full_audit(
        journal_paths={
            "avec_memoire": path_avec,
            "sans_memoire": path_sans,
        },
        manifest_path=manifest_path,
        signature_path=signature_path,
        public_key_path=public_path,
        expected_lines=20,
    )

    print(report.summary())

    print("\n" + "=" * 70)
    print("  Fin de la démonstration MCC v52")
    print(f"  Résultats : {out}")
    print("  La clé privée ne doit jamais être publiée.")
    print("=" * 70)

    # Échec global si une vérification nominale échoue.
    if not ok_avec or not ok_sans or not sig_ok:
        print("\nÉCHEC : une vérification nominale a échoué.")
        return 1

    if not falsification_detectee:
        print("\nÉCHEC : la falsification n'a pas été détectée.")
        return 1

    if not report.success:
        print("\nÉCHEC : l'audit complet n'est pas valide.")
        return 1

    print("\nSUCCÈS : tous les contrôles ont été satisfaits.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
