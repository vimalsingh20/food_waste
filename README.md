# Online Food Waste Management Platform

A final-year B.Tech CSE project built with **Python**, **Streamlit** and **SQLite**.
It connects food donors (restaurants, hotels, shops, individuals) with receivers
(NGOs, volunteers) so surplus food can be collected instead of wasted.

## Features

| Role | What they can do |
|------|------------------|
| **Donor** | Register / login, add food donations, view own donations and their status, delete own *unclaimed* listings |
| **Receiver** | Register / login, view available food, search by name, filter by category, claim food, view claimed food, mark food as collected |
| **Administrator** | Login, see platform statistics, view all users and all listings, delete inappropriate listings |

Security / quality points (useful for viva):
- Passwords are stored as a salted **PBKDF2-SHA256 hash**, never as plain text.
- Food can be claimed by only **one** receiver (a single SQL `UPDATE ... WHERE status = 'Available'`).
- Only the donor can delete their own unclaimed listing; only the receiver who claimed food can mark it collected.
- Every action re-checks the user id/role inside `food_management.py`, not just in the UI.
- All form inputs are validated; database errors are handled with `try/except`.
- The SQLite database and tables are created automatically on first run.

## Folder structure

```
Online_Food_Waste_Management/
├── app.py               # Streamlit UI (all pages + sidebar navigation)
├── database.py          # SQLite connection + table creation
├── auth.py              # Registration, login, password hashing, default accounts
├── food_management.py   # Donation logic: add / list / claim / complete / delete / admin
├── requirements.txt
├── README.md
├── .gitignore
├── .streamlit/config.toml   # Streamlit theme (colours)
├── data/                # database.db is created here automatically
├── assets/              # optional images
└── tests/test_backend.py    # automated test of the complete workflow
```

## 1. Requirements

- Windows laptop with **Python 3.9 or newer** (check with `python --version`).
  Download from https://www.python.org/downloads/ and tick **"Add Python to PATH"** while installing.
- No paid APIs or external services are used. Internet is only needed once, to install Streamlit.

## 2. Setup on Windows (VS Code terminal or Command Prompt)

Extract the ZIP, open the folder `Online_Food_Waste_Management` in VS Code, open a terminal
(**Terminal → New Terminal**) and run:

**Step 1 - create a virtual environment**
```
python -m venv venv
```

**Step 2 - activate it**

Command Prompt:
```
venv\Scripts\activate
```
PowerShell:
```
venv\Scripts\Activate.ps1
```
> If PowerShell says "running scripts is disabled", run this once and try again:
> `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`

You should now see `(venv)` at the start of the terminal line.

**Step 3 - install the dependencies**
```
pip install -r requirements.txt
```

**Step 4 - run the application**
```
streamlit run app.py
```
Your browser opens at http://localhost:8501. (Press `Ctrl + C` in the terminal to stop it.)

## 3. Login details

Three accounts are created automatically on the first run:

| Role | Email | Password |
|------|-------|----------|
| Administrator | `admin@foodwaste.com` | `Admin@123` |
| Donor (demo) | `donor@demo.com` | `Donor@123` |
| Receiver (demo) | `receiver@demo.com` | `Receiver@123` |

You can also create your own donor or receiver from the **Register** page.

How to log in: sidebar → **Login** → enter email and password → **Login**.
Use **Logout** in the sidebar to sign out.

## 4. How to demonstrate the complete workflow

1. **Register (optional):** Sidebar → Register → create a Donor account and a Receiver account
   (phone must be 10 digits). Or use the demo accounts above.
2. **Donor adds food:** Login as the donor → **Add Food Donation** → fill in food name,
   category, quantity, servings, pickup location, deadline (a future date/time) → **Add Donation**.
3. **Check the listing:** **My Donations** shows the new item with status **Available**.
4. **Logout**, then login as the **receiver**.
5. **Find food:** **Available Food** → try the search box and category filter.
6. **Claim:** click **Claim this food**. Status becomes **Claimed** and the food disappears
   from the available list (nobody else can claim it).
7. **Logout**, login as the **donor** again → **My Donations** now shows status **Claimed**
   along with the receiver's name and phone.
8. **Collect:** login as the receiver → **My Claimed Food** → **Mark as Collected**.
   Status becomes **Completed**.
9. **Delete rule:** as the donor, add another listing and delete it from **My Donations**
   (works only while it is unclaimed).
10. **Admin:** login as admin → **Admin Dashboard**: see totals, all users, all listings, and
    delete an inappropriate listing from the **Delete a Listing** tab.

## 5. Run the automated test (optional)

With the virtual environment active:
```
python -m unittest tests.test_backend -v
```
It uses a temporary database, so your real data is not touched.

## 6. Reset the database

Stop the app, delete `data/database.db`, and start the app again. A fresh database with the three default accounts is created.

## 7. Technologies used

- **Python** - all application logic
- **Streamlit** - complete user interface (no HTML / CSS / JavaScript written)
- **SQLite** (`sqlite3` module) - database
- `hashlib`, `hmac` (standard library) - password hashing
