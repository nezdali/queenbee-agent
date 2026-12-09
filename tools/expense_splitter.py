"""Equal expense sharing with exact-cent settlements and balance equations."""

import json
import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

TRIGGERS = ("split", "expenses", "splitbill", "расходы", "скидываемся")
HELP = (
    "Разделить расходы поровну:\n"
    "split Person 1=315; Person 2=50; Person 3=0; "
    "Person 4=0; Person 5=0; Person 6=0\n"
    "Можно указать каждого с новой строки или передать JSON-объект. "
    "Суммы в EUR; укажите всех участников, включая заплативших 0."
)


def _unique_pairs(pairs):
    expenses = {}
    for name, amount in pairs:
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 100:
            raise ValueError("Имя должно содержать от 1 до 100 символов")
        name = name.strip()
        if any(character in name for character in "\r\n\t"):
            raise ValueError("Имя должно быть в одной строке")
        if name.casefold() in {existing.casefold() for existing in expenses}:
            raise ValueError(f"Участник указан повторно: {name}")
        expenses[name] = amount
    return expenses


def parse_expenses(text: str) -> dict:
    text = text.strip()
    parts = text.split(maxsplit=1)
    if parts and parts[0].lower().lstrip("/") in TRIGGERS:
        text = parts[1] if len(parts) == 2 else ""
    if text.startswith("{"):
        try:
            return json.loads(text, parse_float=Decimal, object_pairs_hook=_unique_pairs)
        except (json.JSONDecodeError, InvalidOperation) as exc:
            raise ValueError("Некорректный JSON") from exc
    pairs = []
    for entry in re.split(r"[;\n]+", text):
        if not entry.strip():
            continue
        match = re.fullmatch(r"\s*([^=:]+?)\s*[=:]\s*(\S+)\s*", entry)
        if not match:
            raise ValueError("Формат: Имя=сумма; Другой участник=сумма")
        pairs.append((match[1], match[2].replace(",", ".")))
    return _unique_pairs(pairs)


def split_expenses(expenses: dict) -> dict:
    if not expenses:
        raise ValueError("Нет участников")
    if len(expenses) > 100:
        raise ValueError("Максимум 100 участников")
    expenses = _unique_pairs(expenses.items())
    paid_cents = {}
    for name, amount in expenses.items():
        try:
            if isinstance(amount, bool):
                raise ValueError
            value = Decimal(str(amount))
            if not value.is_finite() or value < 0 or value > Decimal("1000000000000"):
                raise ValueError
            paid_cents[name] = int(
                value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) * 100
            )
        except (InvalidOperation, ValueError, TypeError) as exc:
            raise ValueError(f"Некорректная неотрицательная сумма: {name}") from exc
    total_cents = sum(paid_cents.values())
    base, remainder = divmod(total_cents, len(paid_cents))
    shares = {name: base + (index < remainder) for index, name in enumerate(paid_cents)}
    balances = {name: paid - shares[name] for name, paid in paid_cents.items()}
    debtors = [[name, -balance] for name, balance in balances.items() if balance < 0]
    creditors = [[name, balance] for name, balance in balances.items() if balance > 0]
    transfers = []
    for debtor in debtors:
        for creditor in creditors:
            amount = min(debtor[1], creditor[1])
            if amount:
                transfers.append((debtor[0], creditor[0], amount))
                debtor[1] -= amount
                creditor[1] -= amount
            if not debtor[1]:
                break
    return {
        "total_cents": total_cents,
        "paid_cents": paid_cents,
        "shares_cents": shares,
        "balances_cents": balances,
        "transfers": transfers,
    }


def _money(cents: int) -> str:
    return f"{cents // 100}.{cents % 100:02d}"


def format_result(result: dict) -> str:
    lines = [f"Всего: {_money(result['total_cents'])} EUR", "", "Доли участников (EUR):"]
    for name, share in result["shares_cents"].items():
        lines.append(f"{name}: {_money(share)} (оплатил {_money(result['paid_cents'][name])})")
    lines.extend(["", "Переводы (EUR):"])
    for index, (debtor, creditor, amount) in enumerate(result["transfers"], 1):
        lines.append(f"x{index}: {debtor} -> {creditor}: {_money(amount)}")
    if not result["transfers"]:
        lines.append("Переводы не нужны: все рассчитались.")
    lines.extend([
        "", "Система уравнений (EUR):",
        "Оплачено + отправлено - получено = доля участника.",
    ])
    for name, paid in result["paid_cents"].items():
        terms = [_money(paid)]
        for index, (debtor, creditor, _) in enumerate(result["transfers"], 1):
            if name == debtor:
                terms.append(f"+ x{index}")
            if name == creditor:
                terms.append(f"- x{index}")
        lines.append(f"{name}: {' '.join(terms)} = {_money(result['shares_cents'][name])}")
    if result["transfers"]:
        lines.append("Все x >= 0; значения x указаны в переводах выше.")
    base, remainder = divmod(result["total_cents"], len(result["paid_cents"]))
    lines.extend([
        "", "Распределение центов:",
        f"{len(result['paid_cents'])} * {base} + {remainder} = {result['total_cents']} центов.",
        f"Первые {remainder} участников получают долю {base + 1} центов; остальные - {base}."
        if remainder else f"Доля каждого: {base} центов.",
        "Каждая оплаченная сумма округлена до центов (HALF_UP).",
    ])
    return "\n".join(lines)


async def run(context: dict) -> str:
    text = context.get("raw_extra")
    if text is None:
        text = " ".join(context.get("args") or []) or context.get("user_message", "")
    if not text.strip() or text.strip().lower().lstrip("/") in (*TRIGGERS, "help", "?"):
        return HELP
    try:
        return format_result(split_expenses(parse_expenses(text)))
    except ValueError as exc:
        return f"Ошибка: {exc}\n\n{HELP}"
