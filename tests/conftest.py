import pytest

from dropradar.generator import GenParams, generate


@pytest.fixture(scope="session")
def small_world():
    """Маленький мир для быстрых тестов."""
    p = GenParams(seed=1, n_clients=600, n_merchants=40, n_employers=10, days=40, drop_share=0.04)
    return generate(p, verbose=False)
