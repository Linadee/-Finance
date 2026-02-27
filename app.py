import os

from cs50 import SQL
from flask import Flask, flash, redirect, render_template, request, session
from flask_session import Session
from werkzeug.security import check_password_hash, generate_password_hash

from helpers import apology, login_required, lookup, usd

# Configure application
app = Flask(__name__)

# Custom filter
app.jinja_env.filters["usd"] = usd

# Configure session to use filesystem (instead of signed cookies)
app.config["SESSION_PERMANENT"] = False
app.config["SESSION_TYPE"] = "filesystem"
Session(app)

# Configure CS50 Library to use SQLite database
db = SQL("sqlite:///finance.db")


@app.after_request
def after_request(response):
    """Ensure responses aren't cached"""
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Expires"] = 0
    response.headers["Pragma"] = "no-cache"
    return response


@app.route("/")
@login_required
def index():
    """Show portfolio of stocks"""
    holdings = db.execute("""
         SELECT symbol,
         SUM(shares) AS shares
         FROM transactions
         WHERE user_id = ?
         GROUP BY symbol
         HAVING shares > 0""",
                          session["user_id"])

    portfolio = []

    for row in holdings:
        stock = lookup(row["symbol"])

        if stock is None:
            continue

        stock_dict = {
            "symbol": row["symbol"],
            "name": stock["name"],
            "price": stock["price"],
            "shares": row["shares"],
            "total": stock["price"] * row["shares"]
        }
        portfolio.append(stock_dict)

# total stock and total value then add to cash. ;P
    stock_totalvalue = 0

    for row in portfolio:
        stock_totalvalue += row["price"] * row["shares"]

    cash = db.execute("SELECT cash FROM users WHERE id = ?", session["user_id"])[0]["cash"]
    user_totalvalue = stock_totalvalue + cash

    return render_template("index.html", portfolio=portfolio, cash=int(cash), total=user_totalvalue)


@app.route("/buy", methods=["GET", "POST"])
@login_required
def buy():
    """Buy shares of stock"""
    if request.method == "GET":
        return render_template("buy.html")
    else:
        symbol = request.form.get("symbol").strip().upper()
        shares = request.form.get("shares")
        # checking for user input
        if not symbol:
            return apology("must provide a symbol", 400)
        # checking for valid user input
        # use lookup and check stock
        stock = lookup(symbol)
        if not stock:
            return apology("invalid symbol", 400)

        price = stock["price"]

        # validating shares
        if not shares:
            return apology("must provide a number of shares", 400)
            # turning shares string into an integer.tries for operations that can crash
        try:
            shares = int(shares)
        except ValueError:
            return apology("shares must be an integer", 400)

        if shares <= 0:
            return apology("enter a positive number of shares", 400)
        rows = db.execute("SELECT cash FROM users WHERE id = ? ", session["user_id"])
        cash = rows[0]["cash"]

        total_cost = price * shares

        if cash < total_cost:
            return apology("not enough cash", 400)

        # updating cash after deduction
        db.execute("UPDATE users SET cash = cash - ? WHERE id = ?",
                   total_cost,
                   session["user_id"])

        db.execute("INSERT INTO transactions (user_id, symbol, shares, share_price) VALUES (?, ?, ?, ?)",
                   session["user_id"],
                   symbol.upper(),
                   shares,
                   price)

        return redirect("/")


@app.route("/history")
@login_required
def history():
    """Show history of transactions"""
    transactions = db.execute("""SELECT symbol, shares, share_price, transaction_time
                              FROM transactions
                              WHERE user_id = ?
                              ORDER BY transaction_time DESC""",
                              session["user_id"])

    return render_template("history.html", transactions=transactions)


@app.route("/login", methods=["GET", "POST"])
def login():
    """Log user in"""

    # Forget any user_id
    session.clear()

    # User reached route via POST (as by submitting a form via POST)
    if request.method == "POST":
        # Ensure username was submitted
        if not request.form.get("username"):
            return apology("must provide username", 403)

        # Ensure password was submitted
        elif not request.form.get("password"):
            return apology("must provide password", 403)

        # Query database for username
        rows = db.execute(
            "SELECT * FROM users WHERE username = ?", request.form.get("username")
        )

        # Ensure username exists and password is correct
        if len(rows) != 1 or not check_password_hash(
            rows[0]["hash"], request.form.get("password")
        ):
            return apology("invalid username and/or password", 403)

        # Remember which user has logged in
        session["user_id"] = rows[0]["id"]
        # Redirect user to home page
        return redirect("/")

    # User reached route via GET (as by clicking a link or via redirect)
    else:
        return render_template("login.html")


@app.route("/logout")
def logout():
    """Log user out"""

    # Forget any user_id
    session.clear()

    # Redirect user to login form
    return redirect("/")


@app.route("/quote", methods=["GET", "POST"])
@login_required
def quote():
    """Get stock quote."""
    if request.method == "GET":
        return render_template("quote.html")

    elif request.method == "POST":
        symbol = request.form.get("symbol")
        if not symbol:
            return apology("Must enter a symbol", 400)

        stock = lookup(symbol)

        if stock is None:
            return apology("invalid symbol", 400)

        return render_template("quoted.html", stock=stock)


@app.route("/register", methods=["GET", "POST"])
def register():
    """Register user"""

    if request.method == "POST":
        # get form data
        username = request.form.get("username")
        password = request.form.get("password")
        confirmation = request.form.get("confirmation")

        if not username:
            return apology("must provide a username", 400)

        if not password:
            return apology("must provide a password", 400)

        if password != confirmation:
            return apology("passwords must match", 400)

        # Query database for username and check if it exists
        rows = db.execute(
            "SELECT * FROM users WHERE username = ?", username)
        if len(rows) != 0:
            return apology("username already exists", 400)
        # hash passwored and sote un and pw into db
        hash_pw = generate_password_hash(password)
        db.execute(
            "INSERT INTO users (username, hash) VALUES(?,?)", username, hash_pw)
        return redirect("/login")
    else:
        return render_template("register.html")


@app.route("/sell", methods=["GET", "POST"])
@login_required
def sell():
    """Sell shares of stock"""
    if request.method == "POST":

        symbol = request.form.get("symbol")
        shares = request.form.get("shares")

        if not symbol:
            return apology("Please select a stock symbol", 400)
        if not shares or not shares.isdigit() or int(shares) <= 0:  # validate that it is an integer and positive number and a share
            return apology("Please select a valid number of stocks to sell", 400)
        shares = int(shares)

        owned = db.execute("""SELECT SUM(shares) AS total_shares
                       FROM transactions
                       WHERE user_id = ? AND symbol = ?
                       GROUP BY symbol
                       """,
                           session["user_id"], symbol)  # two placeholders/two values.

        if len(owned) == 0 or owned[0]["total_shares"] < shares:
            return apology("Not enough shares to sell", 400)

        stock = lookup(symbol)
        if stock is None:
            return apology("invalid symbol")

        price = stock["price"]
        total_sale = price * shares

        user = db.execute("""SELECT cash
                            FROM users
                            WHERE id = ? """,
                          session["user_id"])
        current_cash = user[0]["cash"]  # need to extract the number from dictionary returned by db

        new_cash = current_cash + total_sale

        db.execute("""UPDATE users
                SET cash = ?
                WHERE id = ?""",
                   new_cash, session["user_id"])

        db.execute("""INSERT
                INTO transactions(user_id, symbol, shares, share_price)
                VALUES(? ,? ,?, ?)
                """,
                   session["user_id"], symbol, -shares, price)

        return redirect("/")

    else:
        symbols = db.execute(
            """SELECT symbol
        FROM transactions
        WHERE user_id = ?
        GROUP BY symbol
        HAVING SUM(shares) > 0 """,
            session["user_id"])

        return render_template("sell.html", symbols=symbols)
