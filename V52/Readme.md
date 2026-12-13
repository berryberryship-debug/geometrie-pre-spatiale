## MCC — Moteur de Cohérence Contextuelle (Version 52)

Version 52 — Architecture modulaire de simulation et d'audit d'intégrité.

Ce package contient un moteur déterministe de simulation d'états dynamiques (charge, régulation, contexte et stress).

Il comprend également un dispositif de traçabilité reposant sur :

- le hachage SHA-256 des enregistrements ;
- le chaînage cryptographique des journaux ;
- les manifestes d'intégrité ;
- les signatures numériques Ed25519.

Le système permet de détecter les altérations des journaux et de vérifier la correspondance entre les fichiers archivés et leur manifeste signé.

La vérification de l'authenticité dépend de la confiance accordée à la clé publique utilisée. La détection d'une suppression ou d'une troncature nécessite des contrôles complémentaires.

---

Installation

Le projet nécessite Python 3.10 ou une version ultérieure ainsi que la bibliothèque "cryptography".

pip install -r requirements.txt
