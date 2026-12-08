from flask import Flask, render_template, request, redirect, url_for, session
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import event, inspect, text
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
import time
import secrets

app = Flask(__name__)

app.secret_key = secrets.token_hex(32) # Generate new random key on each boot

app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///bloggathon.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
ph = PasswordHasher()

class User(db.Model):
    id = db.Column(db.Integer, unique=True, primary_key=True)
    key = db.Column(db.String(255), nullable=False)
    user = db.Column(db.String(320), unique=True, nullable=False)
    bio = db.Column(db.Text, nullable=False, default="")
    created = db.Column(db.Integer, nullable=False, default=lambda: int(time.time()))
    blogs = db.relationship("Blog", back_populates="author", cascade="all, delete-orphan")
    comments = db.relationship("Comment", back_populates="author", cascade="all, delete-orphan")

    def set_password(self, password: str) -> None:
        self.key = ph.hash(password)

    def check_password(self, password: str) -> bool:
        try:
            valid = ph.verify(self.key, password)
        except VerificationError:
            return False

        if ph.check_needs_rehash(self.key):
            self.key = ph.hash(password)

        return valid

class Blog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    userID = db.Column(db.Integer, db.ForeignKey("user.id", ondelete="CASCADE"), nullable=False)
    title = db.Column(db.String(200), nullable=False, default="Untitled")
    content = db.Column(db.Text, nullable=False)
    created = db.Column(db.Integer, nullable=False, default=lambda: int(time.time()))
    author = db.relationship("User", back_populates="blogs")
    comments = db.relationship("Comment", back_populates="blog", cascade="all, delete-orphan")

class Comment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    blogID = db.Column(db.Integer, db.ForeignKey("blog.id", ondelete="CASCADE"), nullable=False)
    userID = db.Column(db.Integer, db.ForeignKey("user.id", ondelete="CASCADE"), nullable=False)
    content = db.Column(db.Text, nullable=False)
    created = db.Column(db.Integer, nullable=False, default=lambda: int(time.time()))
    blog = db.relationship("Blog", back_populates="comments")
    author = db.relationship("User", back_populates="comments")

with app.app_context():
    db.create_all()
    user_columns = {column["name"] for column in inspect(db.engine).get_columns(User.__tablename__)}
    table_name = db.engine.dialect.identifier_preparer.quote(User.__tablename__)
    blog_columns = {column["name"] for column in inspect(db.engine).get_columns(Blog.__tablename__)}
    if "title" not in blog_columns:
        db.session.execute(
            text(
                f"ALTER TABLE {Blog.__tablename__} "
                "ADD COLUMN title VARCHAR(200) NOT NULL DEFAULT 'Untitled'"
            )
        )
        db.session.commit()

@app.context_processor
def inject_nav_user():
    user_id = session.get("user_id")
    nav_user = db.session.get(User, user_id) if user_id else None
    context = {
        "nav_user": nav_user,
        "recent_blogs": Blog.query.order_by(Blog.created.desc(), Blog.id.desc()).all(),
    }
    if request.endpoint != "profile":
        context["site_stats"] = {
            "blogposts": Blog.query.count(),
            "users": User.query.count(),
        }
    return context

@app.route("/")
def home():
    users = User.query.order_by(User.created.desc(), User.id.desc()).all()
    return render_template("index.html", users=users)

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username")
        password = request.form.get("password")

        user = User.query.filter_by(user=username).first()

        if user and user.check_password(password):
            session["user_id"] = user.id
            return redirect(url_for("home"))
        else:
            return "Invalid username or password", 401

    return render_template("login.html")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username")
        password = request.form.get("password")

        if User.query.filter_by(user=username).first():
            return "Username already exists", 400

        new_user = User(user=username)
        new_user.set_password(password)
        db.session.add(new_user)
        db.session.commit()

        return redirect(url_for("login"))

    return render_template("register.html")

@app.route("/logout", methods=["POST"])
def logout():
    session.pop("user_id", None)
    return redirect(url_for("home"))

@app.route("/post", methods=["GET", "POST"])
def post():
    user_id = session.get("user_id")
    if not user_id or not db.session.get(User, user_id):
        return "You must be logged in to post", 401

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        content = request.form.get("content", "").strip()
        if not title:
            return "Post title cannot be empty", 400
        if len(title) > 200:
            return "Post title must be 200 characters or fewer", 400
        if not content:
            return "Post cannot be empty", 400

        new_blog = Blog(userID=user_id, title=title, content=content)
        db.session.add(new_blog)
        db.session.commit()

        return redirect(url_for("home"))

    return render_template("post.html")

@app.route("/post/<int:blog_id>", methods=["GET", "POST"])
def view_post(blog_id):
    blog = Blog.query.get_or_404(blog_id)

    if request.method == "POST":
        user_id = session.get("user_id")
        if not user_id or not User.query.get(user_id):
            return "You must be logged in to comment", 401

        content = request.form.get("content", "").strip()
        if not content:
            return "Comment cannot be empty", 400

        db.session.add(Comment(blogID=blog.id, userID=user_id, content=content))
        db.session.commit()
        return redirect(url_for("view_post", blog_id=blog.id))

    comments = Comment.query.filter_by(blogID=blog.id).order_by(Comment.created.desc(), Comment.id.desc()).all()
    return render_template(
        "view_post.html",
        blog=blog,
        comments=comments,
        logged_in=bool(session.get("user_id")),
    )

@app.route("/delete_post/<int:blog_id>", methods=["POST"])
def delete_post(blog_id):
    user_id = session.get("user_id")
    if not user_id:
        return "You must be logged in to delete a post", 401

    blog = Blog.query.get_or_404(blog_id)
    if blog.userID != user_id:
        return "You are not the owner of this post", 403

    db.session.delete(blog)
    db.session.commit()
    return redirect(url_for("home"))

@app.route("/edit_post/<int:blog_id>", methods=["GET", "POST"])
def edit_post(blog_id):
    user_id = session.get("user_id")
    if not user_id:
        return "You must be logged in to edit a post", 401

    blog = Blog.query.get_or_404(blog_id)
    if blog.userID != user_id:
        return "You are not the owner of this post", 403

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        content = request.form.get("content", "").strip()
        if not title:
            return "Post title cannot be empty", 400
        if len(title) > 200:
            return "Post title must be 200 characters or fewer", 400
        if not content:
            return "Post cannot be empty", 400

        blog.title = title
        blog.content = content
        db.session.commit()
        return redirect(url_for("view_post", blog_id=blog.id))

    return render_template("edit_post.html", blog=blog)

@app.route("/delete_comment/<int:comment_id>", methods=["POST"])
def delete_comment(comment_id): 
    user_id = session.get("user_id")
    if not user_id:
        return "You must be logged in to delete a comment", 401

    comment = Comment.query.get_or_404(comment_id)
    if comment.userID != user_id:
        return "You are not the owner of this comment", 403

    db.session.delete(comment)
    db.session.commit()
    return redirect(url_for("view_post", blog_id=comment.blogID))

@app.route("/edit_comment/<int:comment_id>", methods=["POST"])
def edit_comment(comment_id):
    user_id = session.get("user_id")
    if not user_id:
        return "You must be logged in to edit a comment", 401

    comment = Comment.query.get_or_404(comment_id)
    if comment.userID != user_id:
        return "You are not the owner of this comment", 403

    content = request.form.get("content", "").strip()
    if not content:
        return "Comment cannot be empty", 400

    comment.content = content
    db.session.commit()
    return redirect(url_for("view_post", blog_id=comment.blogID))

@app.route("/delete_account", methods=["POST"])
def delete_account():
    user_id = session.get("user_id")
    if not user_id:
        return "You must be logged in to delete your account", 401

    user = db.session.get(User, user_id)
    if not user:
        session.pop("user_id", None)
        return redirect(url_for("home"))

    db.session.delete(user)
    db.session.commit()

    session.pop("user_id", None)
    return redirect(url_for("home"))

@app.route("/profile/<int:user_id>", methods=["GET", "POST"])
def profile(user_id):
    current_user_id = session.get("user_id")
    #if not current_user_id:
    #    return "You must be logged in to view your profile", 401

    user = User.query.get(user_id)
    if not user:
        return "User not found", 404

    if request.method == "POST":
        if current_user_id != user.id:
            return "You can only edit your own bio", 403

        bio = request.form.get("bio")
        if bio is None:
            return "Bio is required", 400
        bio = bio.strip()
        if len(bio) > 500:
            return "Bio must be 500 characters or fewer", 400

        user.bio = bio
        db.session.commit()
        return redirect(url_for("profile", user_id=user.id))

    blogs = Blog.query.order_by(Blog.created.desc()).all()
    return render_template("profile.html", user=user, blogs=blogs)

if __name__ == "__main__":
    app.run(debug=True)