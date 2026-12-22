import csv
import io
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from functools import wraps
from urllib.parse import urlparse

import click
from flask import (
    Flask,
    Response,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import (
    LoginManager,
    current_user,
    login_required,
    login_user,
    logout_user,
)
from flask_wtf.csrf import CSRFProtect
from sqlalchemy import func, or_

from config import Config
from models import Admin, Book, BookIssue, Fine, Student, db

login_manager = LoginManager()
csrf = CSRFProtect()


def _seed_sample_books() -> int:
    sample_books = [
        ("Introduction to Algorithms", "Thomas H. Cormen, Charles E. Leiserson", "978-0262046305", "Computer Science", "MIT Press", 2022, "CS-A1", 6),
        ("Clean Code: A Handbook of Agile Software Craftsmanship", "Robert C. Martin", "978-0132350884", "Software Engineering", "Prentice Hall", 2008, "CS-B2", 5),
        ("Database System Concepts", "Abraham Silberschatz, Henry F. Korth", "978-0078022159", "Database Systems", "McGraw-Hill", 2019, "CS-C1", 4),
        ("Operating System Concepts", "Abraham Silberschatz, Peter B. Galvin", "978-1119800361", "Operating Systems", "Wiley", 2021, "CS-C3", 4),
        ("Computer Networking: A Top-Down Approach", "James F. Kurose, Keith W. Ross", "978-0136681557", "Networking", "Pearson", 2020, "CS-D1", 3),
        ("Artificial Intelligence: A Modern Approach", "Stuart Russell, Peter Norvig", "978-0134610993", "Artificial Intelligence", "Pearson", 2020, "AI-A1", 5),
        ("Python Crash Course", "Eric Matthes", "978-1718502703", "Programming", "No Starch Press", 2023, "PR-A2", 7),
        ("Flask Web Development", "Miguel Grinberg", "978-1491991732", "Web Development", "O'Reilly Media", 2018, "WD-B1", 4),
        ("Discrete Mathematics and Its Applications", "Kenneth H. Rosen", "978-1259676512", "Mathematics", "McGraw-Hill", 2018, "MA-A1", 6),
        ("Linear Algebra Done Right", "Sheldon Axler", "978-3031410253", "Mathematics", "Springer", 2024, "MA-B2", 3),
        ("Digital Design and Computer Architecture", "Sarah Harris, David Harris", "978-0128200643", "Electronics", "Morgan Kaufmann", 2021, "EC-A1", 4),
        ("Engineering Mechanics: Statics & Dynamics", "R. C. Hibbeler", "978-0134814971", "Mechanical Engineering", "Pearson", 2019, "ME-A1", 3),
    ]
    for title, author, isbn, category, publisher, year, shelf, qty in sample_books:
        db.session.add(
            Book(
                title=title,
                author=author,
                isbn=isbn,
                category=category,
                publisher=publisher,
                publication_year=year,
                shelf_location=shelf,
                total_quantity=qty,
                available_quantity=qty,
            )
        )
    db.session.commit()
    return len(sample_books)


def create_app(config_class=Config) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_class)

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    if app.config["SQLALCHEMY_DATABASE_URI"].startswith("sqlite:///") and not app.config.get("TESTING"):
        with app.app_context():
            db.create_all()
            if Book.query.count() == 0:
                _seed_sample_books()

    login_manager.login_view = "login"
    login_manager.login_message = "Please sign in to access this page."
    login_manager.login_message_category = "warning"

    @login_manager.user_loader
    def load_user(user_id: str):
        if not user_id or ":" not in user_id:
            return None
        role, raw_id = user_id.split(":", 1)
        if not raw_id.isdigit():
            return None
        uid = int(raw_id)
        if role == "admin":
            return db.session.get(Admin, uid)
        if role == "student":
            return db.session.get(Student, uid)
        return None

    def admin_required(view_func):
        @wraps(view_func)
        @login_required
        def wrapped(*args, **kwargs):
            if getattr(current_user, "role", None) != "admin":
                flash("Administrator access is required for that page.", "danger")
                return redirect(url_for("student_dashboard"))
            return view_func(*args, **kwargs)

        return wrapped

    def student_required(view_func):
        @wraps(view_func)
        @login_required
        def wrapped(*args, **kwargs):
            if getattr(current_user, "role", None) != "student":
                flash("Student portal access is required for that page.", "danger")
                return redirect(url_for("admin_dashboard"))
            return view_func(*args, **kwargs)

        return wrapped

    def sync_overdue_records() -> None:
        """Mark overdue issues and keep pending fine records up to date."""
        today = date.today()
        fine_rate = app.config.get("FINE_PER_DAY", 5)

        active_overdue = BookIssue.query.filter(
            BookIssue.status.in_(["issued", "overdue"]),
            BookIssue.due_date < today,
        ).all()

        changed = False
        for issue in active_overdue:
            if issue.status != "overdue":
                issue.status = "overdue"
                changed = True

            days = (today - issue.due_date).days
            amount = Decimal(days * fine_rate).quantize(Decimal("0.01"))

            if issue.fine is None:
                fine = Fine(
                    issue_id=issue.id,
                    student_id=issue.student_id,
                    days_overdue=days,
                    fine_per_day=Decimal(fine_rate).quantize(Decimal("0.01")),
                    amount=amount,
                    status="pending",
                )
                db.session.add(fine)
                changed = True
            elif issue.fine.status == "pending" and (
                issue.fine.days_overdue != days or issue.fine.amount != amount
            ):
                issue.fine.days_overdue = days
                issue.fine.amount = amount
                changed = True

        if changed:
            db.session.commit()

    @app.context_processor
    def inject_globals():
        overdue_count = 0
        pending_fines_nav = 0
        if current_user.is_authenticated:
            if getattr(current_user, "role", None) == "admin":
                overdue_count = BookIssue.query.filter_by(status="overdue").count()
                pending_fines_nav = Fine.query.filter_by(status="pending").count()
            elif getattr(current_user, "role", None) == "student":
                overdue_count = BookIssue.query.filter_by(
                    student_id=current_user.id, status="overdue"
                ).count()
                pending_fines_nav = Fine.query.filter_by(
                    student_id=current_user.id, status="pending"
                ).count()

        return {
            "current_year": datetime.now().year,
            "loan_days": app.config.get("LOAN_DAYS", 14),
            "fine_per_day": app.config.get("FINE_PER_DAY", 5),
            "nav_overdue_count": overdue_count,
            "nav_pending_fines": pending_fines_nav,
            "today": date.today(),
        }

    # ------------------------------------------------------------------
    # Authentication & Initial Setup
    # ------------------------------------------------------------------
    @app.route("/")
    def index():
        if current_user.is_authenticated:
            if current_user.role == "admin":
                return redirect(url_for("admin_dashboard"))
            return redirect(url_for("student_dashboard"))

        if Admin.query.count() == 0:
            return redirect(url_for("setup_admin"))
        return redirect(url_for("login"))

    @app.route("/setup", methods=["GET", "POST"])
    def setup_admin():
        """One-time initial admin creation when no admin exists yet."""
        if Admin.query.count() > 0:
            flash("Initial administrator account is already configured.", "info")
            return redirect(url_for("login"))

        if request.method == "POST":
            full_name = request.form.get("full_name", "").strip()
            username = request.form.get("username", "").strip()
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            confirm_password = request.form.get("confirm_password", "")

            if not all([full_name, username, email, password, confirm_password]):
                flash("All fields are required.", "danger")
                return render_template("setup.html")
            if len(password) < 8:
                flash("Password must be at least 8 characters long.", "danger")
                return render_template("setup.html")
            if password != confirm_password:
                flash("Passwords do not match.", "danger")
                return render_template("setup.html")

            admin = Admin(full_name=full_name, username=username, email=email)
            admin.set_password(password)
            db.session.add(admin)
            db.session.commit()

            flash("Administrator account created! Please sign in.", "success")
            return redirect(url_for("login"))

        return render_template("setup.html")

    @app.route("/catalog")
    def public_catalog():
        """Public read-only book catalog for browsing and searching."""
        q = request.args.get("q", "").strip()
        category = request.args.get("category", "").strip()
        only_available = request.args.get("available") == "1"

        query = Book.query
        if q:
            like_q = f"%{q}%"
            query = query.filter(
                or_(
                    Book.title.ilike(like_q),
                    Book.author.ilike(like_q),
                    Book.isbn.ilike(like_q),
                    Book.category.ilike(like_q),
                )
            )
        if category:
            query = query.filter(Book.category == category)
        if only_available:
            query = query.filter(Book.available_quantity > 0)

        books = query.order_by(Book.title.asc()).all()
        categories = [
            row[0]
            for row in db.session.query(Book.category)
            .distinct()
            .order_by(Book.category.asc())
            .all()
        ]
        return render_template(
            "catalog.html",
            books=books,
            categories=categories,
            q=q,
            selected_category=category,
            only_available=only_available,
        )

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if current_user.is_authenticated:
            return redirect(url_for("index"))

        if Admin.query.count() == 0:
            return redirect(url_for("setup_admin"))

        active_tab = request.args.get("role", "admin")
        if active_tab not in ("admin", "student"):
            active_tab = "admin"

        if request.method == "POST":
            role = request.form.get("role", "admin")
            identifier = request.form.get("identifier", "").strip()
            password = request.form.get("password", "")
            remember = bool(request.form.get("remember"))
            active_tab = role if role in ("admin", "student") else "admin"

            if not identifier or not password:
                flash("Please enter your credentials.", "danger")
                return render_template("login.html", active_tab=active_tab)

            next_page = request.args.get("next")
            safe_next = (
                next_page
                if next_page and urlparse(next_page).netloc == ""
                else None
            )

            if role == "admin":
                admin = Admin.query.filter(
                    or_(Admin.username == identifier, Admin.email == identifier.lower())
                ).first()
                if admin and admin.check_password(password):
                    login_user(admin, remember=remember)
                    flash(f"Welcome back, {admin.full_name}!", "success")
                    return redirect(safe_next or url_for("admin_dashboard"))
                flash("Invalid admin username/email or password.", "danger")
            else:
                student = Student.query.filter(
                    or_(
                        Student.roll_number == identifier.upper(),
                        Student.email == identifier.lower(),
                    )
                ).first()
                if student and student.check_password(password):
                    if not student.is_active:
                        flash(
                            "Your student account is inactive. Contact the librarian.",
                            "danger",
                        )
                        return render_template("login.html", active_tab="student")
                    login_user(student, remember=remember)
                    flash(f"Welcome, {student.name}!", "success")
                    return redirect(safe_next or url_for("student_dashboard"))
                flash("Invalid roll number/email or password.", "danger")

        return render_template("login.html", active_tab=active_tab)

    @app.route("/student/register", methods=["GET", "POST"])
    def student_register():
        if current_user.is_authenticated:
            return redirect(url_for("index"))

        if Admin.query.count() == 0:
            return redirect(url_for("setup_admin"))

        if request.method == "POST":
            name = request.form.get("name", "").strip()
            roll_number = request.form.get("roll_number", "").strip().upper()
            department = request.form.get("department", "").strip()
            email = request.form.get("email", "").strip().lower()
            phone = request.form.get("phone", "").strip()
            password = request.form.get("password", "")
            confirm_password = request.form.get("confirm_password", "")

            if not all([name, roll_number, department, email, phone, password, confirm_password]):
                flash("All fields are required.", "danger")
                return render_template("student/register.html")

            if len(password) < 6:
                flash("Password must be at least 6 characters.", "danger")
                return render_template("student/register.html")

            if password != confirm_password:
                flash("Passwords do not match.", "danger")
                return render_template("student/register.html")

            if Student.query.filter_by(roll_number=roll_number).first():
                flash("A student with this roll number is already registered.", "danger")
                return render_template("student/register.html")

            if Student.query.filter_by(email=email).first():
                flash("A student with this email is already registered.", "danger")
                return render_template("student/register.html")

            student = Student(
                name=name,
                roll_number=roll_number,
                department=department,
                email=email,
                phone=phone,
                is_active=True,
            )
            student.set_password(password)
            db.session.add(student)
            db.session.commit()

            flash("Registration successful! You can now sign in to the Student Portal.", "success")
            return redirect(url_for("login", role="student"))

        return render_template("student/register.html")

    @app.route("/logout", methods=["POST"])
    @login_required
    def logout():
        logout_user()
        flash("You have been signed out securely.", "info")
        return redirect(url_for("login"))

    # ------------------------------------------------------------------
    # Admin Dashboard & Profile
    # ------------------------------------------------------------------
    @app.route("/admin/dashboard")
    @admin_required
    def admin_dashboard():
        sync_overdue_records()

        total_titles = Book.query.count()
        total_copies = db.session.query(func.coalesce(func.sum(Book.total_quantity), 0)).scalar()
        available_copies = db.session.query(
            func.coalesce(func.sum(Book.available_quantity), 0)
        ).scalar()
        total_students = Student.query.count()
        issued_count = BookIssue.query.filter(
            BookIssue.status.in_(["issued", "overdue"])
        ).count()
        overdue_count = BookIssue.query.filter_by(status="overdue").count()
        pending_fines_total = db.session.query(
            func.coalesce(func.sum(Fine.amount), 0)
        ).filter(Fine.status == "pending").scalar()

        overdue_issues = (
            BookIssue.query.filter_by(status="overdue")
            .order_by(BookIssue.due_date.asc())
            .limit(5)
            .all()
        )
        recent_books = Book.query.order_by(Book.created_at.desc()).limit(5).all()
        recent_issues = (
            BookIssue.query.order_by(BookIssue.created_at.desc()).limit(5).all()
        )
        popular_books = (
            db.session.query(Book, func.count(BookIssue.id).label("issue_total"))
            .outerjoin(BookIssue, Book.id == BookIssue.book_id)
            .group_by(Book.id)
            .order_by(func.count(BookIssue.id).desc(), Book.title.asc())
            .limit(5)
            .all()
        )

        return render_template(
            "admin/dashboard.html",
            total_titles=total_titles,
            total_copies=total_copies,
            available_copies=available_copies,
            total_students=total_students,
            issued_count=issued_count,
            overdue_count=overdue_count,
            pending_fines_total=pending_fines_total,
            overdue_issues=overdue_issues,
            recent_books=recent_books,
            recent_issues=recent_issues,
            popular_books=popular_books,
        )

    @app.route("/admin/profile", methods=["GET", "POST"])
    @admin_required
    def admin_profile():
        if request.method == "POST":
            action = request.form.get("action", "update_profile")

            if action == "update_profile":
                full_name = request.form.get("full_name", "").strip()
                username = request.form.get("username", "").strip()
                email = request.form.get("email", "").strip().lower()

                if not all([full_name, username, email]):
                    flash("Full name, username, and email are required.", "danger")
                    return redirect(url_for("admin_profile"))

                existing_user = Admin.query.filter(
                    Admin.username == username, Admin.id != current_user.id
                ).first()
                existing_email = Admin.query.filter(
                    Admin.email == email, Admin.id != current_user.id
                ).first()

                if existing_user:
                    flash("That username is already taken.", "danger")
                    return redirect(url_for("admin_profile"))
                if existing_email:
                    flash("That email is already in use.", "danger")
                    return redirect(url_for("admin_profile"))

                current_user.full_name = full_name
                current_user.username = username
                current_user.email = email
                db.session.commit()
                flash("Profile updated successfully.", "success")

            elif action == "change_password":
                current_pw = request.form.get("current_password", "")
                new_pw = request.form.get("new_password", "")
                confirm_pw = request.form.get("confirm_password", "")

                if not current_user.check_password(current_pw):
                    flash("Current password is incorrect.", "danger")
                    return redirect(url_for("admin_profile"))
                if len(new_pw) < 8:
                    flash("New password must be at least 8 characters.", "danger")
                    return redirect(url_for("admin_profile"))
                if new_pw != confirm_pw:
                    flash("New passwords do not match.", "danger")
                    return redirect(url_for("admin_profile"))

                current_user.set_password(new_pw)
                db.session.commit()
                flash("Password changed successfully.", "success")

            return redirect(url_for("admin_profile"))

        return render_template("admin/profile.html")

    # ------------------------------------------------------------------
    # Book Management (CRUD)
    # ------------------------------------------------------------------
    @app.route("/admin/books")
    @admin_required
    def admin_books():
        q = request.args.get("q", "").strip()
        category = request.args.get("category", "").strip()
        availability = request.args.get("availability", "all")

        query = Book.query
        if q:
            like_q = f"%{q}%"
            query = query.filter(
                or_(
                    Book.title.ilike(like_q),
                    Book.author.ilike(like_q),
                    Book.isbn.ilike(like_q),
                    Book.category.ilike(like_q),
                )
            )
        if category:
            query = query.filter(Book.category == category)
        if availability == "available":
            query = query.filter(Book.available_quantity > 0)
        elif availability == "low":
            query = query.filter(Book.available_quantity.between(1, 2))
        elif availability == "out":
            query = query.filter(Book.available_quantity == 0)

        books = query.order_by(Book.title.asc()).all()
        categories = [
            row[0]
            for row in db.session.query(Book.category)
            .distinct()
            .order_by(Book.category.asc())
            .all()
        ]
        return render_template(
            "admin/books.html",
            books=books,
            categories=categories,
            q=q,
            selected_category=category,
            availability=availability,
        )

    @app.route("/admin/books/add", methods=["GET", "POST"])
    @admin_required
    def admin_add_book():
        if request.method == "POST":
            title = request.form.get("title", "").strip()
            author = request.form.get("author", "").strip()
            isbn = request.form.get("isbn", "").strip()
            category = request.form.get("category", "").strip()
            publisher = request.form.get("publisher", "").strip() or None
            pub_year_raw = request.form.get("publication_year", "").strip()
            shelf_location = request.form.get("shelf_location", "").strip() or None
            description = request.form.get("description", "").strip() or None
            qty_raw = request.form.get("total_quantity", "1").strip()

            if not all([title, author, isbn, category]):
                flash("Title, author, ISBN, and category are required.", "danger")
                return render_template("admin/book_form.html", book=None)

            if Book.query.filter_by(isbn=isbn).first():
                flash("A book with this ISBN already exists.", "danger")
                return render_template("admin/book_form.html", book=None)

            try:
                total_quantity = int(qty_raw)
                if total_quantity < 1:
                    raise ValueError
            except ValueError:
                flash("Total quantity must be a positive integer.", "danger")
                return render_template("admin/book_form.html", book=None)

            publication_year = None
            if pub_year_raw:
                try:
                    publication_year = int(pub_year_raw)
                except ValueError:
                    flash("Publication year must be a valid number.", "danger")
                    return render_template("admin/book_form.html", book=None)

            book = Book(
                title=title,
                author=author,
                isbn=isbn,
                category=category,
                publisher=publisher,
                publication_year=publication_year,
                shelf_location=shelf_location,
                description=description,
                total_quantity=total_quantity,
                available_quantity=total_quantity,
            )
            db.session.add(book)
            db.session.commit()
            flash(f"Book '{book.title}' added successfully.", "success")
            return redirect(url_for("admin_books"))

        return render_template("admin/book_form.html", book=None)

    @app.route("/admin/books/<int:book_id>/edit", methods=["GET", "POST"])
    @admin_required
    def admin_edit_book(book_id: int):
        book = db.get_or_404(Book, book_id)

        if request.method == "POST":
            title = request.form.get("title", "").strip()
            author = request.form.get("author", "").strip()
            isbn = request.form.get("isbn", "").strip()
            category = request.form.get("category", "").strip()
            publisher = request.form.get("publisher", "").strip() or None
            pub_year_raw = request.form.get("publication_year", "").strip()
            shelf_location = request.form.get("shelf_location", "").strip() or None
            description = request.form.get("description", "").strip() or None
            qty_raw = request.form.get("total_quantity", "").strip()

            if not all([title, author, isbn, category]):
                flash("Title, author, ISBN, and category are required.", "danger")
                return render_template("admin/book_form.html", book=book)

            dup = Book.query.filter(Book.isbn == isbn, Book.id != book.id).first()
            if dup:
                flash("Another book already uses that ISBN.", "danger")
                return render_template("admin/book_form.html", book=book)

            try:
                new_total = int(qty_raw)
                if new_total < 1:
                    raise ValueError
            except ValueError:
                flash("Total quantity must be at least 1.", "danger")
                return render_template("admin/book_form.html", book=book)

            currently_issued = book.issued_count
            if new_total < currently_issued:
                flash(
                    f"Cannot set total quantity below {currently_issued} (currently issued copies).",
                    "danger",
                )
                return render_template("admin/book_form.html", book=book)

            publication_year = None
            if pub_year_raw:
                try:
                    publication_year = int(pub_year_raw)
                except ValueError:
                    flash("Publication year must be a valid number.", "danger")
                    return render_template("admin/book_form.html", book=book)

            book.title = title
            book.author = author
            book.isbn = isbn
            book.category = category
            book.publisher = publisher
            book.publication_year = publication_year
            book.shelf_location = shelf_location
            book.description = description
            book.total_quantity = new_total
            book.available_quantity = new_total - currently_issued
            db.session.commit()

            flash(f"Book '{book.title}' updated successfully.", "success")
            return redirect(url_for("admin_books"))

        return render_template("admin/book_form.html", book=book)

    @app.route("/admin/books/<int:book_id>/delete", methods=["POST"])
    @admin_required
    def admin_delete_book(book_id: int):
        book = db.get_or_404(Book, book_id)
        if book.issues.count() > 0:
            flash(
                f"Cannot delete '{book.title}' because it has issue history records.",
                "danger",
            )
            return redirect(url_for("admin_books"))

        db.session.delete(book)
        db.session.commit()
        flash(f"Book '{book.title}' deleted.", "success")
        return redirect(url_for("admin_books"))

    # ------------------------------------------------------------------
    # Student Management (CRUD)
    # ------------------------------------------------------------------
    @app.route("/admin/students")
    @admin_required
    def admin_students():
        q = request.args.get("q", "").strip()
        department = request.args.get("department", "").strip()

        query = Student.query
        if q:
            like_q = f"%{q}%"
            query = query.filter(
                or_(Student.name.ilike(like_q), Student.roll_number.ilike(like_q))
            )
        if department:
            query = query.filter(Student.department == department)

        students = query.order_by(Student.name.asc()).all()
        departments = [
            row[0]
            for row in db.session.query(Student.department)
            .distinct()
            .order_by(Student.department.asc())
            .all()
        ]
        return render_template(
            "admin/students.html",
            students=students,
            departments=departments,
            q=q,
            selected_department=department,
        )

    @app.route("/admin/students/add", methods=["GET", "POST"])
    @admin_required
    def admin_add_student():
        if request.method == "POST":
            name = request.form.get("name", "").strip()
            roll_number = request.form.get("roll_number", "").strip().upper()
            department = request.form.get("department", "").strip()
            email = request.form.get("email", "").strip().lower()
            phone = request.form.get("phone", "").strip()
            password = request.form.get("password", "")

            if not all([name, roll_number, department, email, phone, password]):
                flash("All fields including initial portal password are required.", "danger")
                return render_template("admin/student_form.html", student=None)

            if len(password) < 6:
                flash("Portal password must be at least 6 characters.", "danger")
                return render_template("admin/student_form.html", student=None)

            if Student.query.filter_by(roll_number=roll_number).first():
                flash("A student with this roll number already exists.", "danger")
                return render_template("admin/student_form.html", student=None)

            if Student.query.filter_by(email=email).first():
                flash("A student with this email already exists.", "danger")
                return render_template("admin/student_form.html", student=None)

            student = Student(
                name=name,
                roll_number=roll_number,
                department=department,
                email=email,
                phone=phone,
                is_active=True,
            )
            student.set_password(password)
            db.session.add(student)
            db.session.commit()
            flash(f"Student '{student.name}' ({student.roll_number}) registered.", "success")
            return redirect(url_for("admin_students"))

        return render_template("admin/student_form.html", student=None)

    @app.route("/admin/students/<int:student_id>/edit", methods=["GET", "POST"])
    @admin_required
    def admin_edit_student(student_id: int):
        student = db.get_or_404(Student, student_id)

        if request.method == "POST":
            name = request.form.get("name", "").strip()
            roll_number = request.form.get("roll_number", "").strip().upper()
            department = request.form.get("department", "").strip()
            email = request.form.get("email", "").strip().lower()
            phone = request.form.get("phone", "").strip()
            new_password = request.form.get("password", "")
            is_active = bool(request.form.get("is_active"))

            if not all([name, roll_number, department, email, phone]):
                flash("Name, roll number, department, email, and phone are required.", "danger")
                return render_template("admin/student_form.html", student=student)

            if Student.query.filter(
                Student.roll_number == roll_number, Student.id != student.id
            ).first():
                flash("Another student already uses this roll number.", "danger")
                return render_template("admin/student_form.html", student=student)

            if Student.query.filter(
                Student.email == email, Student.id != student.id
            ).first():
                flash("Another student already uses this email.", "danger")
                return render_template("admin/student_form.html", student=student)

            if new_password and len(new_password) < 6:
                flash("New password must be at least 6 characters.", "danger")
                return render_template("admin/student_form.html", student=student)

            student.name = name
            student.roll_number = roll_number
            student.department = department
            student.email = email
            student.phone = phone
            student.is_active = is_active
            if new_password:
                student.set_password(new_password)

            db.session.commit()
            flash(f"Student '{student.name}' updated successfully.", "success")
            return redirect(url_for("admin_students"))

        return render_template("admin/student_form.html", student=student)

    @app.route("/admin/students/<int:student_id>/delete", methods=["POST"])
    @admin_required
    def admin_delete_student(student_id: int):
        student = db.get_or_404(Student, student_id)
        if student.active_issues_count > 0:
            flash(
                f"Cannot delete '{student.name}' while they have unreturned books.",
                "danger",
            )
            return redirect(url_for("admin_students"))

        if student.pending_fine_total > 0:
            flash(
                f"Cannot delete '{student.name}' while they have pending fines (₹{student.pending_fine_total}).",
                "danger",
            )
            return redirect(url_for("admin_students"))

        if student.issues.count() > 0:
            student.is_active = False
            db.session.commit()
            flash(
                f"Student '{student.name}' has past borrowing history, so their account was deactivated safely instead of deleted.",
                "warning",
            )
            return redirect(url_for("admin_students"))

        db.session.delete(student)
        db.session.commit()
        flash(f"Student '{student.name}' deleted.", "success")
        return redirect(url_for("admin_students"))

    # ------------------------------------------------------------------
    # Book Issue & Return
    # ------------------------------------------------------------------
    @app.route("/admin/issues")
    @admin_required
    def admin_issues():
        sync_overdue_records()

        q = request.args.get("q", "").strip()
        status = request.args.get("status", "all")

        query = BookIssue.query.join(Book).join(Student)
        if q:
            like_q = f"%{q}%"
            query = query.filter(
                or_(
                    Book.title.ilike(like_q),
                    Book.isbn.ilike(like_q),
                    Student.name.ilike(like_q),
                    Student.roll_number.ilike(like_q),
                )
            )
        if status in ("issued", "overdue", "returned"):
            query = query.filter(BookIssue.status == status)

        issues = query.order_by(BookIssue.created_at.desc()).all()
        return render_template(
            "admin/issues.html", issues=issues, q=q, status=status
        )

    @app.route("/admin/issues/new", methods=["GET", "POST"])
    @admin_required
    def admin_issue_book():
        books = Book.query.filter(Book.available_quantity > 0).order_by(Book.title.asc()).all()
        students = Student.query.filter_by(is_active=True).order_by(Student.name.asc()).all()

        if request.method == "POST":
            book_id = request.form.get("book_id", type=int)
            student_id = request.form.get("student_id", type=int)
            remarks = request.form.get("remarks", "").strip() or None

            book = db.session.get(Book, book_id) if book_id else None
            student = db.session.get(Student, student_id) if student_id else None

            if not book or not student:
                flash("Please select both a valid book and a registered student.", "danger")
                return render_template("admin/issue_form.html", books=books, students=students)

            if not student.is_active:
                flash("Selected student account is inactive.", "danger")
                return render_template("admin/issue_form.html", books=books, students=students)

            if book.available_quantity <= 0:
                flash(f"'{book.title}' is currently out of stock and cannot be issued.", "danger")
                return render_template("admin/issue_form.html", books=books, students=students)

            already_issued = BookIssue.query.filter(
                BookIssue.book_id == book.id,
                BookIssue.student_id == student.id,
                BookIssue.status.in_(["issued", "overdue"]),
            ).first()
            if already_issued:
                flash(
                    f"{student.name} already has an active copy of '{book.title}'.",
                    "warning",
                )
                return render_template("admin/issue_form.html", books=books, students=students)

            issue_date = date.today()
            due_date = issue_date + timedelta(days=app.config.get("LOAN_DAYS", 14))

            issue = BookIssue(
                book_id=book.id,
                student_id=student.id,
                issued_by=current_user.id,
                issue_date=issue_date,
                due_date=due_date,
                status="issued",
                remarks=remarks,
            )
            book.available_quantity -= 1
            db.session.add(issue)
            db.session.commit()

            flash(
                f"Issued '{book.title}' to {student.name}. Due date: {due_date.strftime('%d %b %Y')}.",
                "success",
            )
            return redirect(url_for("admin_issues"))

        return render_template("admin/issue_form.html", books=books, students=students)

    @app.route("/admin/issues/<int:issue_id>/return", methods=["POST"])
    @admin_required
    def admin_return_book(issue_id: int):
        issue = db.get_or_404(BookIssue, issue_id)
        if issue.status == "returned":
            flash("This book has already been returned.", "info")
            return redirect(url_for("admin_issues"))

        today = date.today()
        fine_rate = app.config.get("FINE_PER_DAY", 5)

        issue.return_date = today
        issue.status = "returned"
        issue.book.available_quantity = min(
            issue.book.total_quantity, issue.book.available_quantity + 1
        )

        days_overdue = issue.compute_days_overdue(as_of=today)
        if days_overdue > 0:
            amount = Decimal(days_overdue * fine_rate).quantize(Decimal("0.01"))
            if issue.fine is None:
                fine = Fine(
                    issue_id=issue.id,
                    student_id=issue.student_id,
                    days_overdue=days_overdue,
                    fine_per_day=Decimal(fine_rate).quantize(Decimal("0.01")),
                    amount=amount,
                    status="pending",
                )
                db.session.add(fine)
            else:
                issue.fine.days_overdue = days_overdue
                issue.fine.amount = amount
            flash(
                f"Returned '{issue.book.title}'. Overdue by {days_overdue} day(s); fine of ₹{amount} recorded.",
                "warning",
            )
        else:
            flash(f"Returned '{issue.book.title}' on time.", "success")

        db.session.commit()
        return redirect(url_for("admin_issues"))

    # ------------------------------------------------------------------
    # Fine Management
    # ------------------------------------------------------------------
    @app.route("/admin/fines")
    @admin_required
    def admin_fines():
        sync_overdue_records()

        q = request.args.get("q", "").strip()
        status = request.args.get("status", "all")

        query = Fine.query.join(Student).join(BookIssue).join(Book)
        if q:
            like_q = f"%{q}%"
            query = query.filter(
                or_(
                    Student.name.ilike(like_q),
                    Student.roll_number.ilike(like_q),
                    Book.title.ilike(like_q),
                )
            )
        if status in ("pending", "paid", "waived"):
            query = query.filter(Fine.status == status)

        fines = query.order_by(Fine.created_at.desc()).all()
        total_pending = db.session.query(
            func.coalesce(func.sum(Fine.amount), 0)
        ).filter(Fine.status == "pending").scalar()
        total_collected = db.session.query(
            func.coalesce(func.sum(Fine.amount), 0)
        ).filter(Fine.status == "paid").scalar()

        return render_template(
            "admin/fines.html",
            fines=fines,
            q=q,
            status=status,
            total_pending=total_pending,
            total_collected=total_collected,
        )

    @app.route("/admin/fines/<int:fine_id>/pay", methods=["POST"])
    @admin_required
    def admin_pay_fine(fine_id: int):
        fine = db.get_or_404(Fine, fine_id)
        if fine.issue.status != "returned":
            flash(
                "Please return the overdue book first so the final fine amount is finalized.",
                "warning",
            )
            return redirect(url_for("admin_fines"))

        fine.status = "paid"
        fine.paid_at = datetime.now(timezone.utc)
        db.session.commit()
        flash(f"Fine of ₹{fine.amount} marked as paid.", "success")
        return redirect(url_for("admin_fines"))

    @app.route("/admin/fines/<int:fine_id>/waive", methods=["POST"])
    @admin_required
    def admin_waive_fine(fine_id: int):
        fine = db.get_or_404(Fine, fine_id)
        if fine.issue.status != "returned":
            flash("Please return the overdue book before waiving the fine.", "warning")
            return redirect(url_for("admin_fines"))

        fine.status = "waived"
        db.session.commit()
        flash(f"Fine of ₹{fine.amount} waived.", "info")
        return redirect(url_for("admin_fines"))

    # ------------------------------------------------------------------
    # Reports (Issued & Returned Books)
    # ------------------------------------------------------------------
    @app.route("/admin/reports")
    @admin_required
    def admin_reports():
        sync_overdue_records()

        start_str = request.args.get("start_date", "").strip()
        end_str = request.args.get("end_date", "").strip()
        status = request.args.get("status", "all")

        query = BookIssue.query.join(Book).join(Student)
        if start_str:
            try:
                start_d = date.fromisoformat(start_str)
                query = query.filter(BookIssue.issue_date >= start_d)
            except ValueError:
                start_str = ""
        if end_str:
            try:
                end_d = date.fromisoformat(end_str)
                query = query.filter(BookIssue.issue_date <= end_d)
            except ValueError:
                end_str = ""
        if status in ("issued", "overdue", "returned"):
            query = query.filter(BookIssue.status == status)

        records = query.order_by(BookIssue.issue_date.desc()).all()
        return render_template(
            "admin/reports.html",
            records=records,
            start_date=start_str,
            end_date=end_str,
            status=status,
        )

    @app.route("/admin/reports/export")
    @admin_required
    def admin_reports_export():
        sync_overdue_records()

        start_str = request.args.get("start_date", "").strip()
        end_str = request.args.get("end_date", "").strip()
        status = request.args.get("status", "all")

        query = BookIssue.query.join(Book).join(Student)
        if start_str:
            try:
                query = query.filter(BookIssue.issue_date >= date.fromisoformat(start_str))
            except ValueError:
                pass
        if end_str:
            try:
                query = query.filter(BookIssue.issue_date <= date.fromisoformat(end_str))
            except ValueError:
                pass
        if status in ("issued", "overdue", "returned"):
            query = query.filter(BookIssue.status == status)

        records = query.order_by(BookIssue.issue_date.desc()).all()

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            [
                "Issue ID",
                "Book Title",
                "ISBN",
                "Student Name",
                "Roll Number",
                "Issue Date",
                "Due Date",
                "Return Date",
                "Status",
                "Fine (INR)",
            ]
        )
        for rec in records:
            fine_amt = rec.fine.amount if rec.fine else Decimal("0.00")
            writer.writerow(
                [
                    rec.id,
                    rec.book.title,
                    rec.book.isbn,
                    rec.student.name,
                    rec.student.roll_number,
                    rec.issue_date.isoformat(),
                    rec.due_date.isoformat(),
                    rec.return_date.isoformat() if rec.return_date else "",
                    rec.status,
                    f"{fine_amt:.2f}",
                ]
            )

        return Response(
            output.getvalue(),
            mimetype="text/csv",
            headers={
                "Content-Disposition": "attachment; filename=library_issues_report.csv"
            },
        )

    # ------------------------------------------------------------------
    # Student Portal
    # ------------------------------------------------------------------
    @app.route("/student/dashboard")
    @student_required
    def student_dashboard():
        sync_overdue_records()

        active_issues = (
            BookIssue.query.filter(
                BookIssue.student_id == current_user.id,
                BookIssue.status.in_(["issued", "overdue"]),
            )
            .order_by(BookIssue.due_date.asc())
            .all()
        )
        overdue_issues = [i for i in active_issues if i.status == "overdue"]
        pending_fines = Fine.query.filter_by(
            student_id=current_user.id, status="pending"
        ).all()
        pending_fine_sum = sum((f.amount for f in pending_fines), Decimal("0.00"))

        recent_books = Book.query.order_by(Book.created_at.desc()).limit(4).all()
        popular_books = (
            db.session.query(Book, func.count(BookIssue.id).label("issue_total"))
            .outerjoin(BookIssue, Book.id == BookIssue.book_id)
            .group_by(Book.id)
            .order_by(func.count(BookIssue.id).desc(), Book.title.asc())
            .limit(4)
            .all()
        )

        return render_template(
            "student/dashboard.html",
            active_issues=active_issues,
            overdue_issues=overdue_issues,
            pending_fine_sum=pending_fine_sum,
            recent_books=recent_books,
            popular_books=popular_books,
        )

    @app.route("/student/books")
    @student_required
    def student_books():
        q = request.args.get("q", "").strip()
        category = request.args.get("category", "").strip()
        only_available = request.args.get("available") == "1"

        query = Book.query
        if q:
            like_q = f"%{q}%"
            query = query.filter(
                or_(
                    Book.title.ilike(like_q),
                    Book.author.ilike(like_q),
                    Book.isbn.ilike(like_q),
                    Book.category.ilike(like_q),
                )
            )
        if category:
            query = query.filter(Book.category == category)
        if only_available:
            query = query.filter(Book.available_quantity > 0)

        books = query.order_by(Book.title.asc()).all()
        categories = [
            row[0]
            for row in db.session.query(Book.category)
            .distinct()
            .order_by(Book.category.asc())
            .all()
        ]
        return render_template(
            "student/books.html",
            books=books,
            categories=categories,
            q=q,
            selected_category=category,
            only_available=only_available,
        )

    @app.route("/student/history")
    @student_required
    def student_history():
        sync_overdue_records()

        issues = (
            BookIssue.query.filter_by(student_id=current_user.id)
            .order_by(BookIssue.created_at.desc())
            .all()
        )
        fines = (
            Fine.query.filter_by(student_id=current_user.id)
            .order_by(Fine.created_at.desc())
            .all()
        )
        return render_template("student/history.html", issues=issues, fines=fines)

    @app.route("/student/profile", methods=["GET", "POST"])
    @student_required
    def student_profile():
        if request.method == "POST":
            current_pw = request.form.get("current_password", "")
            new_pw = request.form.get("new_password", "")
            confirm_pw = request.form.get("confirm_password", "")

            if not current_user.check_password(current_pw):
                flash("Current password is incorrect.", "danger")
                return redirect(url_for("student_profile"))
            if len(new_pw) < 6:
                flash("New password must be at least 6 characters.", "danger")
                return redirect(url_for("student_profile"))
            if new_pw != confirm_pw:
                flash("New passwords do not match.", "danger")
                return redirect(url_for("student_profile"))

            current_user.set_password(new_pw)
            db.session.commit()
            flash("Password updated successfully.", "success")
            return redirect(url_for("student_profile"))

        return render_template("student/profile.html")

    # ------------------------------------------------------------------
    # CLI Helpers
    # ------------------------------------------------------------------
    @app.cli.command("init-db")
    def init_db_cmd():
        """Create all database tables."""
        db.create_all()
        click.echo("Database tables created.")

    @app.cli.command("seed-books")
    def seed_books_cmd():
        """Insert sample book records for testing (no user credentials)."""
        if Book.query.count() > 0:
            click.echo("Books table already has records; skipping seed.")
            return

        count = _seed_sample_books()
        click.echo(f"Seeded {count} sample books.")

    @app.cli.command("create-admin")
    @click.option("--username", prompt=True)
    @click.option("--full-name", prompt=True)
    @click.option("--email", prompt=True)
    @click.option("--password", prompt=True, hide_input=True, confirmation_prompt=True)
    def create_admin_cmd(username, full_name, email, password):
        """Create an administrator account interactively."""
        if Admin.query.filter(
            or_(Admin.username == username, Admin.email == email.lower())
        ).first():
            click.echo("Error: Username or email already exists.")
            return
        admin = Admin(username=username, full_name=full_name, email=email.lower())
        admin.set_password(password)
        db.session.add(admin)
        db.session.commit()
        click.echo(f"Administrator '{username}' created successfully.")

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
