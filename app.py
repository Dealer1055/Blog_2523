import os
import requests
from flask import Flask, render_template, redirect, url_for, request, flash
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, current_user, logout_user
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.config['SECRET_KEY'] = 'secretkey'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///blog.db'
app.config['UPLOAD_FOLDER'] = os.path.join('static', 'uploads')
app.config['MAX_CONTENT_LENGTH'] = 2 * 1024 * 1024

TELEGRAM_BOT_TOKEN = os.environ.get('TELEGRAM_BOT_TOKEN', '')
TELEGRAM_CHAT_ID = os.environ.get('TELEGRAM_CHAT_ID', '')

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

class User(db.Model, UserMixin):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(150), nullable=False, unique=True)
    password = db.Column(db.String(200), nullable=False)
    profile_image = db.Column(db.String(200), nullable=True, default='default.png')
    posts = db.relationship('Post', backref='author', lazy=True)

class Post(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(150), nullable=False)
    content = db.Column(db.Text, nullable=False)
    image = db.Column(db.String(200), nullable=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

@app.route('/')
def home():
    posts = Post.query.order_by(Post.id.desc()).all()
    return render_template('index.html', posts=posts)

@app.route('/create', methods=['GET', 'POST'])
@login_required
def create_post():
    if request.method == 'POST':
        title = request.form.get('title')
        content = request.form.get('content')
        file = request.files.get('image')

        filename = None
        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            save_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(save_path)

        new_post = Post(title=title, content=content, image=filename, author=current_user)
        db.session.add(new_post)
        db.session.commit()
        flash("Post yaratildi.", "success")
        return redirect(url_for('home'))

    return render_template('create_post.html')

@app.route('/edit/<int:post_id>', methods=['GET', 'POST'])
@login_required
def edit_post(post_id):
    post = Post.query.get_or_404(post_id)
    if post.author != current_user:
        flash("Siz bu postni tahrirlash huquqiga ega emassiz.", "danger")
        return redirect(url_for('home'))

    if request.method == 'POST':
        post.title = request.form.get('title')
        post.content = request.form.get('content')
        file = request.files.get('image')

        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            save_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(save_path)
            post.image = filename

        db.session.commit()
        flash("Post yangilandi.", "success")
        return redirect(url_for('home'))

    return render_template('edit_post.html', post=post)

@app.route('/delete/<int:post_id>', methods=['POST'])
@login_required
def delete_post(post_id):
    post = Post.query.get_or_404(post_id)
    if post.author != current_user:
        flash("Siz bu postni o'chirish huquqiga ega emassiz.", "danger")
        return redirect(url_for('home'))

    if post.image:
        try:
            img_path = os.path.join(app.config['UPLOAD_FOLDER'], post.image)
            if os.path.exists(img_path):
                os.remove(img_path)
        except Exception:
            pass

    db.session.delete(post)
    db.session.commit()
    flash("Post o'chirildi.", "success")
    return redirect(url_for('home'))

@app.route('/send_to_telegram/<int:post_id>', methods=['POST'])
@login_required
def send_to_telegram(post_id):
    post = Post.query.get_or_404(post_id)
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        flash("Telegram sozlamalari to'ldirilmagan. TELEGRAM_BOT_TOKEN va TELEGRAM_CHAT_ID ni aniqlang.", "danger")
        return redirect(url_for('home'))

    try:
        text = f"*{post.title}*\n\n{post.content}\n\nAuthor: {post.author.username}"
        send_url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
        resp = requests.post(send_url, json={
            "chat_id": TELEGRAM_CHAT_ID,
            "text": text,
            "parse_mode": "Markdown"
        }, timeout=10)

        if post.image:
            photo_url = None
            photo_path = os.path.join(app.config['UPLOAD_FOLDER'], post.image)
            if os.path.exists(photo_path):
                send_photo_url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendPhoto"
                with open(photo_path, 'rb') as photo_file:
                    resp_photo = requests.post(send_photo_url, data={"chat_id": TELEGRAM_CHAT_ID, "caption": post.title}, files={"photo": photo_file}, timeout=20)
                    if resp_photo.status_code != 200:
                        pass

        flash("Post Telegramga yuborildi (agar bot sozlangan bo'lsa).", "success")
    except Exception as e:
        flash(f"Telegramga yuborishda xato: {e}", "danger")

    return redirect(url_for('home'))

@app.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    if request.method == 'POST':
        file = request.files.get('profile_image')
        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            save_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(save_path)
            current_user.profile_image = filename
            db.session.commit()
            flash("Profil rasmi yangilandi.", "success")
    return render_template('profile.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')

        if User.query.filter_by(username=username).first():
            flash("Username already exists!", "danger")
            return redirect(url_for('register'))

        hashed_pw = generate_password_hash(password, method='pbkdf2:sha256')
        new_user = User(username=username, password=hashed_pw)
        db.session.add(new_user)
        db.session.commit()
        flash("Account created! Please log in.", "success")
        return redirect(url_for('login'))

    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        user = User.query.filter_by(username=username).first()

        if not user or not check_password_hash(user.password, password):
            flash("Invalid username or password", "danger")
            return redirect(url_for('login'))

        login_user(user)
        return redirect(url_for('home'))

    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('home'))

if __name__ == "__main__":
    with app.app_context():
        db.create_all()
        if not User.query.filter_by(username="admin").first():
            admin = User(
                username="admin",
                password=generate_password_hash("12345", method="pbkdf2:sha256"),
                profile_image="default.png"
            )
            db.session.add(admin)
            db.session.commit()
            print("✅ Admin foydalanuvchi yaratildi! [login: admin | parol: 12345]")
    app.run(debug=True, host='192.168.88.123')
