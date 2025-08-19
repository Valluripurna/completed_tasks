from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
import mysql.connector
from datetime import datetime
import uuid
import os

app = Flask(__name__)
CORS(app)

# Simple API key for demo auth (set API_KEY env var to override)
API_KEY = os.environ.get('API_KEY', 'devkey')


@app.before_request
def check_api_key():
    if request.method in ('POST', 'PUT', 'DELETE'):
        # Allow unauthenticated access for dashboard and task creation (dev convenience)
        if request.path.startswith('/uploads') or request.path in ('/', '/senior_dashboard.html', '/api/tasks'):
            return None
        key = request.headers.get('X-API-KEY')
        if key != API_KEY:
            return jsonify({'error': 'Unauthorized - missing or invalid X-API-KEY header'}), 401

# Database connection setup
def get_db_connection():
    return mysql.connector.connect(
        host="localhost",
    user="root",
    password="Purnavalluri03@",
    database="student_time_bank"
    )

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()

    # Create tables
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS users (
        id VARCHAR(36) PRIMARY KEY,
        name VARCHAR(100) NOT NULL,
        age INT,
        phone VARCHAR(20),
        address VARCHAR(255),
        user_type ENUM('senior','student') NOT NULL,
        created_at DATETIME NOT NULL
    )
    ''')

    cursor.execute('''
    CREATE TABLE IF NOT EXISTS tasks (
        id VARCHAR(50) PRIMARY KEY,
        student_id VARCHAR(50),
        title VARCHAR(100),
        status ENUM('new', 'upcoming', 'completed', 'rejected', 'cancelled') DEFAULT 'new',
        senior_info TEXT,
        location TEXT,
        details TEXT,
        scheduled_time DATETIME,
        completed_date DATETIME,
        time_spent FLOAT,
        coins_earned INT,
        feedback TEXT,
        rating INT
    )
    ''')

    cursor.execute('''
    CREATE TABLE IF NOT EXISTS notifications (
        id VARCHAR(36) PRIMARY KEY,
        user_id VARCHAR(36) NOT NULL,
        message TEXT NOT NULL,
        is_read TINYINT(1) DEFAULT 0,
        created_at DATETIME NOT NULL,
        FOREIGN KEY (user_id) REFERENCES users(id)
    )
    ''')

    # Insert initial test data
    cursor.execute('''
    INSERT IGNORE INTO users (id, name, age, phone, address, user_type, created_at)
    VALUES (%s, %s, %s, %s, %s, %s, %s)
    ''', ('senior1', 'Ramesh Kumar', 72, '9876543210',
          '123 Senior Lane, Hyderabad', 'senior', datetime.now()))

    cursor.execute('''
    INSERT IGNORE INTO users (id, name, age, phone, address, user_type, created_at)
    VALUES (%s, %s, %s, %s, %s, %s, %s)
    ''', ('student1', 'Rahul Sharma', 22, '8765432109',
          '456 College Road, Hyderabad', 'student', datetime.now()))

    cursor.execute('''
    INSERT IGNORE INTO users (id, name, age, phone, address, user_type, created_at)
    VALUES (%s, %s, %s, %s, %s, %s, %s)
    ''', ('student2', 'Priya Patel', 21, '7654321098',
          '789 University Ave, Hyderabad', 'student', datetime.now()))

    conn.commit()
    cursor.close()
    conn.close()

# ------------------ Routes (same as before, but MySQL style placeholders %s) ------------------

@app.route('/api/tasks', methods=['POST'])
def create_task():
    data = request.json
    required_fields = ['senior_id', 'type', 'preferred_date', 'preferred_time']

    if not all(field in data for field in required_fields):
        return jsonify({'error': 'Missing required fields'}), 400

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        task_id = str(uuid.uuid4())

        cursor.execute('''
        INSERT INTO tasks (id, title, status, senior_info, details, scheduled_time)
        VALUES (%s, %s, %s, %s, %s, %s)
        ''', (
            task_id,
            data.get('type') or data.get('title'),
            'new',
            data.get('senior_info', ''),
            data.get('details', ''),
            f"{data.get('preferred_date','')} {data.get('preferred_time','')}" if data.get('preferred_date') else None
        ))

        # Notify all students
        cursor.execute('SELECT id FROM users WHERE user_type="student"')
        students = cursor.fetchall()
        for s in students:
            cursor.execute('''
            INSERT INTO notifications (id, user_id, message, created_at)
            VALUES (%s, %s, %s, %s)
            ''', (
                str(uuid.uuid4()),
                s['id'],
                f"New task available: {data['type']}",
                datetime.now()
            ))

        conn.commit()
        return jsonify({'message': 'Task created successfully', 'task_id': task_id}), 201

    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        cursor.close()
        conn.close()

# Serve the senior dashboard HTML at the site root so visiting http://localhost:5000/ returns the dashboard
@app.route('/', methods=['GET'])
def serve_index():
    return send_from_directory(os.getcwd(), 'senior_dashboard.html')

@app.route('/senior_dashboard.html', methods=['GET'])
def serve_dashboard():
    return send_from_directory(os.getcwd(), 'senior_dashboard.html')

# Static files for uploads (images/videos)
@app.route('/uploads/<path:filename>')
def uploaded_file(filename):
    return send_from_directory(os.path.join(os.getcwd(), 'uploads'), filename)

# API Routes for Senior Dashboard

@app.route('/api/users/<user_id>/notifications', methods=['GET'])
def get_user_notifications(user_id):
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute('''
        SELECT * FROM notifications
        WHERE user_id = %s
        ORDER BY created_at DESC
        LIMIT 10
        ''', (user_id,))
        
        notifications = cursor.fetchall()
        return jsonify(notifications), 200

    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        cursor.close()
        conn.close()

@app.route('/api/senior/<senior_id>/tasks', methods=['GET'])
def get_senior_tasks(senior_id):
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # Get all tasks created by this senior
        cursor.execute('''
        SELECT * FROM tasks 
        WHERE senior_info LIKE %s
        ORDER BY scheduled_time DESC
        ''', (f'%{senior_id}%',))
        
        tasks = cursor.fetchall()
        
        # Format the tasks by status
        formatted_tasks = {
            'new': [],
            'upcoming': [],
            'completed': [],
            'rejected': [],
            'cancelled': []
        }
        
        for task in tasks:
            if task['status'] in formatted_tasks:
                formatted_tasks[task['status']].append(task)
        
        return jsonify(formatted_tasks), 200

    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        cursor.close()
        conn.close()

@app.route('/api/students', methods=['GET'])
def get_all_students():
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute('''
        SELECT * FROM users 
        WHERE user_type = 'student'
        ''')        
        students = cursor.fetchall()
        
        return jsonify(students), 200

    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        cursor.close()
        conn.close()

@app.route('/api/senior/<senior_id>', methods=['GET', 'PUT'])
def senior_profile(senior_id):
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        if request.method == 'GET':
            cursor.execute('''
            SELECT * FROM users 
            WHERE id = %s AND user_type = 'senior'
            ''', (senior_id,))
            
            senior = cursor.fetchone()
            if not senior:
                return jsonify({'error': 'Senior not found'}), 404
                
            return jsonify(senior), 200
        else:  # PUT method to update profile
            data = request.json
            
            cursor.execute('''
            UPDATE users 
            SET name = %s, age = %s, phone = %s, address = %s 
            WHERE id = %s AND user_type = 'senior'
            ''', (data.get('name'), data.get('age'), data.get('phone'), 
                  data.get('address'), senior_id))
            
            conn.commit()
            
            # Get updated profile
            cursor.execute('''
            SELECT * FROM users 
            WHERE id = %s AND user_type = 'senior'
            ''', (senior_id,))
            
            updated_senior = cursor.fetchone()
            return jsonify(updated_senior), 200

    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        cursor.close()
        conn.close()

@app.route('/api/tasks/<task_id>', methods=['GET', 'PUT', 'DELETE'])
def manage_task(task_id):
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        if request.method == 'GET':
            cursor.execute('''
            SELECT * FROM tasks 
            WHERE id = %s
            ''', (task_id,))
            
            task = cursor.fetchone()
            if not task:
                return jsonify({'error': 'Task not found'}), 404
                
            return jsonify(task), 200
            
        elif request.method == 'PUT':
            data = request.json
            
            cursor.execute('''
            UPDATE tasks 
            SET title = %s, details = %s, scheduled_time = %s, location = %s 
            WHERE id = %s
            ''', (data.get('title'), data.get('details'), 
                  data.get('scheduled_time'), data.get('location'), task_id))
            
            conn.commit()
            
            # Get updated task
            cursor.execute('''
            SELECT * FROM tasks 
            WHERE id = %s
            ''', (task_id,))
            
            updated_task = cursor.fetchone()
            return jsonify(updated_task), 200
            
        else:  # DELETE method
            # Check if task can be deleted (only if it's new or not assigned)
            cursor.execute('''
            SELECT * FROM tasks 
            WHERE id = %s
            ''', (task_id,))
            
            task = cursor.fetchone()
            if not task:
                return jsonify({'error': 'Task not found'}), 404
                
            if task['status'] not in ['new']:
                return jsonify({'error': 'Cannot delete task that is already assigned or completed'}), 400
                
            cursor.execute('''
            DELETE FROM tasks 
            WHERE id = %s
            ''', (task_id,))
            
            conn.commit()
            return jsonify({'message': 'Task deleted successfully'}), 200

    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        cursor.close()
        conn.close()

@app.route('/api/student/<student_id>/details', methods=['GET'])
def get_student_details(student_id):
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # Get student profile
        cursor.execute('''
        SELECT * FROM users 
        WHERE id = %s AND user_type = 'student'
        ''', (student_id,))
        
        student = cursor.fetchone()
        if not student:
            return jsonify({'error': 'Student not found'}), 404
            
        # Get completed tasks by this student
        cursor.execute('''
        SELECT * FROM tasks 
        WHERE student_id = %s AND status = 'completed'
        ''', (student_id,))
        
        completed_tasks = cursor.fetchall()
        
        # Calculate average rating
        total_rating = 0
        count = 0
        for task in completed_tasks:
            if task['rating']:
                total_rating += task['rating']
                count += 1
                
        avg_rating = total_rating / count if count > 0 else 0
        
        # Combine data
        result = {
            'profile': student,
            'completed_tasks': completed_tasks,
            'avg_rating': avg_rating,
            'total_tasks_completed': count
        }
        
        return jsonify(result), 200

    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        cursor.close()
        conn.close()

if __name__ == '__main__':
    init_db()
    app.run(debug=True, port=5000)
