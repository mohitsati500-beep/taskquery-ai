INSERT INTO tasks (title, description, status)
SELECT 'Draft project brief', 'Outline the project goals', 'pending'
WHERE NOT EXISTS (SELECT 1 FROM tasks WHERE title = 'Draft project brief');

INSERT INTO tasks (title, description, status)
SELECT 'Review dashboard', 'Review the first interface draft', 'in_progress'
WHERE NOT EXISTS (SELECT 1 FROM tasks WHERE title = 'Review dashboard');

INSERT INTO tasks (title, description, status)
SELECT 'Create task schema', 'Set up the SQLite table', 'completed'
WHERE NOT EXISTS (SELECT 1 FROM tasks WHERE title = 'Create task schema');
