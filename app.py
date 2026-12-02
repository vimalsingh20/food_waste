"""
app.py
------
Main Streamlit application: Online Food Waste Management Platform.

Run with:  streamlit run app.py
"""

import re
from datetime import date, datetime, time

import streamlit as st

import auth
import food_management as fm
from database import init_db

st.set_page_config(page_title="Food Waste Management", page_icon="🍲", layout="wide")


# ----------------------------------------------------------------------
# Small helper functions
# ----------------------------------------------------------------------
def esc(text):
    """Escape characters that Streamlit would treat as Markdown formatting."""
    return re.sub(r"([\\`*_{}\[\]()#+\-.!$~<>|])", r"\\\1", str(text or ""))


def current_user():
    """Return the logged-in user (a dict) or None."""
    return st.session_state.get("user")


def flash(message, kind="success"):
    """Remember a message so it can be shown after the page reruns."""
    st.session_state["flash"] = (kind, message)


def show_flash():
    item = st.session_state.pop("flash", None)
    if item:
        kind, message = item
        if kind == "error":
            st.error(message)
        elif kind == "warning":
            st.warning(message)
        else:
            st.success(message)


def require_role(role):
    """Block access to a page unless the logged-in user has the given role."""
    user = current_user()
    if user is None:
        st.warning("Please log in to view this page.")
        return False
    if user["role"] != role:
        st.error("Access denied. You do not have permission to view this page.")
        return False
    return True


# ----------------------------------------------------------------------
# Public pages
# ----------------------------------------------------------------------
def home_page():
    st.title("🍲 Online Food Waste Management Platform")
    st.subheader("Share surplus food. Feed people. Reduce waste.")
    st.write(
        "This platform connects **food donors** (restaurants, hotels, shops and individuals) "
        "with **receivers** (NGOs, volunteers and other people) who can collect and use "
        "surplus food before it goes to waste."
    )

    stats = fm.get_stats()
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Registered Users", stats["users"])
    col2.metric("Food Donations", stats["donations"])
    col3.metric("Available Now", stats["available"])
    col4.metric("Completed", stats["completed"])

    st.divider()
    st.subheader("How it works")
    step1, step2, step3 = st.columns(3)
    with step1:
        st.info("**1. Donors post food**\n\nRegister as a donor and list the extra food with quantity, "
                "pickup location and deadline.")
    with step2:
        st.info("**2. Receivers claim it**\n\nRegister as a receiver, search the available food and "
                "claim what you can collect.")
    with step3:
        st.info("**3. Food gets collected**\n\nThe receiver collects the food and marks it as collected. "
                "The donor can track the status.")
    st.caption("Use the sidebar to Register or Login.")


def register_page():
    st.title("Create an Account")
    st.write("Join as a donor to share food, or as a receiver to collect food.")

    with st.form("register_form", clear_on_submit=False):
        name = st.text_input("Full name / Organization name", max_chars=60)
        email = st.text_input("Email address")
        phone = st.text_input("Phone number (10 digits)", max_chars=10)
        role_label = st.selectbox("I want to join as", ["Donor", "Receiver"])
        password = st.text_input("Password (minimum 6 characters)", type="password")
        confirm = st.text_input("Confirm password", type="password")
        submitted = st.form_submit_button("Register")

    if submitted:
        ok, message = auth.register_user(name, email, password, confirm, role_label.lower(), phone)
        if ok:
            st.success(message)
        else:
            st.error(message)


def login_page():
    st.title("Login")
    with st.form("login_form"):
        email = st.text_input("Email address")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Login")

    if submitted:
        user, message = auth.login_user(email, password)
        if user is None:
            st.error(message)
        else:
            st.session_state["user"] = user
            flash(message)
            st.rerun()

    st.caption("New here? Choose Register from the sidebar.")


# ----------------------------------------------------------------------
# Donor pages
# ----------------------------------------------------------------------
def donor_dashboard():
    if not require_role("donor"):
        return
    user = current_user()
    st.title("Donor Dashboard")
    st.write("Welcome, **" + esc(user["name"]) + "**. Here is a summary of your donations.")

    stats = fm.get_donor_stats(user["id"])
    col1, col2, col3, col4, col5 = st.columns(5)
    col1.metric("Total Donations", stats["total"])
    col2.metric("Available", stats[fm.AVAILABLE])
    col3.metric("Claimed", stats[fm.CLAIMED])
    col4.metric("Completed", stats[fm.COMPLETED])
    col5.metric("Total Servings", stats["servings"])

    st.subheader("Your recent donations")
    rows = fm.get_donor_donations(user["id"])[:5]
    if rows:
        st.dataframe(donor_table(rows), hide_index=True)
    else:
        st.info("You have not added any donations yet. Open 'Add Food Donation' from the sidebar.")


def add_donation_page():
    if not require_role("donor"):
        return
    user = current_user()
    st.title("Add Food Donation")
    st.write("Fill in the details of the surplus food you want to donate.")

    with st.form("add_donation_form", clear_on_submit=True):
        title = st.text_input("Food name", max_chars=100)
        description = st.text_area("Description (optional)", max_chars=500)
        col1, col2 = st.columns(2)
        with col1:
            category = st.selectbox("Food category", fm.CATEGORIES)
            quantity = st.text_input("Quantity (e.g. 5 kg, 20 packets)", max_chars=50)
        with col2:
            servings = st.number_input("Estimated servings", min_value=1, max_value=10000, value=10, step=1)
            location = st.text_input("Pickup location", max_chars=200)
        col3, col4 = st.columns(2)
        with col3:
            deadline_date = st.date_input("Pickup deadline - date", value=date.today(), min_value=date.today())
        with col4:
            deadline_time = st.time_input("Pickup deadline - time", value=time(18, 0))
        submitted = st.form_submit_button("Add Donation")

    if submitted:
        deadline = datetime.combine(deadline_date, deadline_time)
        ok, message = fm.add_donation(user["id"], title, description, category, quantity,
                                      servings, location, deadline)
        if ok:
            st.success(message)
        else:
            st.error(message)


def donor_table(rows):
    """Convert donation rows into a simple table for st.dataframe()."""
    table = []
    for r in rows:
        table.append({
            "ID": r["id"],
            "Food": r["title"],
            "Category": r["food_category"],
            "Quantity": r["quantity"],
            "Servings": r["servings"],
            "Pickup Location": r["pickup_location"],
            "Pickup Deadline": r["pickup_deadline"],
            "Status": r["display_status"],
            "Claimed By": r["receiver_name"] or "-",
            "Receiver Phone": r["receiver_phone"] or "-",
        })
    return table


def my_donations_page():
    if not require_role("donor"):
        return
    user = current_user()
    st.title("My Donations")

    rows = fm.get_donor_donations(user["id"])
    if not rows:
        st.info("You have not added any donations yet.")
        return

    st.dataframe(donor_table(rows), hide_index=True)

    st.subheader("Delete an unclaimed listing")
    st.caption("Only listings that nobody has claimed yet can be deleted.")
    deletable = [r for r in rows if r["status"] == fm.AVAILABLE]
    if not deletable:
        st.info("You have no unclaimed listings to delete.")
        return

    labels = {r["id"]: "#" + str(r["id"]) + " - " + r["title"] for r in deletable}
    chosen_id = st.selectbox("Choose a listing", list(labels.keys()), format_func=lambda i: labels[i])
    if st.button("Delete selected listing"):
        ok, message = fm.delete_donation(chosen_id, user["id"])
        flash(message, "success" if ok else "error")
        st.rerun()


# ----------------------------------------------------------------------
# Receiver pages
# ----------------------------------------------------------------------
def receiver_dashboard():
    if not require_role("receiver"):
        return
    user = current_user()
    st.title("Receiver Dashboard")
    st.write("Welcome, **" + esc(user["name"]) + "**. Find surplus food near you and claim it.")

    stats = fm.get_receiver_stats(user["id"])
    col1, col2, col3 = st.columns(3)
    col1.metric("Food Available Now", stats["available"])
    col2.metric("My Claimed (to collect)", stats["claimed"])
    col3.metric("My Completed", stats["completed"])

    if stats["claimed"] > 0:
        st.warning("You have food waiting to be collected. Open 'My Claimed Food' to see the details.")
    else:
        st.info("Open 'Available Food' from the sidebar to search and claim food.")


def available_food_page():
    if not require_role("receiver"):
        return
    user = current_user()
    st.title("Available Food")

    col1, col2 = st.columns([2, 1])
    with col1:
        search_text = st.text_input("Search by food name")
    with col2:
        category = st.selectbox("Category", ["All"] + fm.CATEGORIES)

    items = fm.get_available_donations(search_text, category)
    if not items:
        st.info("No food is available right now for this search. Please check again later.")
        return

    st.write(str(len(items)) + " item(s) available")
    for item in items:
        with st.container(border=True):
            left, right = st.columns([4, 1])
            with left:
                st.subheader(esc(item["title"]))
                st.write(esc(item["description"]) if item["description"] else "No description given.")
                st.write("**Category:** " + esc(item["food_category"])
                         + "  |  **Quantity:** " + esc(item["quantity"])
                         + "  |  **Servings:** " + str(item["servings"]))
                st.write("**Pickup location:** " + esc(item["pickup_location"]))
                st.write("**Pickup deadline:** " + esc(item["pickup_deadline"]))
                st.caption("Donated by " + esc(item["donor_name"]))
            with right:
                if st.button("Claim this food", key="claim_" + str(item["id"])):
                    ok, message = fm.claim_donation(item["id"], user["id"])
                    flash(message, "success" if ok else "error")
                    st.rerun()


def my_claimed_page():
    if not require_role("receiver"):
        return
    user = current_user()
    st.title("My Claimed Food")

    rows = fm.get_receiver_claims(user["id"])
    if not rows:
        st.info("You have not claimed any food yet.")
        return

    to_collect = [r for r in rows if r["status"] == fm.CLAIMED]
    done = [r for r in rows if r["status"] == fm.COMPLETED]

    st.subheader("Waiting to be collected")
    if not to_collect:
        st.info("Nothing is waiting for collection.")
    for item in to_collect:
        with st.container(border=True):
            left, right = st.columns([4, 1])
            with left:
                st.subheader(esc(item["title"]))
                st.write("**Quantity:** " + esc(item["quantity"]) + "  |  **Servings:** " + str(item["servings"]))
                st.write("**Pickup location:** " + esc(item["pickup_location"]))
                st.write("**Pickup deadline:** " + esc(item["pickup_deadline"]))
                st.caption("Donor: " + esc(item["donor_name"]) + "  |  Phone: " + esc(item["donor_phone"]))
            with right:
                if st.button("Mark as Collected", key="done_" + str(item["id"])):
                    ok, message = fm.complete_donation(item["id"], user["id"])
                    flash(message, "success" if ok else "error")
                    st.rerun()

    st.subheader("Completed")
    if done:
        table = [{
            "ID": r["id"],
            "Food": r["title"],
            "Quantity": r["quantity"],
            "Servings": r["servings"],
            "Donor": r["donor_name"],
            "Status": r["status"],
        } for r in done]
        st.dataframe(table, hide_index=True)
    else:
        st.info("No completed donations yet.")


# ----------------------------------------------------------------------
# Admin page
# ----------------------------------------------------------------------
def admin_dashboard():
    if not require_role("admin"):
        return
    admin = current_user()
    st.title("Admin Dashboard")

    stats = fm.get_stats()
    col1, col2, col3, col4, col5 = st.columns(5)
    col1.metric("Registered Users", stats["users"])
    col2.metric("Total Donations", stats["donations"])
    col3.metric("Available", stats["available"])
    col4.metric("Claimed", stats["claimed"])
    col5.metric("Completed", stats["completed"])

    users_tab, food_tab, delete_tab = st.tabs(["All Users", "All Food Listings", "Delete a Listing"])

    with users_tab:
        users = fm.get_all_users(admin["id"])
        st.dataframe([{
            "ID": u["id"], "Name": u["name"], "Email": u["email"],
            "Role": u["role"], "Phone": u["phone"], "Registered On": u["created_at"],
        } for u in users], hide_index=True)

    donations = fm.get_all_donations(admin["id"])
    with food_tab:
        if donations:
            st.dataframe([{
                "ID": d["id"], "Food": d["title"], "Category": d["food_category"],
                "Quantity": d["quantity"], "Servings": d["servings"],
                "Pickup Location": d["pickup_location"], "Pickup Deadline": d["pickup_deadline"],
                "Status": d["display_status"], "Donor": d["donor_name"],
                "Claimed By": d["receiver_name"] or "-",
            } for d in donations], hide_index=True)
        else:
            st.info("There are no food listings yet.")

    with delete_tab:
        if not donations:
            st.info("There are no listings to delete.")
        else:
            labels = {d["id"]: "#" + str(d["id"]) + " - " + d["title"] + " (" + d["status"] + ", by "
                      + d["donor_name"] + ")" for d in donations}
            chosen_id = st.selectbox("Choose a listing to remove", list(labels.keys()),
                                     format_func=lambda i: labels[i])
            confirm = st.checkbox("I confirm that this listing is inappropriate and should be deleted")
            if st.button("Delete listing"):
                if not confirm:
                    st.warning("Please tick the confirmation box first.")
                else:
                    ok, message = fm.admin_delete_donation(chosen_id, admin["id"])
                    flash(message, "success" if ok else "error")
                    st.rerun()


# ----------------------------------------------------------------------
# Main: sidebar navigation
# ----------------------------------------------------------------------
GUEST_PAGES = {"Home": home_page, "Login": login_page, "Register": register_page}
DONOR_PAGES = {"Donor Dashboard": donor_dashboard, "Add Food Donation": add_donation_page,
               "My Donations": my_donations_page}
RECEIVER_PAGES = {"Receiver Dashboard": receiver_dashboard, "Available Food": available_food_page,
                  "My Claimed Food": my_claimed_page}
ADMIN_PAGES = {"Admin Dashboard": admin_dashboard}


def main():
    init_db()
    auth.ensure_default_users()

    user = current_user()
    if user is None:
        pages, menu_key = GUEST_PAGES, "menu_guest"
    elif user["role"] == "donor":
        pages, menu_key = DONOR_PAGES, "menu_donor"
    elif user["role"] == "receiver":
        pages, menu_key = RECEIVER_PAGES, "menu_receiver"
    else:
        pages, menu_key = ADMIN_PAGES, "menu_admin"

    st.sidebar.title("🍲 Food Waste Platform")
    if user is not None:
        st.sidebar.write("Logged in as **" + esc(user["name"]) + "**")
        st.sidebar.caption("Role: " + user["role"].capitalize())
    choice = st.sidebar.radio("Navigation", list(pages.keys()), key=menu_key)

    if user is not None and st.sidebar.button("Logout"):
        st.session_state.pop("user", None)
        flash("You have been logged out successfully.")
        st.rerun()

    show_flash()
    pages[choice]()


main()
