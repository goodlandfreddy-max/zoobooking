import sqlite3
import os
from flask import Flask, render_template, request, redirect, session, g

app = Flask(__name__)
app.config["SECRET_KEY"] = "secret"
app.config["DATABASE"] = "zoo_database.db"


# ─────────────────────────────────────────────
# DATABASE HELPERS
# ─────────────────────────────────────────────

def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(app.config["DATABASE"], check_same_thread=False)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exception):
    db = g.pop("db", None)
    if db:
        db.close()


def init_db():
    db = sqlite3.connect(app.config["DATABASE"])
    c = db.cursor()

    # USERS
    c.execute("""
    CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL
    )
    """)

    # TICKET TYPES
    c.execute("""
    CREATE TABLE IF NOT EXISTS ticket_types (
        ticket_id INTEGER PRIMARY KEY AUTOINCREMENT,
        type TEXT NOT NULL,
        cost INTEGER NOT NULL
    )
    """)

    # Insert ticket types only once
    c.execute("SELECT COUNT(*) FROM ticket_types")
    if c.fetchone()[0] == 0:
        c.executemany("""
            INSERT INTO ticket_types (type, cost)
            VALUES (?, ?)
        """, [
            ("Adult", 20),
            ("Child", 10),
            ("Student", 15),
            ("Carer", 0),
            ("Concession", 8),
            ("Under 3", 0),
            ("Guidebook", 5)
        ])

    # HOTEL BOOKINGS
    c.execute("""
    CREATE TABLE IF NOT EXISTS hotel_bookings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        checkin TEXT,
        checkout TEXT,
        rooms INTEGER,
        FOREIGN KEY(user_id) REFERENCES users(user_id)
    )
    """)

    # NORMAL TICKET BOOKINGS
    c.execute("""
    CREATE TABLE IF NOT EXISTS bookings (
        booking_id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        ticket_id INTEGER,
        people INTEGER,
        date TEXT,
        FOREIGN KEY(user_id) REFERENCES users(user_id),
        FOREIGN KEY(ticket_id) REFERENCES ticket_types(ticket_id)
    )
    """)

    db.commit()
    db.close()


# ─────────────────────────────────────────────
# ROUTES
# ─────────────────────────────────────────────

@app.route("/")
def start():
    return redirect("/login")


@app.route("/education")
def education():
    return render_template("education.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    db = get_db()
    c = db.cursor()

    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]

        c.execute("INSERT INTO users (username, password) VALUES (?, ?)", (username, password))
        db.commit()

        return redirect("/login")

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    db = get_db()
    c = db.cursor()

    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]

        result = c.execute(
            "SELECT user_id FROM users WHERE username=? AND password=?",
            (username, password)
        ).fetchone()

        if result:
            session["user_id"] = result["user_id"]
            return redirect("/home")

    return render_template("login.html")


@app.route("/home")
def dashboard():
    return render_template("home.html")


# ─────────────────────────────────────────────
# TICKET BOOKING
# ─────────────────────────────────────────────

@app.route("/booking", methods=["GET", "POST"])
def booking():
    if "user_id" not in session:
        return redirect("/login")

    db = get_db()
    c = db.cursor()

    if request.method == "POST":
        date = request.form["date"]

        # Get quantities
        fields = ["adults", "children", "students", "carer", "concession", "under3", "guidebook"]
        amounts = {f: int(request.form[f]) for f in fields}

        # Get prices
        c.execute("SELECT ticket_id, cost FROM ticket_types")
        prices = {row["ticket_id"]: row["cost"] for row in c.fetchall()}

        total_cost = 0

        # Assign ticket IDs 1-7 in the order matching insertion
        for ticket_id, qty in enumerate(amounts.values(), start=1):
            if qty > 0:
                price = prices[ticket_id]
                total_cost += qty * price

                c.execute(
                    "INSERT INTO bookings (user_id, ticket_id, people, date) VALUES (?, ?, ?, ?)",
                    (session["user_id"], ticket_id, qty, date)
                )

        db.commit()

        return render_template(
            "confirm.html",
            date=date,
            amount=amounts,
            prices=prices,
            cost=total_cost
        )

    return render_template("booking.html")


# ─────────────────────────────────────────────
# HOTEL BOOKING
# ─────────────────────────────────────────────

from datetime import datetime

@app.route("/hotel-booking", methods=["GET", "POST"])
def hotel_booking():
    if "user_id" not in session:
        return redirect("/login")

    if request.method == "POST":
        db = get_db()
        c = db.cursor()

        checkin = request.form["checkin"]
        checkout = request.form["checkout"]
        rooms = int(request.form["rooms"])

        # --- CALCULATE NIGHTS ---
        d1 = datetime.strptime(checkin, "%Y-%m-%d")
        d2 = datetime.strptime(checkout, "%Y-%m-%d")
        nights = (d2 - d1).days

        # prevent negative nights
        if nights < 1:
            nights = 1

        # --- COST: example £60/night/room ---
        price_per_night = 60
        cost = nights * rooms * price_per_night

        # store booking
        c.execute("""
            INSERT INTO hotel_bookings (user_id, checkin, checkout, rooms)
            VALUES (?, ?, ?, ?)
        """, (session["user_id"], checkin, checkout, rooms))

        db.commit()

        return render_template("hotel_confirm.html",
                               checkin=checkin,
                               checkout=checkout,
                               rooms=rooms,
                               nights=nights,
                               cost=cost)

    return render_template("hotel_booking.html")



# ─────────────────────────────────────────────
# MY BOOKINGS
# ─────────────────────────────────────────────

@app.route("/my-bookings")
def my_bookings():
    if "user_id" not in session:
        return redirect("/login")

    db = get_db()
    c = db.cursor()

    c.execute("""
        SELECT b.booking_id, b.date, b.people,
               t.type AS ticket_type, t.cost
        FROM bookings b
        JOIN ticket_types t ON b.ticket_id = t.ticket_id
        WHERE b.user_id = ?
        ORDER BY b.date DESC
    """, (session["user_id"],))

    bookings = c.fetchall()

    return render_template("bookings.html", bookings=bookings)


@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")

if __name__ == "__main__":
    init_db()
    app.run(debug=True)
