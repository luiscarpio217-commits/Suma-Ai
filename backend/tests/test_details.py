from decimal import Decimal
from uuid import uuid4


def test_month_details_match_cash_available(client):
    cats = {c["code"]: c["id"] for c in client.get("/api/categories").json()}
    for kind, amount, tax, day in [
        ("money_in", "27.25", "2.25", "2026-02-28"),
        ("money_out", "4.99", "0", "2026-02-01"),
        ("money_out", "10", "0", "2026-03-01"),
        ("money_out", "44", "0", "2026-02-04"),
    ]:
        result = client.post(
            "/api/transactions",
            json=dict(
                submission_id=str(uuid4()),
                kind=kind,
                txn_date=day,
                amount=amount,
                sales_tax=tax,
                category_account_id=cats["4000" if kind == "money_in" else "5009"],
                is_business=True,
            ),
        )
        assert result.status_code == 200
    assert (
        client.post(f"/api/transactions/{result.json()['id']}/void").status_code == 200
    )
    url = "/api/dashboard/details?year=2026&month=2"
    data = client.get(url).json()
    assert [Decimal(row["contribution"]) for row in data] == [
        Decimal("25"),
        Decimal("-4.99"),
    ]
    assert sum(Decimal(row["contribution"]) for row in data) == Decimal(
        str(client.get("/api/dashboard?year=2026&month=2").json()["net"])
    )
    assert client.get(url.replace("month=2", "month=13")).status_code == 422
