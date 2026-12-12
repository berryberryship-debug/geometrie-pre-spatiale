
import numpy as np
import pytest


def build_curie_weiss(n, beta, h=0.0):
    """
    Construit la matrice de transition tridiagonale
    de la chaîne de Curie-Weiss.

    N = n + 1 états, de k = 0 à n.
    """
    if n < 1:
        raise ValueError("n doit être supérieur ou égal à 1.")

    N = n + 1
    W = np.zeros((N, N), dtype=float)

    for k in range(N):

        # Transition k -> k+1
        if k < n:
            f_up = (2 * k - n + 1) / n + h
            p_up = ((n - k) / n) * (
                1 / (1 + np.exp(-2 * beta * f_up))
            )
            W[k + 1, k] = p_up

        # Transition k -> k-1
        if k > 0:
            f_down = (2 * k - n - 1) / n + h
            p_down = (k / n) * (
                1 - 1 / (1 + np.exp(-2 * beta * f_down))
            )
            W[k - 1, k] = p_down

        # Probabilité de rester dans le même état
        W[k, k] = 1.0 - np.sum(W[:, k])

    return W


def transformation_diagonale(W, alpha):
    """
    Applique W_alpha = S W S^-1.

    La similitude conserve les valeurs propres,
    mais pas nécessairement la colonne-stochasticité.
    """
    N = W.shape[0]
    perturbation = np.linspace(-1, 1, N)

    diagonale = 1 + alpha * perturbation

    if np.any(diagonale <= 0):
        raise ValueError("La matrice S doit être inversible.")

    S = np.diag(diagonale)
    S_inv = np.diag(1.0 / diagonale)

    return S @ W @ S_inv


@pytest.mark.parametrize("N", [32, 64])
def test_isospectrality(N):
    """
    Vérifie que la similitude diagonale conserve
    le spectre de la matrice de Curie-Weiss.
    """
    beta = 1.0
    W0 = build_curie_weiss(N - 1, beta)

    valeurs_propres_initiales = np.linalg.eigvals(W0)

    assert np.allclose(
        W0.sum(axis=0),
        1.0,
        atol=1e-12
    ), "La matrice initiale doit être colonne-stochastique."

    assert np.min(W0) >= -1e-12

    for alpha in np.linspace(0, 0.1, 5):

        W_alpha = transformation_diagonale(W0, alpha)

        valeurs_propres = np.linalg.eigvals(W_alpha)

        # Les spectres doivent être réels numériquement.
        assert np.max(np.abs(valeurs_propres.imag)) < 1e-10

        # Comparaison des valeurs propres triées.
        spectre_initial = np.sort(valeurs_propres_initiales.real)
        spectre_perturbe = np.sort(valeurs_propres.real)

        assert np.allclose(
            spectre_initial,
            spectre_perturbe,
            rtol=1e-9,
            atol=1e-10
        ), f"Le spectre a changé pour alpha={alpha}."

        # La transformation conserve la positivité.
        assert np.min(W_alpha) >= -1e-12, (
            f"Positivité perdue pour alpha={alpha}."
        )


@pytest.mark.parametrize("N", [32, 64])
def test_similitude_diagonale_et_conservation_masse(N):
    """
    Vérifie que la similitude diagonale non triviale
    ne conserve pas nécessairement la colonne-stochasticité.
    """
    W0 = build_curie_weiss(N - 1, beta=1.0)

    # La matrice initiale conserve la masse.
    assert np.allclose(
        W0.sum(axis=0),
        1.0,
        atol=1e-12
    )

    # alpha = 0 : transformation identité.
    W_identite = transformation_diagonale(W0, 0.0)

    assert np.allclose(
        W_identite.sum(axis=0),
        1.0,
        atol=1e-12
    )

    # alpha > 0 : la conservation de la masse
    # n'est généralement plus garantie.
    for alpha in [0.025, 0.05, 0.075, 0.1]:

        W_alpha = transformation_diagonale(W0, alpha)

        ecart_masse = np.max(
            np.abs(W_alpha.sum(axis=0) - 1.0)
        )

        assert ecart_masse > 1e-8, (
            f"La transformation alpha={alpha} "
            "devrait ici révéler une perte de colonne-stochasticité."
        )


def demo_isospectrality(N, alpha_max=0.1, steps=5):
    """
    Démonstration descriptive Curie-Weiss.
    Cette fonction est distincte des tests pytest.
    """
    beta = 1.0
    W0 = build_curie_weiss(N - 1, beta)

    print(
        f"--- Démonstration Curie-Weiss "
        f"(N={N}, beta={beta}) ---"
    )

    for alpha in np.linspace(0, alpha_max, steps):

        W_alpha = transformation_diagonale(W0, alpha)

        min_val = np.min(W_alpha)
        is_positive = min_val >= -1e-12

        col_sums = np.sum(W_alpha, axis=0)
        is_stochastic = np.allclose(
            col_sums,
            1.0,
            atol=1e-8
        )

        eigvals, eigvecs = np.linalg.eig(W_alpha)

        eigvals_sorted = np.sort(np.abs(eigvals))[::-1]
        gap = 1.0 - eigvals_sorted[1]

        idx = np.argmin(np.abs(eigvals - 1.0))
        pi = np.real(eigvecs[:, idx])

        if np.sum(pi) < 0:
            pi = -pi

        pi = pi / np.sum(pi)

        print(
            f"Alpha={alpha:.3f} | "
            f"Positivité={is_positive} | "
            f"Minimum={min_val:.6f}"
        )

        print(
            f"  Colonne-stochastique={is_stochastic} | "
            f"Gap spectral={gap:.8f} | "
            f"Vecteur propre normalisé max={np.max(pi):.6f}"
        )

        if not is_stochastic:
            print(
                "  Observation : le spectre est conservé, "
                "mais la masse relationnelle ne l'est plus."
            )

    print("-" * 60)


if __name__ == "__main__":
    demo_isospectrality(N=32)
    demo_isospectrality(N=64)
