#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Signature Ed25519 et manifeste d'intégrité — MCC V52.

Utilise la bibliothèque standard et cryptography.
La clé privée ne doit jamais être incluse dans une distribution publique.
"""

from __future__ import annotations

import hashlib
import json

from datetime import datetime, timezone
from pathlib import Path
from dataclasses import dataclass, asdict
from typing import Dict, Any, Optional

from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from cryptography.hazmat.primitives import serialization
from cryptography.exceptions import InvalidSignature


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()

    with open(path, "rb") as file:
        for chunk in iter(lambda: file.read(65536), b""):
            h.update(chunk)

    return h.hexdigest()


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _valider_texte(value: str, nom: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{nom} obligatoire")


def _valider_entier(value: int, nom: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{nom} doit être un entier")

    if value < 0:
        raise ValueError(f"{nom} doit être positif ou nul")


@dataclass
class KeyPair:
    private_key: Optional[Ed25519PrivateKey]
    public_key: Ed25519PublicKey

    def __post_init__(self):
        if self.private_key is not None:
            if not isinstance(self.private_key, Ed25519PrivateKey):
                raise TypeError("Clé privée Ed25519 invalide")

            if not isinstance(self.public_key, Ed25519PublicKey):
                raise TypeError("Clé publique Ed25519 invalide")

            private_public = self.private_key.public_key()

            private_bytes = private_public.public_bytes(
                encoding=serialization.Encoding.Raw,
                format=serialization.PublicFormat.Raw,
            )

            public_bytes = self.public_key.public_bytes(
                encoding=serialization.Encoding.Raw,
                format=serialization.PublicFormat.Raw,
            )

            if private_bytes != public_bytes:
                raise ValueError(
                    "Les clés privée et publique ne correspondent pas"
                )

        elif not isinstance(self.public_key, Ed25519PublicKey):
            raise TypeError("Clé publique Ed25519 invalide")

    @classmethod
    def generate(cls) -> "KeyPair":
        private = Ed25519PrivateKey.generate()

        return cls(
            private_key=private,
            public_key=private.public_key(),
        )

    @classmethod
    def load(
        cls,
        private_path: Optional[str | Path] = None,
        public_path: Optional[str | Path] = None,
        password: Optional[bytes] = None,
    ) -> "KeyPair":

        private = None
        public = None

        if private_path is not None:
            path = Path(private_path)

            if path.is_file():
                loaded = serialization.load_pem_private_key(
                    path.read_bytes(),
                    password=password,
                )

                if not isinstance(loaded, Ed25519PrivateKey):
                    raise TypeError(
                        "La clé privée chargée n'est pas Ed25519"
                    )

                private = loaded

        if public_path is not None:
            path = Path(public_path)

            if path.is_file():
                loaded = serialization.load_pem_public_key(
                    path.read_bytes()
                )

                if not isinstance(loaded, Ed25519PublicKey):
                    raise TypeError(
                        "La clé publique chargée n'est pas Ed25519"
                    )

                public = loaded

        if public is None and private is not None:
            public = private.public_key()

        if public is None:
            raise ValueError(
                "Impossible de charger une clé publique"
            )

        return cls(
            private_key=private,
            public_key=public,
        )

    def save(
        self,
        private_path: Optional[str | Path] = None,
        public_path: Optional[str | Path] = None,
        password: Optional[bytes] = None,
    ) -> None:

        if private_path is not None:
            if self.private_key is None:
                raise RuntimeError(
                    "Clé privée absente — sauvegarde impossible"
                )

            if not isinstance(password, bytes) or not password:
                raise ValueError(
                    "Un mot de passe non vide est obligatoire "
                    "pour sauvegarder la clé privée"
                )

            path = Path(private_path)
            path.parent.mkdir(parents=True, exist_ok=True)

            pem = self.private_key.private_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PrivateFormat.PKCS8,
                encryption_algorithm=serialization.BestAvailableEncryption(
                    password
                ),
            )

            path.write_bytes(pem)

        if public_path is not None:
            path = Path(public_path)
            path.parent.mkdir(parents=True, exist_ok=True)

            pem = self.public_key.public_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PublicFormat.SubjectPublicKeyInfo,
            )

            path.write_bytes(pem)

    def sign(self, data: bytes) -> bytes:
        if self.private_key is None:
            raise RuntimeError(
                "Clé privée absente — impossible de signer"
            )

        if not isinstance(data, bytes):
            raise TypeError("Les données à signer doivent être des bytes")

        return self.private_key.sign(data)

    def verify(self, data: bytes, signature: bytes) -> bool:
        if not isinstance(data, bytes):
            raise TypeError("Les données à vérifier doivent être des bytes")

        if not isinstance(signature, bytes):
            raise TypeError("La signature doit être en bytes")

        try:
            self.public_key.verify(signature, data)
            return True

        except InvalidSignature:
            return False


@dataclass
class Manifest:
    """Manifeste d'intégrité d'un ou plusieurs journaux."""

    name: str
    version: str
    created_at: str
    journals: Dict[str, Dict[str, Any]]
    engine_version: str = "52.0.0"
    protocol_steps: int = 20

    def __post_init__(self):
        _valider_texte(self.name, 'name')
        _valider_texte(self.version, 'version')
        _valider_texte(self.created_at, 'created_at')
        _valider_texte(self.engine_version, 'engine_version')

        _valider_entier(
            self.protocol_steps,
            'protocol_steps',
        )

        if not isinstance(self.journals, dict):
            raise ValueError("journals doit être un dictionnaire")

        for label, info in self.journals.items():
            _valider_texte(label, 'journal label')

            if not isinstance(info, dict):
                raise ValueError("Métadonnées de journal invalides")

            if set(info) != {'sha256', 'lines', 'path'}:
                raise ValueError(
                    f"Champs de manifeste invalides pour {label}"
                )

            digest = info['sha256']

            if not isinstance(digest, str) or len(digest) != 64:
                raise ValueError("Empreinte SHA-256 invalide")

            try:
                int(digest, 16)
            except ValueError as erreur:
                raise ValueError(
                    "Empreinte SHA-256 invalide"
                ) from erreur

            _valider_entier(info['lines'], 'lines')
            _valider_texte(info['path'], 'path')

    def to_bytes(self) -> bytes:
        """Sérialisation canonique pour signature."""
        payload = {
            "name": self.name,
            "version": self.version,
            "created_at": self.created_at,
            "journals": self.journals,
            "engine_version": self.engine_version,
            "protocol_steps": self.protocol_steps,
        }

        return json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Manifest":
        if not isinstance(data, dict):
            raise ValueError("Structure de manifeste invalide")

        return cls(**data)

    def save(self, path: str | Path) -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)

        target.write_text(
            json.dumps(
                self.to_dict(),
                indent=2,
                ensure_ascii=False,
                allow_nan=False,
            ),
            encoding="utf-8",
        )

    @classmethod
    def load(cls, path: str | Path) -> "Manifest":
        data = json.loads(
            Path(path).read_text(encoding="utf-8")
        )

        return cls.from_dict(data)


def create_manifest(
    name: str,
    journals: Dict[str, Path],
    version: str = "1.0",
    protocol_steps: int = 20,
) -> Manifest:
    """Crée un manifeste à partir de journaux existants."""

    _valider_texte(name, 'name')
    _valider_texte(version, 'version')
    _valider_entier(protocol_steps, 'protocol_steps')

    if not isinstance(journals, dict):
        raise TypeError("journals doit être un dictionnaire")

    journal_info = {}

    for label, path in journals.items():
        _valider_texte(label, 'journal label')

        path = Path(path)

        if not path.is_file():
            raise FileNotFoundError(
                f"Journal introuvable : {path}"
            )

        content = path.read_bytes()

        journal_info[label] = {
            "sha256": _sha256_bytes(content),
            "lines": content.count(b"\n"),
            "path": path.name,
        }

    return Manifest(
        name=name,
        version=version,
        created_at=datetime.now(timezone.utc).isoformat(),
        journals=journal_info,
        protocol_steps=protocol_steps,
    )


def sign_manifest(
    manifest: Manifest,
    keypair: KeyPair,
) -> bytes:
    """Signe le manifeste et retourne la signature brute."""

    if not isinstance(manifest, Manifest):
        raise TypeError("manifest doit être un Manifest")

    if not isinstance(keypair, KeyPair):
        raise TypeError("keypair doit être un KeyPair")

    return keypair.sign(manifest.to_bytes())


def verify_manifest(
    manifest: Manifest,
    signature: bytes,
    keypair: KeyPair,
) -> bool:
    """Vérifie la signature du manifeste."""

    if not isinstance(manifest, Manifest):
        raise TypeError("manifest doit être un Manifest")

    if not isinstance(keypair, KeyPair):
        raise TypeError("keypair doit être un KeyPair")

    return keypair.verify(
        manifest.to_bytes(),
        signature,
    )


def save_signature(
    signature: bytes,
    path: str | Path,
) -> None:
    if not isinstance(signature, bytes):
        raise TypeError("signature doit être en bytes")

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(signature)


def load_signature(path: str | Path) -> bytes:
    signature = Path(path).read_bytes()

    if len(signature) != 64:
        raise ValueError("Longueur de signature Ed25519 invalide")

    return signature
