Student Time Bank backend (student side)

Quick start

1. Install dependencies (use your Python environment):

```powershell
python -m pip install -r requirements.txt
```

2. Ensure MySQL is running and update credentials in `app.py` if needed.
3. Run the app:

```powershell
python app.py
```

Notes

- The app creates the database `student_time_bank` and required tables on first run if the MySQL user has privileges.
- Uploads are stored under `uploads/`.
