-- Smart Library Management System - Sample Book Records
-- Note: No hardcoded user login credentials are included.
-- Create your admin account via the web /setup page or `flask create-admin`.

USE smart_library_db;

INSERT INTO books (title, author, isbn, category, publisher, publication_year, shelf_location, description, total_quantity, available_quantity)
VALUES
    ('Introduction to Algorithms', 'Thomas H. Cormen, Charles E. Leiserson', '978-0262046305', 'Computer Science', 'MIT Press', 2022, 'CS-A1', 'Comprehensive textbook covering data structures, graph algorithms, dynamic programming, and NP-completeness.', 6, 6),
    ('Clean Code: A Handbook of Agile Software Craftsmanship', 'Robert C. Martin', '978-0132350884', 'Software Engineering', 'Prentice Hall', 2008, 'CS-B2', 'Practical principles and patterns for writing readable, maintainable, and testable code.', 5, 5),
    ('Database System Concepts', 'Abraham Silberschatz, Henry F. Korth', '978-0078022159', 'Database Systems', 'McGraw-Hill', 2019, 'CS-C1', 'Core concepts of relational databases, SQL, transaction management, and query optimization.', 4, 4),
    ('Operating System Concepts', 'Abraham Silberschatz, Peter B. Galvin', '978-1119800361', 'Operating Systems', 'Wiley', 2021, 'CS-C3', 'Foundational guide to process scheduling, memory management, concurrency, and file systems.', 4, 4),
    ('Computer Networking: A Top-Down Approach', 'James F. Kurose, Keith W. Ross', '978-0136681557', 'Networking', 'Pearson', 2020, 'CS-D1', 'Application-layer down to physical-layer exploration of modern computer networks and protocols.', 3, 3),
    ('Artificial Intelligence: A Modern Approach', 'Stuart Russell, Peter Norvig', '978-0134610993', 'Artificial Intelligence', 'Pearson', 2020, 'AI-A1', 'Authoritative reference on search, logic, probabilistic reasoning, machine learning, and robotics.', 5, 5),
    ('Python Crash Course', 'Eric Matthes', '978-1718502703', 'Programming', 'No Starch Press', 2023, 'PR-A2', 'Hands-on, project-based introduction to Python programming, data visualization, and web apps.', 7, 7),
    ('Flask Web Development', 'Miguel Grinberg', '978-1491991732', 'Web Development', 'O''Reilly Media', 2018, 'WD-B1', 'Developing full-stack web applications with Python, Flask, SQLAlchemy, and Jinja2.', 4, 4),
    ('Discrete Mathematics and Its Applications', 'Kenneth H. Rosen', '978-1259676512', 'Mathematics', 'McGraw-Hill', 2018, 'MA-A1', 'Logic, proofs, combinatorics, graph theory, and discrete structures for computer science.', 6, 6),
    ('Linear Algebra Done Right', 'Sheldon Axler', '978-3031410253', 'Mathematics', 'Springer', 2024, 'MA-B2', 'Vector spaces, linear maps, eigenvalues, and inner product spaces with conceptual clarity.', 3, 3),
    ('Digital Design and Computer Architecture', 'Sarah Harris, David Harris', '978-0128200643', 'Electronics', 'Morgan Kaufmann', 2021, 'EC-A1', 'From logic gates and Verilog/VHDL to RISC-V processor microarchitecture.', 4, 4),
    ('Engineering Mechanics: Statics & Dynamics', 'R. C. Hibbeler', '978-0134814971', 'Mechanical Engineering', 'Pearson', 2019, 'ME-A1', 'Force systems, equilibrium, kinematics, and kinetics for undergraduate engineering.', 3, 3)
ON DUPLICATE KEY UPDATE
    title = VALUES(title),
    author = VALUES(author);
