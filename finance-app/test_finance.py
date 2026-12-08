import pytest
import auth
import database
import services


@pytest.fixture
def test_db(tmp_path):
    """Creates a completely isolated temporary SQLite database for every single test."""
    db_file = str(tmp_path / "isolated_test.db")
    database.init_db(db_file)
    return db_file


# --- UNIT TESTS: AUTHENTICATION & JWT (FR-01, FR-02) ---
def test_password_hashing_and_jwt_claims(test_db):
    user = auth.register_user("test_alice", "Secret@123", db_name=test_db)
    assert user["username"] == "test_alice"

    token = auth.login_user("test_alice", "Secret@123", db_name=test_db)
    payload = auth.verify_jwt_token(token)
    assert payload["user_id"] == user["id"]
    assert "iat" in payload and "exp" in payload


def test_reject_invalid_malformed_and_expired_tokens():
    with pytest.raises(ValueError):
        auth.verify_jwt_token("")
    with pytest.raises(ValueError):
        auth.verify_jwt_token("not.a.valid.jwt")

    expired_token = auth.create_jwt_token(user_id=1, username="alice", expiry_hours=-1)
    with pytest.raises(ValueError, match="expired"):
        auth.verify_jwt_token(expired_token)


# --- UNIT TESTS: VALIDATION & BUDGET BOUNDARIES (FR-03, FR-07, NFR-04) ---
def test_reject_zero_and_negative_transaction_amounts(test_db):
    auth.register_user("alice", "Pass@123", db_name=test_db)
    token = auth.login_user("alice", "Pass@123", db_name=test_db)
    cats = services.list_user_categories(token, db_name=test_db)
    expense_cat_id = next(c["id"] for c in cats if c["type"] == "expense")

    with pytest.raises(ValueError):
        services.create_user_transaction(token, expense_cat_id, "expense", 0, "2026-12-01", db_name=test_db)
    with pytest.raises(ValueError):
        services.create_user_transaction(token, expense_cat_id, "expense", -500, "2026-12-01", db_name=test_db)


def test_budget_utilization_boundaries(test_db):
    auth.register_user("alice", "Pass@123", db_name=test_db)
    token = auth.login_user("alice", "Pass@123", db_name=test_db)
    cats = services.list_user_categories(token, db_name=test_db)
    food_id = next(c["id"] for c in cats if c["name"] == "Food")
    rent_id = next(c["id"] for c in cats if c["name"] == "Rent")

    # 1. Zero-allocated budget boundary
    services.save_user_budget(token, rent_id, "monthly", 0.0, db_name=test_db)

    # 2. Food budget = 1000
    services.save_user_budget(token, food_id, "monthly", 1000.0, db_name=test_db)

    # Below budget (50%)
    services.create_user_transaction(token, food_id, "expense", 500.0, "2026-12-02", db_name=test_db)
    status_50 = next(b for b in services.get_budget_status(token, db_name=test_db) if b["category_name"] == "Food")
    assert status_50["utilization_pct"] == 50.0
    assert status_50["status"] == "ON TRACK"

    # Exactly at budget (100%)
    services.create_user_transaction(token, food_id, "expense", 500.0, "2026-12-03", db_name=test_db)
    status_100 = next(b for b in services.get_budget_status(token, db_name=test_db) if b["category_name"] == "Food")
    assert status_100["utilization_pct"] == 100.0
    assert status_100["status"] == "AT LIMIT (100%)"

    # Over budget (120%)
    services.create_user_transaction(token, food_id, "expense", 200.0, "2026-12-04", db_name=test_db)
    status_120 = next(b for b in services.get_budget_status(token, db_name=test_db) if b["category_name"] == "Food")
    assert status_120["utilization_pct"] == 120.0
    assert status_120["status"] == "OVER BUDGET"


# --- AUTHORIZATION & ISOLATION TESTS (NFR-08) ---
def test_user_isolation_prevents_cross_user_access(test_db):
    auth.register_user("user_a", "Pass@123", db_name=test_db)
    auth.register_user("user_b", "Pass@123", db_name=test_db)

    tok_a = auth.login_user("user_a", "Pass@123", db_name=test_db)
    tok_b = auth.login_user("user_b", "Pass@123", db_name=test_db)

    cats_a = services.list_user_categories(tok_a, db_name=test_db)
    food_a = next(c["id"] for c in cats_a if c["name"] == "Food")
    tx_id_a = services.create_user_transaction(tok_a, food_a, "expense", 250.0, "2026-12-05", "Private A", db_name=test_db)

    # User B cannot see, delete, or export User A's transaction
    assert len(services.list_user_transactions(tok_b, db_name=test_db)) == 0
    assert "Private A" not in services.export_transactions_csv(tok_b, db_name=test_db)
    with pytest.raises(ValueError, match="access denied"):
        services.remove_user_transaction(tok_b, tx_id_a, db_name=test_db)


# --- INTEGRATION TESTS (END-TO-END PERSISTENCE) ---
def test_integration_full_financial_workflow(test_db):
    auth.register_user("investor", "Pass@123", db_name=test_db)
    tok = auth.login_user("investor", "Pass@123", db_name=test_db)

    cats = services.list_user_categories(tok, db_name=test_db)
    salary_id = next(c["id"] for c in cats if c["name"] == "Salary")
    food_id = next(c["id"] for c in cats if c["name"] == "Food")

    services.save_user_budget(tok, food_id, "monthly", 5000.0, savings_target=20000.0, db_name=test_db)
    services.create_user_transaction(tok, salary_id, "income", 50000.0, "2026-12-01", "Payday", db_name=test_db)
    services.create_user_transaction(tok, food_id, "expense", 6000.0, "2026-12-06", "Groceries", db_name=test_db)

    summary = services.get_financial_summary(tok, "2026-12-01", "2026-12-31", db_name=test_db)
    assert summary["total_income"] == 50000.0
    assert summary["total_expense"] == 6000.0
    assert summary["net_balance"] == 44000.0

    budgets = services.get_budget_status(tok, "2026-12-01", "2026-12-31", db_name=test_db)
    assert budgets[0]["status"] == "OVER BUDGET"