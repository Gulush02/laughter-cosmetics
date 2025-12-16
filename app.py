from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
import os

app = Flask(__name__)
app.secret_key = "change_this_to_a_random_secret_12345"

DB_NAME = "products.db"

def init_db():
    need_populate = not os.path.exists(DB_NAME)
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()

    c.execute("""
    CREATE TABLE IF NOT EXISTS products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        price REAL NOT NULL,
        image TEXT,
        category TEXT,
        description TEXT,
        discount_percent INTEGER DEFAULT 0
    );
    """)
    # köməkçi: endirimli qiymət hesabla
def discounted_price(price, discount):
    try:
        d = int(discount) if discount else 0
    except:
        d = 0
    return round(price * (100 - d) / 100, 2)


    # check column existence
    cols = [row[1] for row in c.execute("PRAGMA table_info(products)").fetchall()]
    if 'discount_percent' not in cols:
        try:
            c.execute("ALTER TABLE products ADD COLUMN discount_percent INTEGER DEFAULT 0;")
        except:
            pass

    c.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE,
        password TEXT
    );
    """)

    c.execute("""
    CREATE TABLE IF NOT EXISTS orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        customer_name TEXT,
        customer_email TEXT,
        total REAL
    );
    """)
    c.execute("""
    CREATE TABLE IF NOT EXISTS order_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        order_id INTEGER,
        product_id INTEGER,
        quantity INTEGER,
        price REAL
    );
    """)

    if need_populate:
        sample_data = [
            ("Velvet Rose Lipstick", 120.99, "/static/image/rose.jpg", "Matte", "Rich velvet finish.", 30),
            ("Shiny Gloss #24", 90.50, "/static/image/gloss.jpg", "Gloss", "High shine gloss.", 0),
            ("Matte Luxury Red", 150.00, "/static/image/red.jpg", "Matte", "Classic red matte.", 40),
        ]
        c.executemany(
            "INSERT INTO products (name, price, image, category, description, discount_percent) VALUES (?, ?, ?, ?, ?, ?)",
            sample_data
        )
        c.execute("INSERT OR IGNORE INTO users (username, password) VALUES (?, ?)", ("admin", "admin123"))
        conn.commit()
    conn.close()

def get_db_connection():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn

def discounted_price(price, discount):
    try:
        d = int(discount) if discount else 0
    except:
        d = 0
    return round(price * (100 - d) / 100, 2)

@app.route("/")
def index():
    q = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()
    minp = request.args.get("min", "")
    maxp = request.args.get("max", "")

    conn = get_db_connection()
    base_query = "SELECT * FROM products WHERE 1=1"
    params = []
    if q:
        base_query += " AND name LIKE ?"
        params.append(f"%{q}%")
    if category:
        base_query += " AND category = ?"
        params.append(category)
    if minp:
        try:
            base_query += " AND price >= ?"
            params.append(float(minp))
        except:
            pass
    if maxp:
        try:
            base_query += " AND price <= ?"
            params.append(float(maxp))
        except:
            pass

    products = conn.execute(base_query, params).fetchall()
    categories = conn.execute("SELECT DISTINCT category FROM products").fetchall()
    conn.close()
    return render_template("index.html", products=products, categories=categories, q=q, category=category, minp=minp, maxp=maxp, discounted_price=discounted_price)

@app.route("/product/<int:pid>")
def product_page(pid):
    conn = get_db_connection()
    p = conn.execute("SELECT * FROM products WHERE id = ?", (pid,)).fetchone()
    conn.close()
    if not p:
        return "Product not found", 404
    return render_template("product.html", p=p, discounted_price=discounted_price)

@app.route("/add_to_cart", methods=["POST"])
def add_to_cart():
    pid = request.form.get("product_id")
    qty = request.form.get("quantity", 1)
    try:
        pid = int(pid)
        qty = int(qty)
    except:
        flash("Invalid input.")
        return redirect(request.referrer or url_for("index"))

    cart = session.get("cart", {})
    cart[str(pid)] = cart.get(str(pid), 0) + qty
    session["cart"] = cart
    flash("Product added to cart.")
    return redirect(request.referrer or url_for("index"))

@app.route("/cart")
def view_cart():
    cart = session.get("cart", {})
    items = []
    total = 0.0
    if cart:
        conn = get_db_connection()
        for pid, qty in cart.items():
            p = conn.execute("SELECT * FROM products WHERE id = ?", (int(pid),)).fetchone()
            if p:
                line_total = discounted_price(p["price"], p["discount_percent"]) * qty
                items.append({"product": p, "qty": qty, "line_total": line_total})
                total += line_total
        conn.close()
    return render_template("cart.html", items=items, total=total, discounted_price=discounted_price)



@app.route("/checkout", methods=["GET","POST"])
def checkout():
    cart = session.get("cart", {})
    if not cart:
        flash("Your cart is empty.")
        return redirect(url_for("index"))
    conn = get_db_connection()
    items = []
    total = 0.0
    for pid, qty in cart.items():
        p = conn.execute("SELECT * FROM products WHERE id = ?", (int(pid),)).fetchone()
        if p:
            line_total = p["price"] * qty
            items.append({"product": p, "qty": qty, "line_total": line_total})
            total += line_total
    if request.method == "POST":
        name = request.form.get("name")
        email = request.form.get("email")
        if not name or not email:
            flash("Please enter name and email.")
            return redirect(url_for("checkout"))
        cur = conn.cursor()
        cur.execute("INSERT INTO orders (customer_name, customer_email, total) VALUES (?, ?, ?)", (name, email, total))
        order_id = cur.lastrowid
        for it in items:
            cur.execute("INSERT INTO order_items (order_id, product_id, quantity, price) VALUES (?, ?, ?, ?)",
                        (order_id, it["product"]["id"], it["qty"], it["product"]["price"]))
        conn.commit()
        conn.close()
        session.pop("cart", None)
        return redirect(url_for("success"))
    conn.close()
    return render_template("checkout.html", items=items, total=total)

@app.route("/success")
def success():
    return render_template("success.html")

@app.route("/admin", methods=["GET","POST"])
def admin():
    msg = ""
    if request.method == "POST":
        username = request.form.get("username")
        password = request.form.get("password")
        conn = get_db_connection()
        u = conn.execute("SELECT * FROM users WHERE username=? AND password=?", (username,password)).fetchone()
        conn.close()
        if u:
            session["admin"] = True
            return redirect(url_for("admin_products"))
        else:
            msg = "Invalid credentials"
    return render_template("admin.html", msg=msg)

# --- Admin Products (Add + List) ---
@app.route("/admin/products", methods=["GET","POST"])
def admin_products():
    if not session.get("admin"):
        return redirect(url_for("admin"))
    conn = get_db_connection()
    if request.method == "POST":
        name = request.form.get("name")
        try:
            price = float(request.form.get("price", 0))
        except:
            price = 0.0
        image = request.form.get("image")
        category = request.form.get("category", "")
        description = request.form.get("description", "")
        try:
            discount = int(request.form.get("discount_percent", 0))
        except:
            discount = 0
        conn.execute(
            "INSERT INTO products (name, price, image, category, description, discount_percent) VALUES (?, ?, ?, ?, ?, ?)",
            (name, price, image, category, description, discount)
        )
        conn.commit()
        flash("Product added.")
    products = conn.execute("SELECT * FROM products").fetchall()
    conn.close()
    return render_template("admin_products.html", products=products)

# --- Admin Delete Product ---
@app.route("/admin/delete/<int:pid>")
def admin_delete(pid):
    if not session.get("admin"):
        return redirect(url_for("admin"))
    conn = get_db_connection()
    conn.execute("DELETE FROM products WHERE id=?", (pid,))
    conn.commit()
    conn.close()
    flash("Product deleted.")
    return redirect(url_for("admin_products"))

# --- Admin Edit Product ---
@app.route("/admin/edit/<int:pid>", methods=["GET","POST"])
def admin_edit(pid):
    if not session.get("admin"):
        return redirect(url_for("admin"))
    conn = get_db_connection()
    product = conn.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
    if request.method == "POST":
        name = request.form.get("name")
        try:
            price = float(request.form.get("price", 0))
        except:
            price = 0.0
        image = request.form.get("image")
        category = request.form.get("category")
        description = request.form.get("description")
        try:
            discount = int(request.form.get("discount_percent", 0))
        except:
            discount = 0
        conn.execute("""
            UPDATE products SET name=?, price=?, image=?, category=?, description=?, discount_percent=? WHERE id=?
        """, (name, price, image, category, description, discount, pid))
        conn.commit()
        conn.close()
        flash("Product updated.")
        return redirect(url_for("admin_products"))
    conn.close()
    return render_template("admin_edit.html", p=product)

@app.route("/logout")
def logout():
    session.pop("admin", None)
    return redirect(url_for("index"))
# Update cart
@app.route("/update_cart", methods=["POST"])
def update_cart():
    cart = session.get("cart", {})
    for key, val in request.form.items():
        if key.startswith("qty_"):
            pid = key.split("_",1)[1]
            try:
                q = int(val)
                if q <= 0:
                    cart.pop(pid, None)
                else:
                    cart[pid] = q
            except:
                pass
        if key.startswith("remove_"):
            pid = key.split("_",1)[1]
            cart.pop(pid, None)
    session["cart"] = cart
    flash("Cart updated.")
    return redirect(url_for("view_cart"))

if __name__ == "__main__":
    init_db()
    app.run(debug=True)
