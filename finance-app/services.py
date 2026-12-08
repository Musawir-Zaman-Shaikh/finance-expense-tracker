import csv
import io
from datetime import datetime
import auth
import repository
from database import DB_NAME


def _authorize(token: str) -> int:
    """Validates the JWT token and returns the authenticated user's ID."""
    payload = auth.verify_jwt_token(token)
    return int(payload["user_id"])


def _validate_date(date_str: str) -> str:
    try:
        datetime.strptime(date_str, "%Y-%m-%d")
        return date_str
    except (ValueError, TypeError):
        raise ValueError("Date must be in YYYY-MM-DD format.")


# --- CATEGORY SERVICES (FR-04) ---
def list_user_categories(token: str, db_name: str = DB_NAME) -> list[dict]:
    user_id = _authorize(token)
    return repository.get_categories(user_id, db_name)


def create_user_category(token: str, name: str, cat_type: str, db_name: str = DB_NAME) -> int:
    user_id = _authorize(token)
    clean_name = (name or "").strip()
    if not clean_name:
        raise ValueError("Category name cannot be empty.")
    if cat_type not in ("income", "expense"):
        raise ValueError("Category type must be 'income' or 'expense'.")
    return repository.add_category(user_id, clean_name, cat_type, db_name)


# --- TRANSACTION SERVICES (FR-03, NFR-04, NFR-08) ---
def create_user_transaction(
    token: str,
    category_id: int,
    tx_type: str,
    amount: float,
    date_str: str,
    description: str = "",
    db_name: str = DB_NAME,
) -> int:
    user_id = _authorize(token)

    if tx_type not in ("income", "expense"):
        raise ValueError("Transaction type must be 'income' or 'expense'.")
    if amount is None or float(amount) <= 0:
        raise ValueError("Transaction amount must be greater than zero.")
    _validate_date(date_str)

    # Verify category belongs to this user AND matches transaction type (FR-04)
    category = repository.get_category_by_id(user_id, category_id, db_name)
    if not category:
        raise ValueError("Invalid category or unauthorized category reference.")
    if category["type"] != tx_type:
        raise ValueError(f"Category '{category['name']}' is for {category['type']}, not {tx_type}.")

    return repository.add_transaction(
        user_id, category_id, tx_type, float(amount), date_str, (description or "").strip(), db_name
    )


def list_user_transactions(
    token: str,
    start_date: str | None = None,
    end_date: str | None = None,
    db_name: str = DB_NAME,
) -> list[dict]:
    user_id = _authorize(token)
    if start_date:
        _validate_date(start_date)
    if end_date:
        _validate_date(end_date)
    return repository.get_transactions(user_id, start_date, end_date, db_name)


def edit_user_transaction(
    token: str,
    tx_id: int,
    category_id: int,
    tx_type: str,
    amount: float,
    date_str: str,
    description: str = "",
    db_name: str = DB_NAME,
) -> bool:
    user_id = _authorize(token)
    if amount is None or float(amount) <= 0:
        raise ValueError("Transaction amount must be greater than zero.")
    _validate_date(date_str)

    category = repository.get_category_by_id(user_id, category_id, db_name)
    if not category or category["type"] != tx_type:
        raise ValueError("Invalid category reference for this transaction.")

    updated = repository.update_transaction(
        user_id, tx_id, category_id, tx_type, float(amount), date_str, (description or "").strip(), db_name
    )
    if not updated:
        raise ValueError("Transaction not found or access denied.")
    return True


def remove_user_transaction(token: str, tx_id: int, db_name: str = DB_NAME) -> bool:
    user_id = _authorize(token)
    deleted = repository.delete_transaction(user_id, tx_id, db_name)
    if not deleted:
        raise ValueError("Transaction not found or access denied.")
    return True


# --- BUDGET SERVICES & UTILIZATION (FR-05, FR-07) ---
def save_user_budget(
    token: str,
    category_id: int | None,
    period: str,
    allocated_amount: float,
    savings_target: float = 0.0,
    db_name: str = DB_NAME,
) -> int:
    user_id = _authorize(token)
    if period not in ("weekly", "monthly"):
        raise ValueError("Budget period must be 'weekly' or 'monthly'.")
    if allocated_amount is None or float(allocated_amount) < 0:
        raise ValueError("Allocated budget cannot be negative.")
    if savings_target is None or float(savings_target) < 0:
        raise ValueError("Savings target cannot be negative.")

    if category_id is not None:
        cat = repository.get_category_by_id(user_id, category_id, db_name)
        if not cat or cat["type"] != "expense":
            raise ValueError("Budgets can only be assigned to your own expense categories.")

    return repository.upsert_budget(
        user_id, category_id, period, float(allocated_amount), float(savings_target), db_name
    )


def remove_user_budget(token: str, budget_id: int, db_name: str = DB_NAME) -> bool:
    user_id = _authorize(token)
    deleted = repository.delete_budget(user_id, budget_id, db_name)
    if not deleted:
        raise ValueError("Budget not found or access denied.")
    return True


def get_budget_status(
    token: str,
    start_date: str | None = None,
    end_date: str | None = None,
    db_name: str = DB_NAME,
) -> list[dict]:
    """
    Calculates utilization percentage, remaining budget, and overspending warnings.
    Safely handles zero allocated budget boundary cases (Testing Requirement).
    """
    user_id = _authorize(token)
    budgets = repository.get_budgets(user_id, db_name)
    transactions = repository.get_transactions(user_id, start_date, end_date, db_name)

    expenses = [t for t in transactions if t["type"] == "expense"]
    total_expense = sum(t["amount"] for t in expenses)

    results = []
    for b in budgets:
        if b["category_id"] is None:
            spent = total_expense
        else:
            spent = sum(t["amount"] for t in expenses if t["category_id"] == b["category_id"])

        limit_amt = b["allocated_amount"]
        remaining = limit_amt - spent

        if limit_amt == 0:
            utilization_pct = 100.0 if spent > 0 else 0.0
        else:
            utilization_pct = round((spent / limit_amt) * 100, 2)

        if spent > limit_amt:
            status = "OVER BUDGET"
        elif spent == limit_amt and limit_amt > 0:
            status = "AT LIMIT (100%)"
        elif utilization_pct >= 80.0:
            status = "WARNING (>=80%)"
        else:
            status = "ON TRACK"

        results.append({
            "budget_id": b["id"],
            "category_name": b["category_name"],
            "period": b["period"],
            "allocated_amount": limit_amt,
            "spent": round(spent, 2),
            "remaining": round(remaining, 2),
            "utilization_pct": utilization_pct,
            "savings_target": b["savings_target"],
            "status": status,
        })

    return results


# --- FINANCIAL CALCULATIONS & ANALYTICS (FR-06, FR-08, FR-11) ---
def get_financial_summary(
    token: str,
    start_date: str | None = None,
    end_date: str | None = None,
    db_name: str = DB_NAME,
) -> dict:
    """Calculates total income, expenses, net balance, savings, and breakdowns."""
    txs = list_user_transactions(token, start_date, end_date, db_name)

    total_income = round(sum(t["amount"] for t in txs if t["type"] == "income"), 2)
    total_expense = round(sum(t["amount"] for t in txs if t["type"] == "expense"), 2)
    net_balance = round(total_income - total_expense, 2)
    savings = max(0.0, net_balance)

    # Category-wise expense breakdown
    category_spending: dict[str, float] = {}
    # Monthly trend breakdown (YYYY-MM)
    monthly_trends: dict[str, dict[str, float]] = {}

    for t in txs:
        month_key = t["date"][:7]
        if month_key not in monthly_trends:
            monthly_trends[month_key] = {"income": 0.0, "expense": 0.0}

        if t["type"] == "expense":
            cat = t["category_name"]
            category_spending[cat] = round(category_spending.get(cat, 0.0) + t["amount"], 2)
            monthly_trends[month_key]["expense"] = round(
                monthly_trends[month_key]["expense"] + t["amount"], 2
            )
        else:
            monthly_trends[month_key]["income"] = round(
                monthly_trends[month_key]["income"] + t["amount"], 2
            )

    return {
        "total_income": total_income,
        "total_expense": total_expense,
        "net_balance": net_balance,
        "savings": savings,
        "category_spending": category_spending,
        "monthly_trends": dict(sorted(monthly_trends.items())),
    }


def export_transactions_csv(
    token: str,
    start_date: str | None = None,
    end_date: str | None = None,
    db_name: str = DB_NAME,
) -> str:
    """Exports only the authenticated user's transactions to a CSV string (FR-11)."""
    txs = list_user_transactions(token, start_date, end_date, db_name)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["ID", "Date", "Type", "Category", "Amount", "Description"])
    for t in txs:
        writer.writerow([t["id"], t["date"], t["type"], t["category_name"], t["amount"], t["description"]])
    return output.getvalue()