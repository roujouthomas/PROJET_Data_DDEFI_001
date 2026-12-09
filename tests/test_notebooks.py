"""Les notebooks : sans sorties (règle du dépôt), et le notebook complet suit les règles du pipeline."""

from pathlib import Path

import nbformat
import pytest

NOTEBOOKS = sorted((Path(__file__).resolve().parents[1] / "notebooks").glob("*.ipynb"))
COMPLET = Path(__file__).resolve().parents[1] / "notebooks" / "projetDataEnergyForecast_propre.ipynb"


def _code(path: Path) -> str:
    nb = nbformat.read(path, as_version=4)
    return "\n".join(c.source for c in nb.cells if c.cell_type == "code")


@pytest.mark.parametrize("path", NOTEBOOKS, ids=lambda p: p.name)
def test_notebook_valide_et_sans_sorties(path):
    nb = nbformat.read(path, as_version=4)
    nbformat.validate(nb)
    avec_sorties = [i for i, c in enumerate(nb.cells) if c.cell_type == "code" and (c.outputs or c.execution_count)]
    assert not avec_sorties, f"{path.name} : cellules avec sorties {avec_sorties} (Kernel → Restart & Clear Output)"


def test_notebook_complet_passe_par_le_pipeline():
    code = _code(COMPLET)
    assert "from energie.data import" in code and "from energie.split import" in code
    assert "train_test_split" not in code, "la coupe est chronologique et vient de energie.split"
    assert "random_state=42" not in code and 'cfg["seed"]' in code, "la graine est celle de config.yaml"


def test_notebook_complet_ne_lit_pas_le_test():
    code = _code(COMPLET)
    assert 'load_fold("test")' not in code and "test.csv" not in code, "le pli de test est réservé à make compare"
