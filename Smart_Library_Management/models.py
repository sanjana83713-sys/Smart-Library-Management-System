from datetime import date, datetime, timezone
from decimal import Decimal
from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import check_password_hash, generate_password_hash

db = SQLAlchemy()


class Admin(UserMixin, db.Model):
    __tablename__ = "admins"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    full_name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(
        db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc)
    )

    issued_records = db.relationship("BookIssue", back_populates="issuer", lazy="dynamic")

    @property
    def role(self) -> str:
        return "admin"

    def get_id(self) -> str:
        return f"admin:{self.id}"

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)


class Student(UserMixin, db.Model):
    __tablename__ = "students"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False, index=True)
    roll_number = db.Column(db.String(30), unique=True, nullable=False)
    department = db.Column(db.String(80), nullable=False, index=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(
        db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc)
    )

    issues = db.relationship("BookIssue", back_populates="student", lazy="dynamic")
    fines = db.relationship("Fine", back_populates="student", lazy="dynamic")

    @property
    def role(self) -> str:
        return "student"

    def get_id(self) -> str:
        return f"student:{self.id}"

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    @property
    def active_issues_count(self) -> int:
        return self.issues.filter(BookIssue.status.in_(["issued", "overdue"])).count()

    @property
    def pending_fine_total(self) -> Decimal:
        total = Decimal("0.00")
        for fine in self.fines.filter_by(status="pending").all():
            total += fine.amount
        return total


class Book(db.Model):
    __tablename__ = "books"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False, index=True)
    author = db.Column(db.String(150), nullable=False, index=True)
    isbn = db.Column(db.String(20), unique=True, nullable=False)
    category = db.Column(db.String(80), nullable=False, index=True)
    publisher = db.Column(db.String(120), nullable=True)
    publication_year = db.Column(db.Integer, nullable=True)
    shelf_location = db.Column(db.String(50), nullable=True)
    description = db.Column(db.Text, nullable=True)
    total_quantity = db.Column(db.Integer, nullable=False, default=1)
    available_quantity = db.Column(db.Integer, nullable=False, default=1)
    created_at = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(
        db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc)
    )

    issues = db.relationship("BookIssue", back_populates="book", lazy="dynamic")

    @property
    def issued_count(self) -> int:
        return max(0, self.total_quantity - self.available_quantity)

    @property
    def availability_status(self) -> str:
        if self.available_quantity <= 0:
            return "Out of Stock"
        if self.available_quantity <= 2:
            return "Low Stock"
        return "Available"


class BookIssue(db.Model):
    __tablename__ = "book_issues"

    id = db.Column(db.Integer, primary_key=True)
    book_id = db.Column(db.Integer, db.ForeignKey("books.id"), nullable=False)
    student_id = db.Column(db.Integer, db.ForeignKey("students.id"), nullable=False)
    issued_by = db.Column(db.Integer, db.ForeignKey("admins.id"), nullable=True)
    issue_date = db.Column(db.Date, nullable=False, default=date.today)
    due_date = db.Column(db.Date, nullable=False)
    return_date = db.Column(db.Date, nullable=True)
    status = db.Column(
        db.Enum("issued", "returned", "overdue", name="issue_status_enum"),
        nullable=False,
        default="issued",
        index=True,
    )
    remarks = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))

    book = db.relationship("Book", back_populates="issues")
    student = db.relationship("Student", back_populates="issues")
    issuer = db.relationship("Admin", back_populates="issued_records")
    fine = db.relationship(
        "Fine", back_populates="issue", uselist=False, cascade="all, delete-orphan"
    )

    def compute_days_overdue(self, as_of: date | None = None) -> int:
        ref_date = self.return_date or as_of or date.today()
        if ref_date > self.due_date:
            return (ref_date - self.due_date).days
        return 0

    def compute_fine_amount(self, fine_per_day: int = 5, as_of: date | None = None) -> Decimal:
        days = self.compute_days_overdue(as_of=as_of)
        return Decimal(days * fine_per_day).quantize(Decimal("0.01"))

    @property
    def is_overdue(self) -> bool:
        if self.status == "returned":
            return False
        return date.today() > self.due_date


class Fine(db.Model):
    __tablename__ = "fines"

    id = db.Column(db.Integer, primary_key=True)
    issue_id = db.Column(
        db.Integer, db.ForeignKey("book_issues.id"), unique=True, nullable=False
    )
    student_id = db.Column(db.Integer, db.ForeignKey("students.id"), nullable=False)
    days_overdue = db.Column(db.Integer, nullable=False, default=0)
    fine_per_day = db.Column(db.Numeric(10, 2), nullable=False, default=Decimal("5.00"))
    amount = db.Column(db.Numeric(10, 2), nullable=False, default=Decimal("0.00"))
    status = db.Column(
        db.Enum("pending", "paid", "waived", name="fine_status_enum"),
        nullable=False,
        default="pending",
        index=True,
    )
    paid_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(
        db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc)
    )

    issue = db.relationship("BookIssue", back_populates="fine")
    student = db.relationship("Student", back_populates="fines")
