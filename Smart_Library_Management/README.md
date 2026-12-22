# Smart Library Management System

A full-stack **Smart Library Management System** built with **Python Flask**, **Flask-SQLAlchemy**, **Flask-Login**, **MySQL**, and **Bootstrap 5**. Designed for college academic demonstration with an Admin Console and a Student Portal.

## Features

### Admin Console
- **Secure Authentication**: First-time `/setup` wizard (no hardcoded credentials), Werkzeug password hashing, CSRF protection, and profile/password management.
- **Smart Dashboard**: Live counts for total books/copies, registered students, available books, issued books, overdue books, and pending fines, plus Overdue Notifications, Popular Books, Recently Added Books, and Recently Issued Books.
- **Book Management (CRUD)**: Add, edit, delete (protected if issue history exists), search by title/author/ISBN/category, and filter by availability (`Available`, `Low Stock`, `Out of Stock`).
- **Student Management (CRUD)**: Register, edit, search by name/roll number, filter by department, and safely delete/deactivate students.
- **Book Issue & Return**: Automatically records issue date, sets a **14-day** return deadline, prevents issuing out-of-stock books, updates `available_quantity`, and records return dates.
- **Fine Management**: Automatically detects overdue books, calculates **₹5/day** after the due date, tracks pending/paid/waived fines, and updates on return.
- **Reports**: Filter issued/returned books by date range and status, print reports, or export to CSV.

### Student Portal
- **Student Login**: Sign in using Roll Number or Email.
- **Dashboard**: View active borrowed books, due dates, overdue alerts, pending fines, popular books, and recently added books.
- **Browse & Search Books**: Search catalog by title, author, ISBN, category, and availability.
- **Borrowing History & Fines**: Full loan history and fine status breakdown.
- **Profile**: View registered academic details and update portal password.

---

## Project Structure

```text
Smart_Library_Management/
├── app.py                  # Flask application, routes, CLI commands
├── config.py               # Environment & MySQL SQLAlchemy configuration
├── models.py               # SQLAlchemy models (admins, students, books, book_issues, fines)
├── requirements.txt        # Python dependencies
├── .env.example            # Environment variable template
├── database/
│   ├── schema.sql          # MySQL 8.0+ table definitions & constraints
│   └── sample_data.sql     # 12 sample academic book records (no user credentials)
├── static/
│   ├── css/style.css       # White & blue theme, sticky tables, print styles
│   ├── js/app.js           # Login role tabs, password toggle, confirmations
│   └── images/library-logo.svg
├── templates/
│   ├── base.html
│   ├── login.html
│   ├── setup.html
│   ├── admin/              # dashboard, books, book_form, students, student_form, issues, issue_form, fines, reports, profile
│   └── student/            # dashboard, books, history, profile
└── tests/
    └── test_app.py         # Automated end-to-end unit tests
```

---

## Installation & Setup (VS Code + MySQL)

### 1. Prerequisites
- **Python 3.10+**
- **MySQL Server 8.0+** (or XAMPP/MySQL Workbench)
- **VS Code** with the Python extension

### 2. Open Project in VS Code
1. Open VS Code and open the `Smart_Library_Management` folder (`File > Open Folder...`).
2. Open the integrated terminal (`Ctrl + ~`).

### 3. Create Virtual Environment & Install Dependencies
On **Windows (PowerShell)**:
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 4. Configure MySQL Database
1. Ensure your MySQL service is running (`MYSQL80` on Windows).
2. Run the schema script and sample book data in MySQL Workbench or the MySQL CLI:
   ```sql
   SOURCE database/schema.sql;
   SOURCE database/sample_data.sql;
   ```
   *(Alternatively, create the `smart_library_db` database in MySQL, then run `flask init-db` and `flask seed-books` after step 5.)*

### 5. Configure Environment Variables
1. Copy `.env.example` to `.env`:
   ```powershell
   Copy-Item .env.example .env
   ```
2. Edit `.env` with your MySQL credentials and a strong random `SECRET_KEY`:
   ```env
   SECRET_KEY=your-long-random-secret-key
   DB_HOST=localhost
   DB_PORT=3306
   DB_USER=root
   DB_PASSWORD=your_mysql_password
   DB_NAME=smart_library_db
   ```

### 6. Run the Application
```powershell
python app.py
```
Open your browser and visit `http://127.0.0.1:5000`.
- On your first visit, you will be guided to **`/setup`** to create the initial Administrator account (or run `flask create-admin` in the terminal).
- Once logged in as Admin, you can register students and start issuing books.

### 7. Run Automated Tests
```powershell
python -m unittest discover -s tests -v
```
