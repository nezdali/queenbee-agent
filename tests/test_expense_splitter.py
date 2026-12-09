import asyncio

import pytest

from tools.expense_splitter import parse_expenses, run, split_expenses


@pytest.mark.parametrize("expenses", [
    {"A": "0.005", "B": "0.005", "C": 0},
    {"A": 10, "B": 20, "C": 30, "D": 0},
    {"A": "0.01", "B": 0, "C": 0},
])
def test_settlements_conserve_exact_cents(expenses):
    result = split_expenses(expenses)
    assert sum(result["paid_cents"].values()) == result["total_cents"]
    assert sum(result["shares_cents"].values()) == result["total_cents"]
    final_paid = result["paid_cents"].copy()
    for debtor, creditor, amount in result["transfers"]:
        final_paid[debtor] += amount
        final_paid[creditor] -= amount
    assert final_paid == result["shares_cents"]


@pytest.mark.parametrize("text", ["A=1; a=2", '{"A":1,"A":2}', "Alice paid 10"])
def test_rejects_bad_or_duplicate_input(text):
    with pytest.raises(ValueError):
        parse_expenses(text)


@pytest.mark.parametrize("amount", [-1, "NaN", "Infinity", True, None, "1e1000"])
def test_rejects_invalid_amounts(amount):
    with pytest.raises(ValueError):
        split_expenses({"A": amount})


def test_raw_message_is_used_for_settlements():
    result = asyncio.run(run({"raw_extra": "Alice=10; Bob=0", "args": ["ignored"]}))
    assert "Bob -> Alice: 5.00" in result
