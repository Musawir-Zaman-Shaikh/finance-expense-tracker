from datetime import date
import pandas as pd
import streamlit as st
import auth
import seed
import services

st.set_page_config(page_title="Smart Personal Finance", page_icon="💰", layout="wide")

# Automatically initialize and seed the demo database on first run if empty
seed.create_demo_data()

if "token" not in st.session_state:
    st.session_state["token"] = None


def show_auth_page():
    st.title("💰 Smart Personal Finance & Expense Manager")
    st.caption("Local Multi-User Financial Tracking, Budgeting & Analytics")

    tab_login, tab_register = st.tabs(["🔐 Login", "📝 Register"])

    with tab_login:
        with st.form("login_form"):
            username = st.text_input("Username", placeholder="e.g., alice or bob")
            password = st.text_input("Password", type="password", placeholder="Demo password: 123456")
            submitted = st.form_submit_button("Login", use_container_width=True)

            if submitted:
                try:
                    token = auth.login_user(username, password)
                    st.session_state["token"] = token
                    st.rerun()
                except ValueError as err:
                    st.error(str(err))

        st.info("**Demo Accounts (Pre-seeded):** `alice` / `123456`  |  `bob` / `123456`")

    with tab_register:
        with st.form("register_form"):
            new_user = st.text_input("Choose Username (min 3 chars)")
            new_pass = st.text_input("Choose Password (min 6 chars)", type="password")
            reg_submitted = st.form_submit_button("Create Account", use_container_width=True)

            if reg_submitted:
                try:
                    auth.register_user(new_user, new_pass)
                    st.success("Account created! Switch to the Login tab to sign in.")
                except ValueError as err:
                    st.error(str(err))


def show_dashboard(user: dict):
    token = st.session_state["token"]

    # --- SIDEBAR NAVIGATION & DATE FILTER ---
    with st.sidebar:
        st.header(f"👤 {user['username']}")
        page = st.radio(
            "Navigation",
            ["📊 Dashboard & Analytics", "💸 Transactions", "🎯 Budgets & Categories"],
        )
        st.divider()
        st.subheader("📅 Period Filter")
        use_filter = st.checkbox("Filter by Date Range", value=False)
        start_date = None
        end_date = None
        if use_filter:
            start_d = st.date_input("Start Date", value=date(2026, 12, 1))
            end_d = st.date_input("End Date", value=date(2026, 12, 31))
            start_date = start_d.isoformat()
            end_date = end_d.isoformat()

        st.divider()
        if st.button("🚪 Logout", use_container_width=True):
            st.session_state["token"] = None
            st.rerun()

    # --- PAGE 1: DASHBOARD & ANALYTICS (FR-06, FR-07, FR-08, FR-11) ---
    if page == "📊 Dashboard & Analytics":
        st.title("📊 Financial Overview & Analytics")

        summary = services.get_financial_summary(token, start_date, end_date)
        budgets = services.get_budget_status(token, start_date, end_date)

        # Overspending Alerts Banner
        for b in budgets:
            if b["status"] == "OVER BUDGET":
                st.error(
                    f"🚨 **Budget Exceeded ({b['category_name']}):** Spent {b['spent']:,.2f} / "
                    f"{b['allocated_amount']:,.2f} ({b['utilization_pct']}%)"
                )
            elif b["status"] in ("AT LIMIT (100%)", "WARNING (>=80%)"):
                st.warning(
                    f"⚠️ **Budget Alert ({b['category_name']}):** {b['status']} — "
                    f"Spent {b['spent']:,.2f} / {b['allocated_amount']:,.2f} ({b['utilization_pct']}%)"
                )

        # Top KPI Metrics
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Total Income", f"{summary['total_income']:,.2f}")
        c2.metric("Total Expenses", f"{summary['total_expense']:,.2f}")
        c3.metric("Net Balance", f"{summary['net_balance']:,.2f}")
        c4.metric("Net Savings", f"{summary['savings']:,.2f}")

        st.divider()

        col_left, col_right = st.columns(2)
        with col_left:
            st.subheader("Category-Wise Expenses")
            if summary["category_spending"]:
                cat_df = pd.DataFrame(
                    list(summary["category_spending"].items()),
                    columns=["Category", "Amount"],
                ).set_index("Category")
                st.bar_chart(cat_df)
            else:
                st.info("No expense data available for this period.")

        with col_right:
            st.subheader("Monthly Income vs. Expense Trend")
            if summary["monthly_trends"]:
                trend_df = pd.DataFrame.from_dict(summary["monthly_trends"], orient="index")
                st.line_chart(trend_df)
            else:
                st.info("No monthly trend data available.")

        st.divider()
        st.subheader("📄 Export Financial Report (FR-11)")
        csv_data = services.export_transactions_csv(token, start_date, end_date)
        st.download_button(
            label="⬇️ Download Transactions CSV",
            data=csv_data,
            file_name=f"{user['username']}_finance_report.csv",
            mime="text/csv",
        )

    # --- PAGE 2: TRANSACTIONS CRUD (FR-03) ---
    elif page == "💸 Transactions":
        st.title("💸 Manage Transactions")
        categories = services.list_user_categories(token)

        with st.expander("➕ Add New Transaction", expanded=True):
            tx_type = st.selectbox("Type", ["expense", "income"])
            filtered_cats = [c for c in categories if c["type"] == tx_type]

            if not filtered_cats:
                st.warning(f"No '{tx_type}' categories found. Create one in Budgets & Categories first.")
            else:
                with st.form("add_tx_form", clear_on_submit=True):
                    col1, col2, col3 = st.columns(3)
                    cat_map = {c["name"]: c["id"] for c in filtered_cats}
                    selected_cat = col1.selectbox("Category", list(cat_map.keys()))
                    amount = col2.number_input("Amount", min_value=0.01, step=100.0, format="%.2f")
                    tx_date = col3.date_input("Date", value=date.today())
                    desc = st.text_input("Description (optional)")

                    if st.form_submit_button("Save Transaction", use_container_width=True):
                        try:
                            services.create_user_transaction(
                                token, cat_map[selected_cat], tx_type, amount, tx_date.isoformat(), desc
                            )
                            st.success("Transaction added!")
                            st.rerun()
                        except ValueError as err:
                            st.error(str(err))

        st.subheader("Transaction History")
        txs = services.list_user_transactions(token, start_date, end_date)
        if not txs:
            st.info("No transactions found.")
        else:
            df = pd.DataFrame(txs)[["id", "date", "type", "category_name", "amount", "description"]]
            st.dataframe(df, use_container_width=True, hide_index=True)

            st.divider()
            st.subheader("✏️ Edit or Delete a Transaction")
            tx_options = {
                f"#{t['id']} | {t['date']} | {t['category_name']} ({t['type']}) - {t['amount']}": t
                for t in txs
            }
            chosen_label = st.selectbox("Select Transaction", list(tx_options.keys()))
            chosen_tx = tx_options[chosen_label]

            matching_cats = [c for c in categories if c["type"] == chosen_tx["type"]]
            edit_cat_map = {c["name"]: c["id"] for c in matching_cats}
            cat_names = list(edit_cat_map.keys())
            default_idx = cat_names.index(chosen_tx["category_name"]) if chosen_tx["category_name"] in cat_names else 0

            with st.form("edit_tx_form"):
                ec1, ec2, ec3 = st.columns(3)
                new_cat = ec1.selectbox("Category", cat_names, index=default_idx)
                new_amt = ec2.number_input("Amount", min_value=0.01, value=float(chosen_tx["amount"]), format="%.2f")
                new_date = ec3.date_input("Date", value=date.fromisoformat(chosen_tx["date"]))
                new_desc = st.text_input("Description", value=chosen_tx["description"] or "")

                b1, b2 = st.columns(2)
                if b1.form_submit_button("💾 Update Transaction", use_container_width=True):
                    try:
                        services.edit_user_transaction(
                            token,
                            chosen_tx["id"],
                            edit_cat_map[new_cat],
                            chosen_tx["type"],
                            new_amt,
                            new_date.isoformat(),
                            new_desc,
                        )
                        st.success("Transaction updated!")
                        st.rerun()
                    except ValueError as err:
                        st.error(str(err))

                if b2.form_submit_button("🗑️ Delete Transaction", use_container_width=True):
                    try:
                        services.remove_user_transaction(token, chosen_tx["id"])
                        st.success("Transaction deleted!")
                        st.rerun()
                    except ValueError as err:
                        st.error(str(err))

    # --- PAGE 3: BUDGETS & CATEGORIES (FR-04, FR-05, FR-07) ---
    elif page == "🎯 Budgets & Categories":
        st.title("🎯 Budgets & Categories")
        categories = services.list_user_categories(token)

        col_b, col_c = st.columns(2)

        with col_b:
            st.subheader("Set / Update Budget")
            expense_cats = [c for c in categories if c["type"] == "expense"]
            budget_targets = {"Overall Budget (All Expenses)": None}
            for c in expense_cats:
                budget_targets[c["name"]] = c["id"]

            with st.form("budget_form"):
                target_label = st.selectbox("Budget Scope", list(budget_targets.keys()))
                period = st.selectbox("Period", ["monthly", "weekly"])
                allocated = st.number_input("Budget Limit", min_value=0.0, value=15000.0, step=500.0)
                savings_goal = st.number_input("Optional Savings Target", min_value=0.0, value=0.0, step=500.0)

                if st.form_submit_button("Save Budget", use_container_width=True):
                    try:
                        services.save_user_budget(
                            token, budget_targets[target_label], period, allocated, savings_goal
                        )
                        st.success("Budget saved!")
                        st.rerun()
                    except ValueError as err:
                        st.error(str(err))

        with col_c:
            st.subheader("Create New Category")
            with st.form("category_form", clear_on_submit=True):
                cat_name = st.text_input("Category Name", placeholder="e.g., Utilities, Side Hustle")
                cat_type = st.selectbox("Category Type", ["expense", "income"])
                if st.form_submit_button("Add Category", use_container_width=True):
                    try:
                        services.create_user_category(token, cat_name, cat_type)
                        st.success(f"Category '{cat_name}' created!")
                        st.rerun()
                    except ValueError as err:
                        st.error(str(err))

        st.divider()
        st.subheader("Current Budget Utilization")
        budget_rows = services.get_budget_status(token, start_date, end_date)
        if not budget_rows:
            st.info("No budgets configured yet.")
        else:
            st.dataframe(pd.DataFrame(budget_rows), use_container_width=True, hide_index=True)

            del_options = {
                f"#{b['budget_id']} - {b['category_name']} ({b['period']}: {b['allocated_amount']})": b["budget_id"]
                for b in budget_rows
            }
            del_choice = st.selectbox("Select Budget to Delete", list(del_options.keys()))
            if st.button("🗑️ Delete Selected Budget"):
                services.remove_user_budget(token, del_options[del_choice])
                st.success("Budget removed!")
                st.rerun()


# --- MAIN ROUTER ---
if st.session_state["token"]:
    try:
        current_user = auth.verify_jwt_token(st.session_state["token"])
        show_dashboard(current_user)
    except ValueError:
        st.session_state["token"] = None
        show_auth_page()
else:
    show_auth_page()