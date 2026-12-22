import unittest
from datetime import date, timedelta
from decimal import Decimal

from app import create_app
from config import TestConfig
from models import Admin, Book, BookIssue, Fine, Student, db


class SmartLibraryTestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.client = self.app.test_client()
        with self.app.app_context():
            db.create_all()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def _create_admin_via_setup(self):
        return self.client.post(
            "/setup",
            data={
                "full_name": "Library Admin",
                "username": "admin_test",
                "email": "admin@college.edu",
                "password": "StrongPassword123",
                "confirm_password": "StrongPassword123",
            },
            follow_redirects=True,
        )

    def _login_admin(self):
        return self.client.post(
            "/login",
            data={
                "role": "admin",
                "identifier": "admin_test",
                "password": "StrongPassword123",
            },
            follow_redirects=True,
        )

    def test_initial_setup_and_admin_login(self):
        resp = self.client.get("/", follow_redirects=True)
        self.assertIn(b"First-Time Library Setup", resp.data)

        setup_resp = self._create_admin_via_setup()
        self.assertIn(b"Administrator account created", setup_resp.data)

        login_resp = self._login_admin()
        self.assertIn(b"Admin Dashboard", login_resp.data)

    def test_book_student_issue_return_and_fine_workflow(self):
        self._create_admin_via_setup()
        self._login_admin()

        # Add a book with 1 copy
        resp = self.client.post(
            "/admin/books/add",
            data={
                "title": "Clean Code",
                "author": "Robert C. Martin",
                "isbn": "978-0132350884",
                "category": "Software Engineering",
                "total_quantity": "1",
            },
            follow_redirects=True,
        )
        self.assertIn(b"added successfully", resp.data)

        # Register a student
        resp = self.client.post(
            "/admin/students/add",
            data={
                "name": "Aarav Sharma",
                "roll_number": "CS2026001",
                "department": "Computer Science",
                "email": "aarav@college.edu",
                "phone": "9876543210",
                "password": "StudentPass123",
            },
            follow_redirects=True,
        )
        self.assertIn(b"registered", resp.data)

        with self.app.app_context():
            book = Book.query.first()
            student = Student.query.first()
            book_id = book.id
            student_id = student.id

        # Issue book
        resp = self.client.post(
            "/admin/issues/new",
            data={"book_id": str(book_id), "student_id": str(student_id)},
            follow_redirects=True,
        )
        self.assertIn(b"Issued &#39;Clean Code&#39;", resp.data)

        # Verify available_quantity became 0 and cannot issue again
        with self.app.app_context():
            book = db.session.get(Book, book_id)
            self.assertEqual(book.available_quantity, 0)
            issue = BookIssue.query.first()
            self.assertEqual(issue.due_date, issue.issue_date + timedelta(days=14))
            # Simulate 3 days overdue
            issue.due_date = date.today() - timedelta(days=3)
            issue_id = issue.id
            db.session.commit()

        # Check dashboard triggers overdue sync & ₹15.00 fine
        dash = self.client.get("/admin/dashboard")
        self.assertIn(b"15.00", dash.data)

        # Return book and verify quantity restored & fine created
        ret = self.client.post(f"/admin/issues/{issue_id}/return", follow_redirects=True)
        self.assertIn(b"Overdue by 3 day(s)", ret.data)

        with self.app.app_context():
            book = db.session.get(Book, book_id)
            self.assertEqual(book.available_quantity, 1)
            fine = Fine.query.filter_by(issue_id=issue_id).first()
            self.assertIsNotNone(fine)
            self.assertEqual(fine.amount, Decimal("15.00"))
            self.assertEqual(fine.status, "pending")
            fine_id = fine.id

        # Pay fine
        pay = self.client.post(f"/admin/fines/{fine_id}/pay", follow_redirects=True)
        self.assertIn(b"marked as paid", pay.data)

        # Logout admin and test student portal login
        self.client.post("/logout", follow_redirects=True)
        s_login = self.client.post(
            "/login",
            data={
                "role": "student",
                "identifier": "CS2026001",
                "password": "StudentPass123",
            },
            follow_redirects=True,
        )
        self.assertIn(b"Student Dashboard", s_login.data)

        s_books = self.client.get("/student/books?q=Clean")
        self.assertIn(b"Clean Code", s_books.data)

    def test_student_self_registration_and_case_insensitive_roll_login(self):
        self._create_admin_via_setup()

        reg = self.client.post(
            "/student/register",
            data={
                "name": "Priya Patel",
                "roll_number": "cs2026002",
                "department": "Information Technology",
                "email": "priya@college.edu",
                "phone": "9876501234",
                "password": "StudentPass456",
                "confirm_password": "StudentPass456",
            },
            follow_redirects=True,
        )
        self.assertIn(b"Registration successful", reg.data)

        # Login with lowercase roll number
        login_resp = self.client.post(
            "/login",
            data={
                "role": "student",
                "identifier": "cs2026002",
                "password": "StudentPass456",
            },
            follow_redirects=True,
        )
        self.assertIn(b"Student Dashboard", login_resp.data)


if __name__ == "__main__":
    unittest.main()
