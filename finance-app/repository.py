from database import DB_NAME, get_connection


# --- CATEGORIES (FR-04) ---
def get_categories(user_id: int, db_name: str = DB_NAME) -> list[dict]:
    conn = get_connection(db_name)
    rows = conn.execute(
        "SELECT id, name, type FROM categories WHERE user_id = ? ORDER BY type, name",
        (user_id,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def add_category(user_id: int, name: str, cat_type: str, db_name: str = DB_NAME) -> int:
    conn = get_connection(db_name)
    cur = conn.cursor()
    existing = cur.execute(
        "SELECT id FROM categories WHERE user_id = ? AND LOWER(name) = LOWER(?) AND type = ?",
        (user_id, name, cat_type),
    ).fetchone()
    if existing:
        conn.close()
        raise ValueError(f"Category '{name}' ({cat_type}) already exists.")

    cur.execute(
        "INSERT INTO categories (user_id, name, type) VALUES (?, ?, ?)",
        (user_id, name, cat_type),
    )
    cat_id = cur.lastrowid
    conn.commit()
    conn.close()
    return cat_id


def get_category_by_id(user_id: int, category_id: int, db_name: str = DB_NAME) -> dict | None:
    conn = get_connection(db_name)
    row = conn.execute(
        "SELECT id, name, type FROM categories WHERE id = ? AND user_id = ?",
        (category_id, user_id),
    ).fetchone()
    conn.close()
    return dict(row) if row else None


# --- TRANSACTIONS (FR-03) ---
def add_transaction(
    user_id: int,
    category_id: int,
    tx_type: str,
    amount: float,
    date_str: str,
    description: str = "",
    db_name: str = DB_NAME,
) -> int:
    conn = get_connection(db_name)
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO transactions (user_id, category_id, type, amount, date, description)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (user_id, category_id, tx_type, amount, date_str, description),
    )
    tx_id = cur.lastrowid
    conn.commit()
    conn.close()
    return tx_id


def get_transactions(
    user_id: int,
    start_date: str | None = None,
    end_date: str | None = None,
    db_name: str = DB_NAME,
) -> list[dict]:
    conn = get_connection(db_name)
    query = """
        SELECT t.id, t.category_id, c.name AS category_name, t.type, t.amount, t.date, t.description
        FROM transactions t
        JOIN categories c ON t.category_id = c.id
        WHERE t.user_id = ?
    """
    params: list = [user_id]

    if start_date:
        query += " AND t.date >= ?"
        params.append(start_date)
    if end_date:
        query += " AND t.date <= ?"
        params.append(end_date)

    query += " ORDER BY t.date DESC, t.id DESC"
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def update_transaction(
    user_id: int,
    tx_id: int,
    category_id: int,
    tx_type: str,
    amount: float,
    date_str: str,
    description: str = "",
    db_name: str = DB_NAME,
) -> bool:
    conn = get_connection(db_name)
    cur = conn.cursor()
    cur.execute(
        """
        UPDATE transactions
        SET category_id = ?, type = ?, amount = ?, date = ?, description = ?
        WHERE id = ? AND user_id = ?
        """,
        (category_id, tx_type, amount, date_str, description, tx_id, user_id),
    )
    updated = cur.rowcount > 0
    conn.commit()
    conn.close()
    return updated


def delete_transaction(user_id: int, tx_id: int, db_name: str = DB_NAME) -> bool:
    conn = get_connection(db_name)
    cur = conn.cursor()
    cur.execute("DELETE FROM transactions WHERE id = ? AND user_id = ?", (tx_id, user_id))
    deleted = cur.rowcount > 0
    conn.commit()
    conn.close()
    return deleted


# --- BUDGETS (FR-05) ---
def upsert_budget(
    user_id: int,
    category_id: int | None,
    period: str,
    allocated_amount: float,
    savings_target: float = 0.0,
    db_name: str = DB_NAME,
) -> int:
    conn = get_connection(db_name)
    cur = conn.cursor()

    if category_id is None:
        existing = cur.execute(
            "SELECT id FROM budgets WHERE user_id = ? AND category_id IS NULL AND period = ?",
            (user_id, period),
        ).fetchone()
    else:
        existing = cur.execute(
            "SELECT id FROM budgets WHERE user_id = ? AND category_id = ? AND period = ?",
            (user_id, category_id, period),
        ).fetchone()

    if existing:
        cur.execute(
            "UPDATE budgets SET allocated_amount = ?, savings_target = ? WHERE id = ? AND user_id = ?",
            (allocated_amount, savings_target, existing["id"], user_id),
        )
        budget_id = existing["id"]
    else:
        cur.execute(
            """
            INSERT INTO budgets (user_id, category_id, period, allocated_amount, savings_target)
            VALUES (?, ?, ?, ?, ?)
            """,
            (user_id, category_id, period, allocated_amount, savings_target),
        )
        budget_id = cur.lastrowid

    conn.commit()
    conn.close()
    return budget_id


def get_budgets(user_id: int, db_name: str = DB_NAME) -> list[dict]:
    conn = get_connection(db_name)
    rows = conn.execute(
        """
        SELECT b.id, b.category_id, COALESCE(c.name, 'Overall Budget') AS category_name,
               b.period, b.allocated_amount, b.savings_target
        FROM budgets b
        LEFT JOIN categories c ON b.category_id = c.id
        WHERE b.user_id = ?
        ORDER BY b.id DESC
        """,
        (user_id,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def delete_budget(user_id: int, budget_id: int, db_name: str = DB_NAME) -> bool:
    conn = get_connection(db_name)
    cur = conn.cursor()
    cur.execute("DELETE FROM budgets WHERE id = ? AND user_id = ?", (budget_id, user_id))
    deleted = cur.rowcount > 0
    conn.commit()
    conn.close()
    return deleted