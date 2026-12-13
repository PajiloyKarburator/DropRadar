from dropradar.schema import ACCOUNT_COLUMNS, TX_COLUMNS


def test_schema(small_world):
    tx, acc = small_world
    assert list(tx.columns) == TX_COLUMNS
    assert list(acc.columns) == ACCOUNT_COLUMNS
    assert tx["tx_id"].is_unique
    assert tx["timestamp"].is_monotonic_increasing


def test_schemes_present(small_world):
    tx, acc = small_world
    assert acc["is_drop"].sum() >= 20
    assert tx["is_laundering"].sum() > 0
    # у каждого дропа есть мошеннические операции
    lau = tx[tx["is_laundering"] == 1]
    involved = set(lau["from_account"]) | set(lau["to_account"])
    drops = set(acc.loc[acc["is_drop"], "account_id"])
    assert drops <= involved
    # все счета из транзакций есть в таблице счетов
    ids = set(acc["account_id"])
    assert set(tx["from_account"]) <= ids and set(tx["to_account"]) <= ids


def test_deterministic():
    from dropradar.generator import GenParams, generate

    p = GenParams(seed=5, n_clients=200, n_merchants=30, n_employers=5, days=20, drop_share=0.05)
    a, _ = generate(p, verbose=False)
    b, _ = generate(p, verbose=False)
    assert a.equals(b)
