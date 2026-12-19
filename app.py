
from flask import (
    Flask, render_template, request,
    redirect, url_for, flash, session
)

from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)

from functools import wraps
from config import get_db_connection

app = Flask(__name__)
app.secret_key = "shopeasy_development_key"


# =====================================
# ADMIN ACCESS PROTECTION
# =====================================

def admin_required(f):

    @wraps(f)
    def decorated_function(*args, **kwargs):

        if 'user_id' not in session:
            return redirect(url_for('login'))

        db = get_db_connection()
        cursor = db.cursor()

        try:
            cursor.execute(
                "SELECT role FROM users WHERE id = %s",
                (session['user_id'],)
            )
            user = cursor.fetchone()

        finally:
            cursor.close()
            db.close()

        if not user or user['role'] != 'admin':
            return "Access Denied! Admin Only.", 403

        return f(*args, **kwargs)

    return decorated_function


# =====================================
# HOME PAGE
# =====================================

@app.route('/')
def home():

    search = request.args.get('q', '')

    db = get_db_connection()
    cursor = db.cursor()

    try:
        if search:
            cursor.execute(
                "SELECT * FROM products WHERE name LIKE %s",
                ('%' + search + '%',)
            )
        else:
            cursor.execute("SELECT * FROM products")

        products = cursor.fetchall()

    finally:
        cursor.close()
        db.close()

    return render_template('index.html', products=products)


# =====================================
# REGISTER
# =====================================

@app.route('/register', methods=['GET', 'POST'])
def register():

    if request.method == 'POST':

        name = request.form['name'].strip()
        email = request.form['email'].strip().lower()
        password = request.form['password']
        confirm_password = request.form['confirm_password']

        if not name or not email or not password:
            return render_template(
                'register.html',
                error="All fields are required!"
            )

        if len(password) < 8:
            return render_template(
                'register.html',
                error="Password must be at least 8 characters!"
            )

        if password != confirm_password:
            return render_template(
                'register.html',
                error="Passwords do not match!"
            )

        db = get_db_connection()
        cursor = db.cursor()

        try:
            cursor.execute(
                "SELECT id FROM users WHERE email = %s",
                (email,)
            )

            if cursor.fetchone():
                return render_template(
                    'register.html',
                    error="Email already registered!"
                )

            hashed_password = generate_password_hash(password)

            cursor.execute(
                """INSERT INTO users (name, email, password)
                VALUES (%s, %s, %s)""",
                (name, email, hashed_password)
            )

            db.commit()

            return render_template(
                'register.html',
                success="Registration Successful!"
            )

        finally:
            cursor.close()
            db.close()

    return render_template('register.html')


# =====================================
# LOGIN
# =====================================

@app.route('/login', methods=['GET', 'POST'])
def login():

    if request.method == 'POST':

        email = request.form['email'].strip().lower()
        password = request.form['password']

        db = get_db_connection()
        cursor = db.cursor()

        try:
            cursor.execute(
                "SELECT * FROM users WHERE email = %s",
                (email,)
            )

            user = cursor.fetchone()

            if user and check_password_hash(
                user['password'], password
            ):

                session['user_id'] = user['id']
                session['user_name'] = user['name']
                session['user_email'] = user['email']

                flash("Login Successful!", "success")

                if user.get('role') == 'admin':
                    return redirect(url_for('admin_dashboard'))

                return redirect(url_for('dashboard'))

            return render_template(
                'login.html',
                error="Invalid Email or Password!"
            )

        finally:
            cursor.close()
            db.close()

    return render_template('login.html')


# =====================================
# USER DASHBOARD
# =====================================

@app.route('/dashboard')
def dashboard():

    if 'user_id' not in session:
        return redirect(url_for('login'))

    return render_template(
        'dashboard.html',
        name=session['user_name'],
        email=session['user_email']
    )


# =====================================
# LOGOUT
# =====================================

@app.route('/logout')
def logout():

    session.clear()
    flash("Logged out successfully!", "success")

    return redirect(url_for('login'))


# =====================================
# PRODUCT DETAILS
# =====================================

@app.route('/product/<int:product_id>')
def product_details(product_id):

    db = get_db_connection()
    cursor = db.cursor()

    try:
        cursor.execute(
            "SELECT * FROM products WHERE id = %s",
            (product_id,)
        )

        product = cursor.fetchone()

    finally:
        cursor.close()
        db.close()

    if not product:
        return "Product Not Found", 404

    return render_template(
        'product_details.html',
        product=product
    )


# =====================================
# ADD TO CART
# =====================================

@app.route('/add_to_cart/<int:product_id>', methods=['POST'])
def add_to_cart(product_id):

    if 'user_id' not in session:
        flash("Please login first!", "warning")
        return redirect(url_for('login'))

    try:
        quantity = int(request.form.get('quantity', 1))
    except (TypeError, ValueError):
        flash("Invalid quantity!", "danger")
        return redirect(url_for(
            'product_details',
            product_id=product_id
        ))

    if quantity < 1:
        flash("Invalid quantity!", "danger")
        return redirect(url_for(
            'product_details',
            product_id=product_id
        ))

    db = get_db_connection()
    cursor = db.cursor()

    try:
        cursor.execute(
            "SELECT id, stock FROM products WHERE id = %s",
            (product_id,)
        )

        product = cursor.fetchone()

        if not product:
            return "Product Not Found", 404

        if quantity > product['stock']:
            flash("Not enough stock!", "danger")
            return redirect(url_for(
                'product_details',
                product_id=product_id
            ))

        cursor.execute(
            """SELECT id, quantity FROM cart
            WHERE user_id = %s AND product_id = %s""",
            (session['user_id'], product_id)
        )

        cart_item = cursor.fetchone()

        if cart_item:

            new_quantity = cart_item['quantity'] + quantity

            if new_quantity > product['stock']:
                flash("Requested quantity exceeds stock!", "danger")
                return redirect(url_for(
                    'product_details',
                    product_id=product_id
                ))

            cursor.execute(
                "UPDATE cart SET quantity = %s WHERE id = %s",
                (new_quantity, cart_item['id'])
            )

        else:

            cursor.execute(
                """INSERT INTO cart (user_id, product_id, quantity)
                VALUES (%s, %s, %s)""",
                (session['user_id'], product_id, quantity)
            )

        db.commit()

        flash("Product added to cart!", "success")

    finally:
        cursor.close()
        db.close()

    return redirect(url_for('view_cart'))


# =====================================
# VIEW CART
# =====================================

@app.route('/cart')
def view_cart():

    if 'user_id' not in session:
        return redirect(url_for('login'))

    db = get_db_connection()
    cursor = db.cursor()

    try:
        cursor.execute(
            """
            SELECT
                cart.id AS cart_id,
                products.id AS product_id,
                products.name,
                products.price,
                products.image,
                products.stock,
                cart.quantity,
                (products.price * cart.quantity) AS subtotal
            FROM cart
            JOIN products ON cart.product_id = products.id
            WHERE cart.user_id = %s
            """,
            (session['user_id'],)
        )

        cart_items = cursor.fetchall()

        total = sum(
            float(item['subtotal']) for item in cart_items
        )

    finally:
        cursor.close()
        db.close()

    return render_template(
        'cart.html',
        cart_items=cart_items,
        total=total
    )


# =====================================
# ADD PRODUCT
# =====================================

@app.route('/admin/add_product', methods=['GET', 'POST'])
@admin_required
def add_product():

    if request.method == 'POST':

        name = request.form['name'].strip()
        description = request.form['description'].strip()
        price = request.form['price']
        image = request.form['image'].strip()
        stock = request.form['stock']

        try:
            price = float(price)
            stock = int(stock)

            if not name or price <= 0 or stock < 0:
                raise ValueError

        except (ValueError, TypeError):
            return render_template(
                'add_product.html',
                error="Enter valid product details!"
            )

        db = get_db_connection()
        cursor = db.cursor()

        try:
            cursor.execute(
                """INSERT INTO products
                (name, description, price, image, stock)
                VALUES (%s, %s, %s, %s, %s)""",
                (name, description, price, image, stock)
            )

            db.commit()

        finally:
            cursor.close()
            db.close()

        flash("Product added successfully!", "success")
        return redirect(url_for('admin_dashboard'))

    return render_template('add_product.html')


# =====================================
# EDIT PRODUCT
# =====================================

@app.route('/admin/edit_product/<int:product_id>',
        methods=['GET', 'POST'])
@admin_required
def edit_product(product_id):

    db = get_db_connection()
    cursor = db.cursor()

    try:
        if request.method == 'POST':

            name = request.form['name'].strip()
            description = request.form['description'].strip()
            image = request.form['image'].strip()

            try:
                price = float(request.form['price'])
                stock = int(request.form['stock'])

                if not name or price <= 0 or stock < 0:
                    raise ValueError

            except (ValueError, TypeError):
                cursor.execute(
                    "SELECT * FROM products WHERE id = %s",
                    (product_id,)
                )
                product = cursor.fetchone()

                return render_template(
                    'edit_product.html',
                    product=product,
                    error="Enter valid product details!"
                )

            cursor.execute(
                """UPDATE products
                SET name = %s, description = %s,
                    price = %s, image = %s, stock = %s
                WHERE id = %s""",
                (name, description, price, image, stock, product_id)
            )

            db.commit()

            flash("Product updated successfully!", "success")
            return redirect(url_for('admin_dashboard'))

        cursor.execute(
            "SELECT * FROM products WHERE id = %s",
            (product_id,)
        )

        product = cursor.fetchone()

    finally:
        cursor.close()
        db.close()

    if not product:
        return "Product Not Found", 404

    return render_template(
        'edit_product.html',
        product=product
    )


# =====================================
# DELETE PRODUCT
# =====================================

@app.route('/admin/delete_product/<int:product_id>',
        methods=['POST'])
@admin_required
def delete_product(product_id):

    db = get_db_connection()
    cursor = db.cursor()

    try:
        cursor.execute(
            "DELETE FROM products WHERE id = %s",
            (product_id,)
        )

        db.commit()

    except Exception:
        db.rollback()
        flash(
            "Product cannot be deleted because it may be used in a cart or order.",
            "danger"
        )

    else:
        flash("Product deleted successfully!", "success")

    finally:
        cursor.close()
        db.close()

    return redirect(url_for('admin_dashboard'))


# =====================================
# RUN APPLICATION
# =====================================

if __name__ == '__main__':
    app.run(debug=True)
