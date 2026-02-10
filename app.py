from flask import Flask, render_template,request,redirect,url_for,session,flash,jsonify
from database import db
from flask_mail import Mail, Message
import random
from itsdangerous import URLSafeTimedSerializer, SignatureExpired
from datetime import datetime, timedelta
import bcrypt
import razorpay


app = Flask(__name__)
app.secret_key = 'xyz'

s=URLSafeTimedSerializer(app.secret_key)

RAZORPAY_KEY_ID = "rzp_test_bcP0kx0UIaUrhL"
RAZORPAY_KEY_SECRET = "FjLfZEeDSpr0u73pcSp0Yiqy"

razorpay_client = razorpay.Client(auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET))


app.config['MAIL_SERVER'] = 'smtp.gmail.com'
app.config['MAIL_PORT'] = 587
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USE_SSL'] = False
app.config['MAIL_USERNAME'] = 'saicharan12.chavali@gmail.com'
app.config['MAIL_PASSWORD'] = 'cuot ulxo trtd mney'  
app.config['MAIL_DEFAULT_SENDER'] = 'saicharan12.chavali@gmail.com'


mail = Mail(app)

def generate_otp():
    # print('generate_otp called.......')
    return str(random.randint(100000, 999999))

def send_otp_email(name, email, otp):
    print('send_otp_email called.......')
    try:
        msg = Message('OTP for Verification', recipients=[email])
        msg.body = f"Hello {name}!\nYour OTP is: {otp}"
        mail.send(msg)
        return True
    except Exception as e:
        print("Error sending email:", e)
        return False
    
@app.route('/')
def dashboard():
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT * FROM products")
    products = cursor.fetchall()

    user_id = session.get('user_id')
    favorite_ids = []

    if user_id:
        cursor.execute("SELECT product_id FROM wishlist WHERE user_id = %s", (user_id,))
        favorite_ids = [row['product_id'] for row in cursor.fetchall()]

    return render_template('dashboard.html', products=products, favorite_ids=favorite_ids)

@app.route('/home')
def home():
    if 'username' in session:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/checkout/<int:product_id>', methods=['GET', 'POST'])
def checkout(product_id):
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT * FROM products WHERE id = %s", (product_id,))
    product = cursor.fetchone()

    if not product:
        return "Product not found", 404  

    print("Fetched product:", product)
    if request.method == 'POST':
        address = request.form.get('address')
        city = request.form.get('city')
        state = request.form.get('state')
        pin_code = request.form.get('pin_code')
        full_address = f"{address}, {city}, {state}, {pin_code}"
        order_date = datetime.now()
        delivery_date = order_date + timedelta(days=5)

        if 'user_id' not in session:
            return redirect(url_for('login'))
        
        cursor.execute("""
            INSERT INTO orders (user_id, product_id, quantity, total_price, address, order_date, delivery_date, status, payment_mode)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (session['user_id'], product_id, 1, product['price'], full_address, order_date, delivery_date, 'Processing', 'Pending'))

        db.commit()

        order_id = cursor.lastrowid
        
        return redirect(url_for('orders', order_id=order_id))

        
    return render_template('checkout.html', product=product)

@app.route('/orders/<int:order_id>')
def orders(order_id):
    cursor = db.cursor(dictionary=True)
    
    cursor.execute("SELECT * FROM orders WHERE id = %s", (order_id,))
    order = cursor.fetchone()

    if not order:
        flash("Order not found!", "danger")
        return redirect(url_for('home'))
    
    cursor.execute("SELECT * FROM products WHERE id = %s", (order['product_id'],))
    product = cursor.fetchone()

    print("*************",order,product)
    
    cursor.close()

    return render_template('orders.html', order=order, product=product)

@app.route('/favorites')
def favorites():
    cursor = db.cursor(dictionary=True)
    user_id = session.get('user_id')
    if not user_id:
        return redirect(url_for('login'))
    cursor.execute("""
        SELECT p.*, f.*
        FROM wishlist f
        JOIN products p ON f.product_id = p.id
        WHERE f.user_id = %s
    """, (user_id,))    
    favorites = cursor.fetchall()
    print(favorites,'favorites***********')
    return render_template('favorites.html', favorites=favorites)



@app.route('/add_favorite/<int:product_id>')
def add_favorite(product_id):
    user_id = session.get('user_id')
    if not user_id:
        return redirect(url_for('login'))
    cursor = db.cursor()
    cursor.execute("SELECT 1 FROM wishlist WHERE user_id=%s AND product_id=%s", (user_id, product_id))
    exists = cursor.fetchone()
    if not exists:
        cursor.execute("INSERT INTO wishlist (user_id, product_id) VALUES (%s, %s)", (user_id, product_id))
    db.commit()

    return redirect(url_for('dashboard'))


@app.route('/remove_favorite/<int:product_id>')
def remove_favorite(product_id):
    user_id = session.get('user_id')
    if not user_id:
        return redirect(url_for('login'))

    cursor = db.cursor()
    cursor.execute("DELETE FROM wishlist WHERE user_id=%s AND product_id=%s", (user_id, product_id))
    db.commit()
    return redirect(url_for('dashboard'))


@app.route('/add_to_cart/<int:product_id>', methods=['POST'])
def add_to_cart(product_id):
     user_id = session.get('user_id')
     if not user_id:
         return jsonify({'error': 'Unauthorized'}), 401

     cursor = db.cursor()
     cursor.execute("SELECT quantity FROM cart WHERE user_id=%s AND product_id=%s", (user_id, product_id))
     existing = cursor.fetchone()
     if existing:
         cursor.execute(
             "UPDATE cart SET quantity = quantity + 1 WHERE user_id=%s AND product_id=%s",
             (user_id, product_id)
         )
     else:
         
         cursor.execute(
             "INSERT INTO cart (user_id, product_id, quantity) VALUES (%s, %s, 1)",
             (user_id, product_id)
         )
     db.commit()
     return jsonify({'success': True})



@app.route('/payment/<int:order_id>')
def payment(order_id):
    # Fetch order from database
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT * FROM orders WHERE id = %s", (order_id,))
    order = cursor.fetchone()

    if not order:
        return "Order not found", 404

    # Fetch product details for this order
    cursor.execute("SELECT * FROM products WHERE id = %s", (order['product_id'],))
    product = cursor.fetchone()
    
    cursor.close()

    if not product:
        return "Product not found", 404

    amount = int(product['price']) * 100  # Razorpay expects amount in paise (INR)

    # Create a Razorpay order
    razorpay_order = razorpay_client.order.create({
        "amount": amount,
        "currency": "INR",
        "payment_capture": "1"
    })

    # Store Razorpay Order ID in session or DB (optional)
    order['razorpay_order_id'] = razorpay_order['id']

    return render_template('payment.html', order=order, product=product, razorpay_order_id=razorpay_order['id'], razorpay_key=RAZORPAY_KEY_ID)


@app.route('/payment_success/<int:order_id>', methods=['POST'])
def payment_success(order_id):
    cursor = db.cursor(dictionary=True)

    # Fetch the order from the database
    cursor.execute("SELECT * FROM orders WHERE id = %s", (order_id,))
    order = cursor.fetchone()

    if not order:
        return "Order not found", 404

    # Fetch product details for the order
    cursor.execute("SELECT * FROM products WHERE id = %s", (order['product_id'],))
    product = cursor.fetchone()

    if not product:
        return "Product not found", 404

    payment_id = request.form.get("razorpay_payment_id")
    razorpay_order_id = request.form.get("razorpay_order_id")
    signature = request.form.get("razorpay_signature")

    print("Received Payment ID:", payment_id)
    print("Received Order ID:", razorpay_order_id)
    print("Received Signature:", signature)

    if not payment_id or not razorpay_order_id or not signature:
        return "Missing payment details", 400

    params_dict = {
        'razorpay_order_id': razorpay_order_id,
        'razorpay_payment_id': payment_id,
        'razorpay_signature': signature
    }

    try:
        razorpay_client.utility.verify_payment_signature(params_dict)
        cursor.execute(
            """
            UPDATE orders 
            SET status = %s, payment_status = %s, payment_mode = %s
            WHERE id = %s
            """, 
            ("Processing", "Completed", "Razorpay", order_id)
        )

        cursor.close()

        return render_template('payment_success.html', order=order, product=product)
    
    except razorpay.errors.SignatureVerificationError:
        return "Payment verification failed", 400




    

@app.route('/product/<int:product_id>')
def product_detail(product_id):
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT * FROM Products WHERE id = %s", (product_id,))
    product = cursor.fetchone()
    if not product:
        return "Product not found", 404
    return render_template('product_detail.html', product=product)
    

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        hashed_password =bcrypt.hashpw(password.encode('utf-8'),bcrypt.gensalt()).decode('utf-8')

        cursor = db.cursor()
        cursor.execute("INSERT INTO users (username, email, password) VALUES (%s, %s, %s)", (username, email, hashed_password))
        db.commit()
        return redirect(url_for('login'))
    
    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')

        cursor = db.cursor()
        cursor.execute("SELECT id, username, password FROM users WHERE email=%s", (email,))
        user = cursor.fetchone()

        if user and bcrypt.checkpw(password.encode('utf-8'),user[2].encode('utf-8')):
            session['user_id'] = user[0]
            session['username'] = user[1]
            otp = generate_otp()
            session['otp']= otp
            if send_otp_email(user[1], email, otp):
                return redirect(url_for('verify'))
        else:
            return render_template('login.html', error='Invalid login credentials')

    return render_template('login.html')


@app.route('/verify', methods=['GET', 'POST'])
def verify():
    # error = request.args.get('error')

    if request.method == 'POST':
        entered_otp = request.form.get('otp')

        if 'otp' in session and session['otp'] == entered_otp:
            del session['otp']
            return redirect(url_for('dashboard'))
        else:
            return render_template('verify.html', error="Invalid OTP, please try again.")

    return render_template('verify.html')


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))


@app.route('/forgotpassword', methods=['GET', 'POST'])
def forgotpassword():
    if request.method == 'POST':
        email = request.form.get('email')
        cursor = db.cursor()
        cursor.execute("SELECT username FROM users WHERE email=%s ", (email,))
        user = cursor.fetchone()
        if user:
            session['email']= email
            token = s.dumps(email, salt='password-reset-salt')
            reset_url = url_for('resetpassword', token = token, _external = True)

            msg = Message('password reset request', recipients=[email])
            msg.body =f'click the link to reset the password: {reset_url} \n\n This link will expire in 1 hour.'
            mail.send(msg)

            return render_template('forgotpassword.html', error="link sent to your email, please check")
        return render_template('forgotpassword.html', error="Email not registered")
    return render_template('forgotpassword.html')

@app.route('/resetpassword/<token>', methods=['GET', 'POST'])
def resetpassword(token):
    try:
        email = s.loads(token, salt='password-reset-salt', max_age=3600)
    except SignatureExpired:
        return render_template('resetpassword.html', message="Token expired. Request a new link.", message_type="error")

    if request.method == 'POST':
        password = request.form.get('password')
        confirmpassword = request.form.get('confirmpassword')
        if password == confirmpassword:
            email = session.get('email')
            if email:
                cursor = db.cursor()
                hashed_password = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())
                cursor.execute("UPDATE users SET password=%s WHERE email=%s", (hashed_password, email))
                db.commit()
                session.pop('email', None)
                return redirect(url_for('login'))
        else:
            return render_template('resetpassword.html', error="Passwords do not match")

    return render_template('resetpassword.html')

@app.route('/my_orders', methods=['GET'])
def my_orders():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    user_id = session['user_id']
    cursor = db.cursor(dictionary=True)

    # Fetch all orders for the current user
    cursor.execute("""
        SELECT o.*, p.name AS product_name, p.image AS product_image
        FROM orders o
        JOIN products p ON o.product_id = p.id
        WHERE o.user_id = %s
        ORDER BY o.order_date DESC
    """, (user_id,))
    
    orders = cursor.fetchall()
    cursor.close()

    return render_template('orders_list.html', orders=orders)





if __name__=='__main__':
    app.run(debug=True)


