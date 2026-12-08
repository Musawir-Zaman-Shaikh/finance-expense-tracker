import bcrypt
from database import get_connection, init_db

def hash_password(password):
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()

def create_demo_data():
    init_db()
    conn = get_connection()
    cur = conn.cursor()

    # Stop if users already exist
    if cur.execute("SELECT COUNT(*) FROM users").fetchone()[0] > 0:
        print("Demo data already exists!")
        return

    # 1. Add 2 users (Password for both is: 123456)
    cur.execute("INSERT INTO users (username, password_hash) VALUES (?, ?)", ("alice", hash_password("123456")))
    cur.execute("INSERT INTO users (username, password_hash) VALUES (?, ?)", ("bob", hash_password("123456")))

    # 2. Add Categories for Alice (user_id = 1) and Bob (user_id = 2)
    cur.executemany("INSERT INTO categories (user_id, name, type) VALUES (?, ?, ?)", [
        (1, "Salary", "income"),
        (1, "Food", "expense"),
        (1, "Rent", "expense"),
        (2, "Freelance", "income"),
        (2, "Groceries", "expense"),
    ])

    # 3. Add Transactions
    cur.executemany("INSERT INTO transactions (user_id, category_id, type, amount, date, description) VALUES (?, ?, ?, ?, ?, ?)", [
        (1, 1, "income", 100000, "2026-11-01", "Nov Salary"),
        (1, 2, "expense", 25000, "2026-11-10", "Restaurants"),
        (1, 1, "income", 100000, "2026-12-01", "Dec Salary"),
        (1, 2, "expense", 30000, "2026-12-05", "Food Over Budget"),
        (2, 4, "income", 80000, "2026-12-02", "Client Work"),
        (2, 5, "expense", 12000, "2026-12-06", "Supermarket"),
    ])

    # 4. Add Budgets (Alice has a 20,000 limit on Food)
    cur.executemany("INSERT INTO budgets (user_id, category_id, period, allocated_amount, savings_target) VALUES (?, ?, ?, ?, ?)", [
        (1, 2, "monthly", 20000, 30000),
        (2, 5, "monthly", 15000, 20000),
    ])

    conn.commit()
    conn.close()
    print("SUCCESS! Database created with Alice and Bob.")

if __name__ == "__main__":
    create_demo_data()