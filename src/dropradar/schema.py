"""Единая схема транзакций и счетов (совместима с IBM AML)."""

TX_COLUMNS = [
    "tx_id",
    "timestamp",
    "from_account",
    "to_account",
    "amount",
    "currency",
    "channel",
    "from_bank",
    "to_bank",
    "is_laundering",
    "pattern",
]

# kind: client — клиент нашего банка (его мы и оцениваем),
#       merchant — магазин/ЖКХ, employer — работодатель, external — счёт в другом банке.
ACCOUNT_COLUMNS = [
    "account_id",
    "kind",
    "name",
    "bank",
    "opened",
    "segment",
    "is_drop",
    "network_id",
    "role",
]
