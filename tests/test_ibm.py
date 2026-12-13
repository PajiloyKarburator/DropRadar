import pandas as pd

from dropradar.ingest.ibm_aml import load_ibm, trim_tail

CSV = """Timestamp,From Bank,Account,To Bank,Account,Amount Received,Receiving Currency,Amount Paid,Payment Currency,Payment Format,Is Laundering
2022/09/01 00:20,010,8000EBD30,010,8000EBD30,3697.34,US Dollar,3697.34,US Dollar,Reinvestment,0
2022/09/01 00:20,3208,8000F4580,001,8000F5340,0.01,US Dollar,0.01,US Dollar,Cheque,0
2022/09/01 00:00,3209,8000F4670,3209,8000F4670,14675.57,US Dollar,14675.57,US Dollar,Reinvestment,0
2022/09/01 00:02,012,8000F5030,012,8000F5030,2806.97,Euro,2806.97,Euro,Reinvestment,0
2022/09/01 00:06,020,80020C5B0,020,80020C5B0,36682.97,US Dollar,36682.97,US Dollar,Wire,1
2022/09/01 01:06,020,80020C5B0,001,8000F5340,1000.0,US Dollar,1000.0,US Dollar,ACH,1
"""

PATTERNS = """BEGIN LAUNDERING ATTEMPT - FAN-OUT:  Max 16-degree Fan-Out
2022/09/01 01:06,020,80020C5B0,001,8000F5340,1000.0,US Dollar,1000.0,US Dollar,ACH,1
END LAUNDERING ATTEMPT - FAN-OUT
"""


def test_load_ibm(tmp_path):
    (tmp_path / "t.csv").write_text(CSV, encoding="utf-8")
    (tmp_path / "p.txt").write_text(PATTERNS, encoding="utf-8")
    tx, acc = load_ibm(tmp_path / "t.csv", tmp_path / "p.txt", verbose=False)
    assert len(tx) == 6
    assert tx["timestamp"].is_monotonic_increasing
    assert abs(tx.loc[tx["channel"] == "Reinvestment", "amount"].max() - 14675.57) < 1e-6
    a = acc.set_index("account_id")
    assert a.at["020_80020C5B0", "is_drop"]
    assert not a.at["3208_8000F4580", "is_drop"]
    assert a.at["001_8000F5340", "network_id"] == 1
    assert (tx["pattern"] == "fan-out").sum() == 1


def test_trim_tail():
    # 5 дней обычных переводов, затем 3 дня одного отмывания — хвост должен быть отрезан
    days = pd.date_range("2022-09-01", periods=8, freq="D")
    rows = []
    for i, d in enumerate(days):
        for h in range(20):
            rows.append((d + pd.Timedelta(hours=h), 0 if i < 5 else 1))
    tx = pd.DataFrame(rows, columns=["timestamp", "is_laundering"])
    out = trim_tail(tx, verbose=False)
    assert out["timestamp"].max() < pd.Timestamp("2022-09-06")
    assert (out["is_laundering"] == 0).all()
