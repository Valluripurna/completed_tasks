from flask import Flask, request, jsonify, send_from_directory
import os
import uuid
from werkzeug.utils import secure_filename
import mysql.connector
from datetime import datetime
from flask_cors import CORS

app = Flask(__name__)
CORS(app)

# Simple API key for demo auth (set API_KEY env var to override)
API_KEY = os.environ.get('API_KEY', 'devkey')


@app.before_request
def check_api_key():
    # Allow GET and OPTIONS without API key. Require X-API-KEY for state-changing requests.
    if request.method in ('POST', 'PUT', 'DELETE'):
        # allow static file serving and uploads without key
        if request.path.startswith('/uploads') or request.path in ('/', '/student_dashboard.html'):
            return None
        key = request.headers.get('X-API-KEY')
        if key != API_KEY:
            return jsonify({'error': 'Unauthorized - missing or invalid X-API-KEY header'}), 401

# Configuration
UPLOAD_FOLDER = 'uploads'
PROFILE_PIC_FOLDER = os.path.join(UPLOAD_FOLDER, 'profile_pics')
CERT_FOLDER = os.path.join(UPLOAD_FOLDER, 'certifications')
TASK_MEDIA_FOLDER = os.path.join(UPLOAD_FOLDER, 'task_media')

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'pdf', 'mp4'}

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['PROFILE_PIC_FOLDER'] = PROFILE_PIC_FOLDER
app.config['CERT_FOLDER'] = CERT_FOLDER
app.config['TASK_MEDIA_FOLDER'] = TASK_MEDIA_FOLDER

# Ensure upload folders exist
os.makedirs(PROFILE_PIC_FOLDER, exist_ok=True)
os.makedirs(CERT_FOLDER, exist_ok=True)
os.makedirs(TASK_MEDIA_FOLDER, exist_ok=True)

# MySQL Configuration
db_config = {
    'host': 'localhost',
    'user': 'root',
    'password': 'Purnavalluri03@',
    'database': 'senior_time_bank'
}

def get_db_connection():
    return mysql.connector.connect(**db_config)

# Helper functions
def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def create_tables():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Create students table if not exists
    cursor.execute('''CREATE TABLE IF NOT EXISTS students (
                      id VARCHAR(50) PRIMARY KEY,
                      name VARCHAR(100),
                      grade VARCHAR(50),
                      school VARCHAR(100),
                      email VARCHAR(100),
                      phone VARCHAR(20),
                      profile_image VARCHAR(255),
                      coins INT DEFAULT 0,
                      rating FLOAT DEFAULT 0,
                      completed_tasks INT DEFAULT 0,
                      hours_volunteered FLOAT DEFAULT 0)''')
    
    # Create tasks table if not exists
    cursor.execute('''CREATE TABLE IF NOT EXISTS tasks (
                      id VARCHAR(50) PRIMARY KEY,
                      student_id VARCHAR(50),
                      title VARCHAR(100),
                      status ENUM('new', 'upcoming', 'completed', 'rejected', 'cancelled'),
                      senior_info TEXT,
                      location TEXT,
                      details TEXT,
                      scheduled_time DATETIME,
                      completed_date DATETIME,
                      time_spent FLOAT,
                      coins_earned INT,
                      feedback TEXT,
                      rating INT,
                      FOREIGN KEY (student_id) REFERENCES students(id))''')
    
    # Create certifications table if not exists
    cursor.execute('''CREATE TABLE IF NOT EXISTS certifications (
                      id VARCHAR(50) PRIMARY KEY,
                      student_id VARCHAR(50),
                      name VARCHAR(100),
                      organization VARCHAR(100),
                      issue_date DATE,
                      expiry_date DATE,
                      cert_number VARCHAR(100),
                      file_path VARCHAR(255),
                      FOREIGN KEY (student_id) REFERENCES students(id))''')
    
    # Create location_history table if not exists
    cursor.execute('''CREATE TABLE IF NOT EXISTS location_history (
                      id VARCHAR(50) PRIMARY KEY,
                      student_id VARCHAR(50),
                      latitude FLOAT,
                      longitude FLOAT,
                      accuracy FLOAT,
                      timestamp DATETIME,
                      task_id VARCHAR(50),
                      FOREIGN KEY (student_id) REFERENCES students(id),
                      FOREIGN KEY (task_id) REFERENCES tasks(id))''')
    
    # Create interests table if not exists
    cursor.execute('''CREATE TABLE IF NOT EXISTS interests (
                      student_id VARCHAR(50),
                      interest VARCHAR(50),
                      PRIMARY KEY (student_id, interest),
                      FOREIGN KEY (student_id) REFERENCES students(id))''')
    
    cursor.close()
    conn.close()

# --- Replace previous guarded create_tables() call with robust DB initialization ---
DB_AVAILABLE = False

def init_db():
    global DB_AVAILABLE
    try:
        # Try to connect to MySQL server (without specifying database) to validate credentials
        tmp_conn = mysql.connector.connect(
            host=db_config['host'],
            user=db_config['user'],
            password=db_config['password'],
            connection_timeout=5
        )
        tmp_conn.autocommit = True
        tmp_cursor = tmp_conn.cursor()
        # Create database if it doesn't exist
        tmp_cursor.execute(f"CREATE DATABASE IF NOT EXISTS {db_config['database']} CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
        tmp_cursor.close()
        tmp_conn.close()

        # Now create tables using the configured database
        create_tables()

        DB_AVAILABLE = True
        print("MySQL: database and tables are ready. DB_AVAILABLE =", DB_AVAILABLE)
        # Seed a default demo student to satisfy FK constraints for quick start
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute('''INSERT IGNORE INTO students (id, name) VALUES (%s, %s)''',
                           ('student123', 'Demo Student'))
            conn.commit()
            cursor.close()
            conn.close()
        except Exception as seed_err:
            print('Warning: could not seed default student:', seed_err)
    except mysql.connector.Error as e:
        DB_AVAILABLE = False
        print("MySQL initialization failed. Database write operations will return errors until DB is fixed:", e)

# Run initialization
init_db()

# Helper DB-only functions (raise or return None when DB is unavailable)
def db_get_student(student_id):
    if not DB_AVAILABLE:
        return None
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute('SELECT * FROM students WHERE id = %s', (student_id,))
    student = cursor.fetchone()
    cursor.close()
    conn.close()
    return student

def db_upsert_student(student_id, data):
    if not DB_AVAILABLE:
        raise RuntimeError('Database unavailable')
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''INSERT INTO students (id, name, grade, school, email, phone)
                      VALUES (%s, %s, %s, %s, %s, %s)
                      ON DUPLICATE KEY UPDATE
                      name = VALUES(name),
                      grade = VALUES(grade),
                      school = VALUES(school),
                      email = VALUES(email),
                      phone = VALUES(phone)''',
                   (student_id, data.get('name'), data.get('grade'),
                    data.get('school'), data.get('email'), data.get('phone')))
    conn.commit()
    # fetch updated record with dictionary cursor
    cursor = conn.cursor(dictionary=True)
    cursor.execute('SELECT * FROM students WHERE id = %s', (student_id,))
    row = cursor.fetchone()
    cursor.close()
    conn.close()
    return row

def db_update_profile_image(student_id, image_path):
    if not DB_AVAILABLE:
        raise RuntimeError('Database unavailable')
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('UPDATE students SET profile_image = %s WHERE id = %s', (image_path, student_id))
    conn.commit()
    cursor = conn.cursor(dictionary=True)
    cursor.execute('SELECT * FROM students WHERE id = %s', (student_id,))
    student = cursor.fetchone()
    cursor.close()
    conn.close()
    return student

def db_get_certifications(student_id):
    if not DB_AVAILABLE:
        return []
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute('SELECT * FROM certifications WHERE student_id = %s', (student_id,))
    certs = cursor.fetchall()
    cursor.close()
    conn.close()
    return certs

def db_add_certification(student_id, data):
    if not DB_AVAILABLE:
        raise RuntimeError('Database unavailable')
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''INSERT INTO certifications 
                      (id, student_id, name, organization, issue_date, expiry_date, cert_number)
                      VALUES (%s, %s, %s, %s, %s, %s, %s)''',
                   (str(datetime.now().timestamp()), student_id, data['name'], data['organization'],
                    data['issue_date'], data.get('expiry_date'), data.get('cert_number', '')))
    conn.commit()
    cursor.close()
    conn.close()
    return {'status': 'success'}

def db_get_tasks(student_id):
    if not DB_AVAILABLE:
        return {'new': [], 'upcoming': [], 'completed': []}
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute('SELECT * FROM tasks WHERE student_id IS NULL AND status = "new"')
    new_tasks = cursor.fetchall()
    cursor.execute('SELECT * FROM tasks WHERE student_id = %s AND status = "upcoming"', (student_id,))
    upcoming_tasks = cursor.fetchall()
    cursor.execute('SELECT * FROM tasks WHERE student_id = %s AND status = "completed"', (student_id,))
    completed_tasks = cursor.fetchall()
    cursor.close()
    conn.close()
    return {'new': new_tasks, 'upcoming': upcoming_tasks, 'completed': completed_tasks}

def db_accept_task(task_id, student_id):
    if not DB_AVAILABLE:
        raise RuntimeError('Database unavailable')
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('UPDATE tasks SET student_id = %s, status = "upcoming" WHERE id = %s', (student_id, task_id))
    conn.commit()
    cursor.close()
    conn.close()
    return {'status': 'success'}

def db_update_task_status(task_id, student_id, status):
    if not DB_AVAILABLE:
        raise RuntimeError('Database unavailable')
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('UPDATE tasks SET status = %s WHERE id = %s AND student_id = %s', (status, task_id, student_id))
    conn.commit()
    cursor.close()
    conn.close()
    return {'status': 'success'}

def db_submit_task_feedback(task_id, data):
    if not DB_AVAILABLE:
        raise RuntimeError('Database unavailable')
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''UPDATE tasks SET 
                      status = "completed",
                      completed_date = %s,
                      time_spent = %s,
                      feedback = %s,
                      rating = %s
                      WHERE id = %s AND student_id = %s''',
                   (datetime.now(), data['timeSpent'], data['feedback'],
                    data.get('rating', 5), task_id, data['studentId']))
    cursor.execute('''UPDATE students SET 
                      completed_tasks = completed_tasks + 1,
                      hours_volunteered = hours_volunteered + %s,
                      coins = coins + %s
                      WHERE id = %s''',
                   (data['timeSpent'], int(float(data['timeSpent']) * 100), data['studentId']))
    conn.commit()
    cursor.close()
    conn.close()
    return {'status': 'success'}

def db_save_location(data):
    if not DB_AVAILABLE:
        raise RuntimeError('Database unavailable')
    conn = get_db_connection()
    cursor = conn.cursor()
    # Accept both {lat,lng} and {latitude,longitude}
    lat = data.get('lat', data.get('latitude'))
    lng = data.get('lng', data.get('longitude'))
    acc = data.get('accuracy')
    cursor.execute('''INSERT INTO location_history 
                      (id, student_id, latitude, longitude, accuracy, timestamp) 
                      VALUES (%s, %s, %s, %s, %s, %s)''',
                   (str(datetime.now().timestamp()), data['studentId'],
                    lat, lng, acc, datetime.now()))
    conn.commit()
    cursor.close()
    conn.close()
    return {'status': 'success'}

def db_get_location_history(student_id):
    if not DB_AVAILABLE:
        return []
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute('SELECT * FROM location_history WHERE student_id = %s ORDER BY timestamp DESC', (student_id,))
    history = cursor.fetchall()
    cursor.close()
    conn.close()
    return history

def db_get_interests(student_id):
    if not DB_AVAILABLE:
        return []
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('SELECT interest FROM interests WHERE student_id = %s', (student_id,))
    interests = [row[0] for row in cursor.fetchall()]
    cursor.close()
    conn.close()
    return interests

def db_set_interests(student_id, interests):
    if not DB_AVAILABLE:
        raise RuntimeError('Database unavailable')
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('DELETE FROM interests WHERE student_id = %s', (student_id,))
    for interest in interests:
        cursor.execute('INSERT INTO interests (student_id, interest) VALUES (%s, %s)', (student_id, interest))
    conn.commit()
    cursor.close()
    conn.close()
    return {'status': 'success'}

# API Routes
@app.route('/api/tasks', methods=['POST'])
def create_task_from_senior():
    """Allow creating a new task (senior request) directly via the student backend as a fallback.
    This mirrors the senior backend's create_task so the senior UI can still work if only this server is running.
    """
    data = request.get_json() or {}
    required_fields = ['type', 'preferred_date', 'preferred_time']
    if not all(field in data and data[field] for field in required_fields):
        return jsonify({'error': 'Missing required fields'}), 400
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        task_id = str(uuid.uuid4())
        scheduled = f"{data.get('preferred_date','')} {data.get('preferred_time','')}" if data.get('preferred_date') else None
        cursor.execute('''
            INSERT INTO tasks (id, title, status, senior_info, details, scheduled_time, location)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        ''', (
            task_id,
            data.get('type') or data.get('title'),
            'new',
            data.get('senior_info', ''),
            data.get('details', ''),
            scheduled,
            data.get('location', '')
        ))
        conn.commit()
        cursor.close()
        conn.close()
        return jsonify({'message': 'Task created successfully', 'task_id': task_id}), 201
    except Exception as e:
        return jsonify({'error': str(e)}), 500
@app.route('/api/students/<student_id>', methods=['GET', 'PUT'])
def student_profile(student_id):
    if request.method == 'GET':
        student = db_get_student(student_id)
        if student is None:
            return jsonify({'error': 'Student not found or DB unavailable'}), 404
        return jsonify(student)
    else:
        if not DB_AVAILABLE:
            return jsonify({'error': 'Database unavailable. Fix DB connection to store profile.'}), 500
        data = request.get_json()
        try:
            updated_student = db_upsert_student(student_id, data)
            return jsonify(updated_student)
        except Exception as e:
            return jsonify({'error': str(e)}), 500

@app.route('/api/students/<student_id>/picture', methods=['POST'])
def upload_profile_picture(student_id):
    if not DB_AVAILABLE:
        return jsonify({'error': 'Database unavailable. Fix DB connection to store profile picture path.'}), 500
    if 'profile_pic' not in request.files:
        return jsonify({'error': 'No file part'}), 400
    file = request.files['profile_pic']
    if file.filename == '':
        return jsonify({'error': 'No selected file'}), 400
    if file and allowed_file(file.filename):
        filename = secure_filename(f"{student_id}_{datetime.now().timestamp()}.{file.filename.rsplit('.', 1)[1].lower()}")
        filepath = os.path.join(app.config['PROFILE_PIC_FOLDER'], filename)
        file.save(filepath)
        public_path = f"/uploads/profile_pics/{filename}"
        try:
            updated_student = db_update_profile_image(student_id, public_path)
            return jsonify(updated_student)
        except Exception as e:
            return jsonify({'error': str(e)}), 500
    return jsonify({'error': 'File type not allowed'}), 400

@app.route('/api/location', methods=['POST'])
def share_location():
    if not DB_AVAILABLE:
        return jsonify({'error': 'Database unavailable. Fix DB connection to save location.'}), 500
    data = request.get_json()
    try:
        result = db_save_location(data)
        return jsonify(result)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/location/<student_id>', methods=['GET'])
def get_location_history(student_id):
    history = db_get_location_history(student_id)
    return jsonify(history)

@app.route('/api/tasks/<student_id>', methods=['GET'])
def get_student_tasks(student_id):
    tasks = db_get_tasks(student_id)
    return jsonify(tasks)

@app.route('/api/tasks/<task_id>/accept', methods=['POST'])
def accept_task(task_id):
    data = request.get_json() or {}
    student_id = data.get('studentId') or request.args.get('studentId')
    if not student_id:
        return jsonify({'error': 'studentId required'}), 400
    try:
        result = db_accept_task(task_id, student_id)
        return jsonify(result)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/tasks/<task_id>/<action>', methods=['POST'])
def task_action(task_id, action):
    data = request.get_json() or {}
    student_id = data.get('studentId') or request.args.get('studentId')
    if not student_id:
        return jsonify({'error': 'studentId required'}), 400
    if action not in ('reject', 'cancel'):
        return jsonify({'error': 'invalid action'}), 400
    status = 'rejected' if action == 'reject' else 'cancelled'
    try:
        result = db_update_task_status(task_id, student_id, status)
        return jsonify(result)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/tasks/<task_id>/feedback', methods=['POST'])
def submit_task_feedback(task_id):
    data = request.get_json() or {}
    # minimal validation
    if not data.get('studentId') or 'timeSpent' not in data or 'feedback' not in data:
        return jsonify({'error': 'studentId, timeSpent and feedback are required'}), 400
    try:
        result = db_submit_task_feedback(task_id, data)
        return jsonify(result)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/tasks/<task_id>/media', methods=['POST'])
def upload_task_media(task_id):
    if 'photo' not in request.files and 'video' not in request.files:
        return jsonify({'error': 'No files uploaded'}), 400
    try:
        # save files to disk (works even if DB is offline)
        if 'photo' in request.files and request.files['photo'].filename != '':
            photo = request.files['photo']
            if photo and allowed_file(photo.filename):
                filename = secure_filename(f"{task_id}photo{datetime.now().timestamp()}.{photo.filename.rsplit('.', 1)[1].lower()}")
                filepath = os.path.join(app.config['TASK_MEDIA_FOLDER'], filename)
                photo.save(filepath)
        if 'video' in request.files and request.files['video'].filename != '':
            video = request.files['video']
            if video and allowed_file(video.filename):
                filename = secure_filename(f"{task_id}video{datetime.now().timestamp()}.{video.filename.rsplit('.', 1)[1].lower()}")
                filepath = os.path.join(app.config['TASK_MEDIA_FOLDER'], filename)
                video.save(filepath)
        return jsonify({'status': 'success'})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/certifications/<student_id>', methods=['GET'])
def get_student_certifications(student_id):
    certs = db_get_certifications(student_id)
    return jsonify(certs)

@app.route('/api/certifications/<student_id>', methods=['POST'])
def add_certification(student_id):
    data = request.get_json()
    result = db_add_certification(student_id, data)
    return jsonify(result)

@app.route('/api/certifications/<student_id>/upload', methods=['POST'])
def upload_certification_file(student_id):
    if 'cert_file' not in request.files:
        return jsonify({'error': 'No file part'}), 400
    file = request.files['cert_file']
    if file.filename == '':
        return jsonify({'error': 'No selected file'}), 400
    if file and allowed_file(file.filename):
        filename = secure_filename(f"{student_id}_{datetime.now().timestamp()}.{file.filename.rsplit('.', 1)[1].lower()}")
        filepath = os.path.join(app.config['CERT_FOLDER'], filename)
        file.save(filepath)
        return jsonify({'file_path': f"/uploads/certifications/{filename}"})
    return jsonify({'error': 'File type not allowed'}), 400

@app.route('/api/interests/<student_id>', methods=['GET', 'PUT'])
def student_interests(student_id):
    if request.method == 'GET':
        interests = db_get_interests(student_id)
        return jsonify(interests)
    else:
        data = request.get_json()
        interests = data.get('interests', [])
        result = db_set_interests(student_id, interests)
        return jsonify(result)

# Serve the dashboard HTML at the site root and at /student_dashboard.html so
# visiting http://localhost:5000/ (or /student_dashboard.html) doesn't return 404.
@app.route('/', methods=['GET'])
def serve_index():
    # Send the dashboard file from the current working directory
    return send_from_directory(os.getcwd(), 'student_dashboard.html')

@app.route('/student_dashboard.html', methods=['GET'])
def serve_dashboard():
    return send_from_directory(os.getcwd(), 'student_dashboard.html')

@app.route('/senior', methods=['GET'])
def serve_senior():
    return send_from_directory(os.getcwd(), 'senior_dashboard.html')

# Static file serving
@app.route('/uploads/<path:filename>')
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

if __name__ == '__main__':
    # ensure DB is initialized
    init_db()
    app.run(debug=True, port=5001)