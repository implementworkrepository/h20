from flask import Flask, request, jsonify, make_response
from flask_sqlalchemy import SQLAlchemy
from flask_cors import CORS
from werkzeug.security import generate_password_hash, check_password_hash
from apscheduler.schedulers.background import BackgroundScheduler
from datetime import datetime, timedelta
import jwt
import functools
import os


from flask_cors import CORS

app = Flask(__name__)

CORS(app)  # Allow all origins for testing

# ✅ Absolute path — PythonAnywhere safe
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///service.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SECRET_KEY'] = 'your-secret-key-here'  # Change in production!
app.config['JWT_SECRET'] = 'jwt-secret-key'        # Use a strong key

db = SQLAlchemy(app)
CORS(app, supports_credentials=True)  # Allow React frontend

# ------------------------
# DATABASE MODELS (unchanged)
# ------------------------
@app.route('/')
def home():
    return "Server is running!"

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100))
    phone = db.Column(db.String(20), unique=True)
    address = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Admin(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    name = db.Column(db.String(100))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)

    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))

    product_name = db.Column(db.String(100))

    purchase_date = db.Column(db.Date)
    last_maintenance = db.Column(db.Date)

    # Sediment Levels
    sediment_level_1 = db.Column(db.String(50))
    sediment_level_2 = db.Column(db.String(50))
    sediment_level_3 = db.Column(db.String(50))
    sediment_level_4 = db.Column(db.String(50))
    sediment_level_5 = db.Column(db.String(50))

    # AMC
    amc_type = db.Column(db.String(20))
    amc_end_date = db.Column(db.Date)

    notes = db.Column(db.String(200))

    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    user = db.relationship('User', backref='products')

class Booking(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=True)  # optional for general bookings

    user_name = db.Column(db.String(100))
    phone = db.Column(db.String(20))
    address = db.Column(db.String(200))
    
    category = db.Column(db.String(50))
    problem = db.Column(db.String(200))
    service_type = db.Column(db.String(50))
    
    service_date = db.Column(db.Date)
    booking_date = db.Column(db.Date, default=lambda: datetime.utcnow().date())
    booking_time = db.Column(db.Time, default=lambda: datetime.utcnow().time())
    service_time = db.Column(db.Time, nullable=True)
    
    status = db.Column(db.String(50), default="Pending")
    admin_message = db.Column(db.String(200))
    next_amc_date = db.Column(db.Date)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    user = db.relationship('User', backref='bookings')
    product = db.relationship('Product', backref='bookings')  # optional link to product




class Message(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    message_text = db.Column(db.String(500))
    sent_to_all = db.Column(db.Boolean, default=False)
    sent_date = db.Column(db.DateTime, default=datetime.utcnow)
    admin_id = db.Column(db.Integer, db.ForeignKey('admin.id'))


    user = db.relationship('User', backref='messages')
    admin = db.relationship('Admin', backref='messages')

with app.app_context():
    db.create_all()
    if not Admin.query.filter_by(username='admin').first():
        default_admin = Admin(username='admin', name='Super Admin')
        default_admin.set_password('admin12345')
        db.session.add(default_admin)
        db.session.commit()
        print("Default admin created - Username: admin, Password: admin12345")

# ------------------------
# JWT HELPERS
# ------------------------

def generate_token(user_id, user_type):
    payload = {
        'user_id': user_id,
        'user_type': user_type,
        'exp': datetime.utcnow() + timedelta(days=1)
    }
    token = jwt.encode(payload, app.config['JWT_SECRET'], algorithm='HS256')
    # PyJWT returns str in v2+, but just in case:
    if isinstance(token, bytes):
        token = token.decode('utf-8')
    return token


def verify_token(token):
    try:
        payload = jwt.decode(token, app.config['JWT_SECRET'], algorithms=['HS256'])
        return payload
    except jwt.ExpiredSignatureError:
        return None
    except jwt.InvalidTokenError:
        return None


def token_required(f):
    @functools.wraps(f)
    def decorated(*args, **kwargs):
        token = request.headers.get('Authorization')
        if not token:
            return jsonify({'message': 'Token missing'}), 401
        token = token.split(' ')[1] if token.startswith('Bearer ') else token
        payload = verify_token(token)
        if not payload:
            return jsonify({'message': 'Invalid or expired token'}), 401
        request.user = payload
        return f(*args, **kwargs)
    return decorated

# ------------------------
# AMC REMINDER SCHEDULER (unchanged)
# ------------------------

def check_amc():
    with app.app_context():
        today = datetime.today().date()
        products = Product.query.filter(Product.amc_end_date == today).all()
        for p in products:
            print(f"AMC Expiry Reminder: Product '{p.product_name}' for {p.user.name} (Phone: {p.phone})")
        amc_bookings = Booking.query.filter(
            Booking.service_type == "AMC",
            Booking.next_amc_date == today
        ).all()
        for b in amc_bookings:
            print(f"Service Reminder: AMC service due today for {b.user_name} (Phone: {b.phone})")

scheduler = BackgroundScheduler()
scheduler.add_job(func=check_amc, trigger="interval", days=1)
scheduler.start()

# ------------------------
# API ROUTES
# ------------------------

# ----- Customer Authentication -----
@app.route('/api/customer/login', methods=['POST'])
def customer_login():
    data = request.get_json()
    phone = data.get('phone')
    user = User.query.filter_by(phone=phone).first()
    if user:
        token = generate_token(user.id, 'customer')
        return jsonify({
            'token': token,
            'user': {
                'id': user.id,
                'name': user.name,
                'phone': user.phone,
                'address': user.address
            }
        })
    else:
        return jsonify({'message': 'User not found'}), 404

# ----- Customer Protected Endpoints -----
@app.route('/api/customer/dashboard', methods=['GET'])
@token_required
def customer_dashboard():
    if request.user['user_type'] != 'customer':
        return jsonify({'message': 'Unauthorized'}), 403

    user = User.query.get(request.user['user_id'])

    recent_bookings = Booking.query.filter_by(user_id=user.id)\
        .order_by(Booking.service_date.desc()).limit(5).all()

    products = Product.query.filter_by(user_id=user.id).all()

    return jsonify({
        'user': {
            'name': user.name,
            'phone': user.phone,
            'address': user.address
        },

        'recent_bookings': [{
            'id': b.id,
            'category': b.category,
            'problem': b.problem,
            'service_date': b.service_date.isoformat() if b.service_date else None,
            'status': b.status
        } for b in recent_bookings],

        'products': [{
            'id': p.id,
            'product_name': p.product_name,

            'purchase_date': p.purchase_date.isoformat() if p.purchase_date else None,
            'last_maintenance': p.last_maintenance.isoformat() if p.last_maintenance else None,

            'sediment_level_1': p.sediment_level_1,
            'sediment_level_2': p.sediment_level_2,
            'sediment_level_3': p.sediment_level_3,
            'sediment_level_4': p.sediment_level_4,
            'sediment_level_5': p.sediment_level_5,

            'amc_type': p.amc_type,
            'amc_end_date': p.amc_end_date.isoformat() if p.amc_end_date else None,

            'notes': p.notes
        } for p in products]
    })

@app.route('/api/customer/products', methods=['GET'])
@token_required
def customer_products():
    if request.user['user_type'] != 'customer':
        return jsonify({'message': 'Unauthorized'}), 403

    products = Product.query.filter_by(user_id=request.user['user_id']).all()

    return jsonify([{
        'id': p.id,
        'product_name': p.product_name,

        'purchase_date': p.purchase_date.isoformat() if p.purchase_date else None,
        'last_maintenance': p.last_maintenance.isoformat() if p.last_maintenance else None,

        'sediment_level_1': p.sediment_level_1,
        'sediment_level_2': p.sediment_level_2,
        'sediment_level_3': p.sediment_level_3,
        'sediment_level_4': p.sediment_level_4,
        'sediment_level_5': p.sediment_level_5,

        'amc_type': p.amc_type,
        'amc_end_date': p.amc_end_date.isoformat() if p.amc_end_date else None,

        'notes': p.notes
    } for p in products])



@app.route('/api/customer/messages', methods=['GET'])
@token_required
def customer_messages():
    if request.user['user_type'] != 'customer':
        return jsonify({'message': 'Unauthorized'}), 403
    user_id = request.user['user_id']
    messages = Message.query.filter((Message.user_id == user_id) | (Message.sent_to_all == True)).order_by(Message.sent_date.desc()).all()
    return jsonify([{
        'id': m.id,
        'message_text': m.message_text,
        'sent_date': m.sent_date.isoformat()
    } for m in messages])

@app.route('/api/customer/bookings', methods=['GET', 'POST'])
@token_required
def customer_bookings():
    if request.user['user_type'] != 'customer':
        return jsonify({'message': 'Unauthorized'}), 403
    user_id = request.user['user_id']
    if request.method == 'GET':
        bookings = Booking.query.filter_by(user_id=user_id).order_by(Booking.service_date.desc()).all()
        return jsonify([{
            'id': b.id,
            'category': b.category,
            'problem': b.problem,
            'service_date': b.service_date.isoformat(),
            'service_type': b.service_type,
            'status': b.status,
            'admin_message': b.admin_message,
            'booking_date': b.booking_date.isoformat() if b.booking_date else None,
	    'booking_time': b.booking_time.strftime("%H:%M") if b.booking_time else None,

        } for b in bookings])
    else:  # POST
        data = request.get_json()
        user = User.query.get(user_id)
        service_date = datetime.strptime(data['service_date'], '%Y-%m-%d').date()
        next_amc = None
        if data['service_type'] == 'AMC':
            next_amc = service_date + timedelta(days=90)
        booking = Booking(
            user_id=user_id,
            user_name=user.name,
            phone=user.phone,
            address=user.address,
            category=data['category'],
            problem=data['problem'],
            service_type=data['service_type'],
            service_date=service_date,
            next_amc_date=next_amc
        )
        db.session.add(booking)
        db.session.commit()
        return jsonify({'message': 'Booking created', 'booking_id': booking.id}), 201

# ----- Admin Authentication -----
@app.route('/api/admin/login', methods=['POST'])
def admin_login():
    try:
        data = request.get_json()
        if not data:
            return jsonify({'message': 'Invalid JSON payload'}), 400

        username = data.get('username')
        password = data.get('password')
        if not username or not password:
            return jsonify({'message': 'Username and password required'}), 400

        admin = Admin.query.filter_by(username=username).first()
        if not admin:
            return jsonify({'message': 'Invalid credentials'}), 401

        if not admin.password_hash:
            return jsonify({'message': 'Server error'}), 500

        if not admin.check_password(password):
            return jsonify({'message': 'Invalid credentials'}), 401

        token = generate_token(admin.id, 'admin')
        return jsonify({
            'token': token,
            'admin': {
                'id': admin.id,
                'name': admin.name,
                'username': admin.username
            }
        })

    except Exception as e:
        print(f"Admin login server error: {e}")
        return jsonify({'message': 'Server error'}), 500

  \
# ----- Admin Protected Endpoints -----
@app.route('/api/admin/users', methods=['GET', 'POST'])
@token_required
def admin_users():
    if request.user['user_type'] != 'admin':
        return jsonify({'message': 'Unauthorized'}), 403
    if request.method == 'GET':
        users = User.query.all()
        return jsonify([{
            'id': u.id,
            'name': u.name,
            'phone': u.phone,
            'address': u.address
        } for u in users])
    else:  # POST
        data = request.get_json()
        if User.query.filter_by(phone=data['phone']).first():
            return jsonify({'message': 'User with this phone already exists'}), 400
        user = User(
            name=data['name'],
            phone=data['phone'],
            address=data['address']
        )
        db.session.add(user)
        db.session.commit()
        return jsonify({'message': 'User created', 'user_id': user.id}), 201

# Create a new admin (POST)
@app.route('/api/admin/admins', methods=['POST'])
@token_required
def admin_create_admin():
    if request.user['user_type'] != 'admin':
        return jsonify({'message': 'Unauthorized'}), 403

    data = request.get_json()
    if Admin.query.filter_by(username=data['username']).first():
        return jsonify({'message': 'Admin with this username already exists'}), 400

    admin = Admin(username=data['username'], name=data['name'])
    admin.set_password(data['password'])
    db.session.add(admin)
    db.session.commit()
    return jsonify({'message': 'Admin created', 'admin_id': admin.id}), 201

# Fetch all admins (GET)
@app.route('/api/admin/admins', methods=['GET'])
@token_required
def admin_list_admins():
    if request.user['user_type'] != 'admin':
        return jsonify({'message': 'Unauthorized'}), 403

    admins = Admin.query.all()
    admins_data = [{"id": a.id, "name": a.name, "username": a.username} for a in admins]
    return jsonify(admins_data), 200

@app.route('/api/admin/products', methods=['GET', 'POST'])
@token_required
def admin_products():
    if request.user['user_type'] != 'admin':
        return jsonify({'message': 'Unauthorized'}), 403

    if request.method == 'GET':
        products = Product.query.order_by(Product.created_at.desc()).all()
        return jsonify([{
            'id': p.id,
            'user_id': p.user_id,
            'user_name': p.user.name if p.user else None,
            'product_name': p.product_name,
            'purchase_date': p.purchase_date.isoformat() if p.purchase_date else None,
            'last_maintenance': p.last_maintenance.isoformat() if p.last_maintenance else None,

            'sediment_level_1': p.sediment_level_1,
            'sediment_level_2': p.sediment_level_2,
            'sediment_level_3': p.sediment_level_3,
            'sediment_level_4': p.sediment_level_4,
            'sediment_level_5': p.sediment_level_5,

            'amc_type': p.amc_type,
            'amc_end_date': p.amc_end_date.isoformat() if p.amc_end_date else None,
            'notes': p.notes
        } for p in products])

    else:  # POST
        data = request.get_json()

        purchase_date = datetime.strptime(data['purchase_date'], '%Y-%m-%d').date()

        last_maintenance = None
        if data.get('last_maintenance'):
            last_maintenance = datetime.strptime(data['last_maintenance'], '%Y-%m-%d').date()

        amc_end_date = None
        if data.get('amc_type') == '3_months':
            amc_end_date = purchase_date + timedelta(days=90)
        elif data.get('amc_type') == '6_months':
            amc_end_date = purchase_date + timedelta(days=180)
        elif data.get('amc_type') == 'custom' and data.get('amc_end_date'):
            amc_end_date = datetime.strptime(data['amc_end_date'], '%Y-%m-%d').date()

        product = Product(
            user_id=data['user_id'],
            product_name=data['product_name'],
            purchase_date=purchase_date,
            last_maintenance=last_maintenance,

            # ✅ Sediment fields (this was missing)
            sediment_level_1=data.get('sediment_level_1'),
            sediment_level_2=data.get('sediment_level_2'),
            sediment_level_3=data.get('sediment_level_3'),
            sediment_level_4=data.get('sediment_level_4'),
            sediment_level_5=data.get('sediment_level_5'),

            amc_type=data.get('amc_type'),
            amc_end_date=amc_end_date,
            notes=data.get('notes')
        )

        db.session.add(product)
        db.session.commit()

        return jsonify({'message': 'Product added', 'product_id': product.id}), 201
@app.route('/api/admin/bookings', methods=['GET'])
@token_required
def admin_bookings():
    if request.user['user_type'] != 'admin':
        return jsonify({'message': 'Unauthorized'}), 403
    bookings = Booking.query.order_by(Booking.created_at.desc()).all()
    return jsonify([{
        'id': b.id,
        'user_name': b.user_name,
        'phone': b.phone,
        'category': b.category,
        'problem': b.problem,
        'service_date': b.service_date.isoformat(),
        'status': b.status,
        'admin_message': b.admin_message
    } for b in bookings])

@app.route('/api/admin/bookings/<int:id>', methods=['PUT'])
@token_required
def admin_update_booking(id):
    if request.user['user_type'] != 'admin':
        return jsonify({'message': 'Unauthorized'}), 403
    booking = Booking.query.get_or_404(id)
    data = request.get_json()
    booking.status = data.get('status', booking.status)
    booking.admin_message = data.get('message', booking.admin_message)
    db.session.commit()
    return jsonify({'message': 'Booking updated'})

@app.route('/api/admin/messages', methods=['POST'])
@token_required
def admin_send_message():
    if request.user['user_type'] != 'admin':
        return jsonify({'message': 'Unauthorized'}), 403
    data = request.get_json()
    admin_id = request.user['user_id']
    message_text = data['message']
    recipient = data['recipient']  # 'all' or user_id

    if recipient == 'all':
        users = User.query.all()
        for user in users:
            msg = Message(
                user_id=user.id,
                message_text=message_text,
                sent_to_all=True,
                admin_id=admin_id
            )
            db.session.add(msg)
    else:
        msg = Message(
            user_id=recipient,
            message_text=message_text,
            sent_to_all=False,
            admin_id=admin_id
        )
        db.session.add(msg)
    db.session.commit()
    return jsonify({'message': 'Message sent'}), 201

@app.route('/api/admin/messages', methods=['GET'])
@token_required
def admin_get_messages():
    if request.user['user_type'] != 'admin':
        return jsonify({'message': 'Unauthorized'}), 403
    messages = Message.query.order_by(Message.sent_date.desc()).limit(20).all()
    return jsonify([{
        'id': m.id,
        'message_text': m.message_text,
        'sent_date': m.sent_date.isoformat(),
        'recipient': 'All' if m.sent_to_all else (m.user.name if m.user else 'Unknown')
    } for m in messages])


@app.route('/api/customer/products/<int:product_id>/bookings', methods=['POST'])
@token_required
def product_booking(product_id):
    if request.user['user_type'] != 'customer':
        return jsonify({'message': 'Unauthorized'}), 403

    data = request.get_json()
    user_id = request.user['user_id']
    user = User.query.get(user_id)
    product = Product.query.get_or_404(product_id)

    problem_text = data.get('problem', '').strip()
    if not problem_text:
        return jsonify({'message': 'Problem text required'}), 400

    service_type = data.get('service_type', 'One-time')

    service_date = datetime.utcnow().date()  # auto-set today
    next_amc = service_date + timedelta(days=90) if service_type == 'AMC' else None

    booking = Booking(
        product_id=product_id, 
        user_id=user_id,
        user_name=user.name,
        phone=user.phone,
        address=user.address,
        category=product.product_name,
        problem=problem_text,
        service_type=service_type,
        service_date=service_date,
        next_amc_date=next_amc

    )
    db.session.add(booking)
    db.session.commit()
    
    print("Incoming booking data:", data) 

    return jsonify({'message': 'Booking created', 'booking_id': booking.id}), 201







# Admin - Get product-based service requests separately
@app.route('/api/admin/product-bookings', methods=['GET'])
@token_required
def admin_product_bookings():
    if request.user['user_type'] != 'admin':
        return jsonify({'message': 'Unauthorized'}), 403
    
    # Only bookings linked to a product
    bookings = Booking.query.filter(Booking.product_id.isnot(None)) \
                .order_by(Booking.created_at.desc()).all()
    
    return jsonify([{
        'id': b.id,
        'user_name': b.user_name,
        'phone': b.phone,
        'address': b.address,
        'product_id': b.product_id,
        'product_name': b.product.product_name if b.product else None,
        'problem': b.problem,
        'service_type': b.service_type,
        'service_date': b.service_date.isoformat() if b.service_date else None,
        'status': b.status,
        'admin_message': b.admin_message,
        'next_amc_date': b.next_amc_date.isoformat() if b.next_amc_date else None,
        'created_at': b.created_at.isoformat()
    } for b in bookings])






# ------------------------
# RUN
# ------------------------
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
    return "Server is running!"

