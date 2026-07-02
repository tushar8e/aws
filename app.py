from flask import Flask, render_template, request, redirect, url_for, session
import mysql.connector
import os

app = Flask(__name__)
app.secret_key = 'p29_secret_key'
app.config['UPLOAD_FOLDER'] = 'uploads'
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

def get_db_connection():
    return mysql.connector.connect(
        host="localhost",       # Will change to RDS endpoint during Phase 3
        user="root",            # Put your local MySQL username
        password="password",    # Put your local MySQL password
        database="corporate_training"
    )

@app.route('/')
def index():
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE username = %s AND password = %s", (username, password))
        user = cursor.fetchone()
        cursor.close()
        conn.close()
        
        if user:
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['role'] = user['role']
            session['department'] = user['department']
            
            if user['role'] == 'Admin': return redirect(url_for('admin_dashboard'))
            if user['role'] == 'Trainer': return redirect(url_for('trainer_dashboard'))
            if user['role'] == 'Employee': return redirect(url_for('employee_dashboard'))
        return "Invalid Credentials."
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/admin')
def admin_dashboard():
    if session.get('role') != 'Admin': return redirect(url_for('login'))
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT COUNT(*) as total FROM users WHERE role='Employee'")
    emp_count = cursor.fetchone()['total']
    cursor.execute("SELECT COUNT(*) as total FROM courses")
    course_count = cursor.fetchone()['total']
    cursor.execute("SELECT AVG(quiz_score) as avg_score FROM course_progress WHERE quiz_score IS NOT NULL")
    avg_score = cursor.fetchone()['avg_score'] or 0
    cursor.execute("SELECT * FROM users WHERE role != 'Admin'")
    users = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template('admin.html', emp_count=emp_count, course_count=course_count, avg_score=round(avg_score, 1), users=users)

@app.route('/admin/add_user', methods=['POST'])
def add_user():
    if session.get('role') != 'Admin': return "Unauthorized"
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO users (username, password, role, department) VALUES (%s, %s, %s, %s)", 
                   (request.form['username'], request.form['password'], request.form['role'], request.form['department']))
    conn.commit()
    cursor.close()
    conn.close()
    return redirect(url_for('admin_dashboard'))

@app.route('/trainer', methods=['GET', 'POST'])
def trainer_dashboard():
    if session.get('role') != 'Trainer': return redirect(url_for('login'))
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    if request.method == 'POST':
        cursor.execute("INSERT INTO courses (title, description, created_by) VALUES (%s, %s, %s)", 
                       (request.form['title'], request.form['description'], session['user_id']))
        conn.commit()
    cursor.execute("SELECT * FROM courses")
    courses = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template('trainer.html', courses=courses)

@app.route('/trainer/upload', methods=['POST'])
def upload_material():
    file = request.files['file']
    if file:
        filename = file.filename
        file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("INSERT INTO modules (course_id, title, file_path, file_type) VALUES (%s, %s, %s, %s)", 
                       (request.form['course_id'], filename, filename, request.form['file_type']))
        conn.commit()
        cursor.close()
        conn.close()
    return redirect(url_for('trainer_dashboard'))

@app.route('/trainer/create_quiz', methods=['POST'])
def create_quiz():
    course_id = request.form['course_id']
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM quizzes WHERE course_id = %s", (course_id,))
    quiz = cursor.fetchone()
    quiz_id = quiz[0] if quiz else None
    if not quiz_id:
        cursor.execute("INSERT INTO quizzes (course_id, title) VALUES (%s, 'Course Assessment')", (course_id,))
        quiz_id = cursor.lastrowid
    cursor.execute("INSERT INTO questions (quiz_id, question_text, option_a, option_b, option_c, option_d, correct_option) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                   (quiz_id, request.form['question_text'], request.form['a'], request.form['b'], request.form['c'], request.form['d'], request.form['correct']))
    conn.commit()
    cursor.close()
    conn.close()
    return redirect(url_for('trainer_dashboard'))

@app.route('/employee')
def employee_dashboard():
    if session.get('role') != 'Employee': return redirect(url_for('login'))
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT xp_points FROM users WHERE id = %s", (session['user_id'],))
    user_xp = cursor.fetchone()['xp_points']
    cursor.execute("SELECT c.*, cp.completed, cp.quiz_score FROM courses c LEFT JOIN course_progress cp ON c.id = cp.course_id AND cp.user_id = %s", (session['user_id'],))
    courses = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template('employee.html', courses=courses, xp=user_xp)

@app.route('/course/<int:course_id>')
def view_course(course_id):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM courses WHERE id = %s", (course_id,))
    course = cursor.fetchone()
    cursor.execute("SELECT * FROM modules WHERE course_id = %s", (course_id,))
    modules = cursor.fetchall()
    cursor.execute("SELECT * FROM quizzes WHERE course_id = %s", (course_id,))
    quiz = cursor.fetchone()
    questions = []
    if quiz:
        cursor.execute("SELECT * FROM questions WHERE quiz_id = %s", (quiz['id'],))
        questions = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template('course_view.html', course=course, modules=modules, quiz=quiz, questions=questions)

@app.route('/submit_quiz/<int:course_id>', methods=['POST'])
def submit_quiz():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT q.id FROM quizzes q WHERE q.course_id = %s", (course_id,))
    quiz = cursor.fetchone()
    cursor.execute("SELECT id, correct_option FROM questions WHERE quiz_id = %s", (quiz['id'],))
    questions = cursor.fetchall()
    
    correct_answers = 0
    for q in questions:
        if request.form.get(f"question_{q['id']}") == q['correct_option']:
            correct_answers += 1
            
    score_percentage = int((correct_answers / len(questions)) * 100) if questions else 0
    xp_gained = 20 if score_percentage >= 70 else 5
    cursor.execute("UPDATE users SET xp_points = xp_points + %s WHERE id = %s", (xp_gained, session['user_id']))
    cursor.execute("INSERT INTO course_progress (user_id, course_id, completed, quiz_score) VALUES (%s, %s, 1, %s) ON DUPLICATE KEY UPDATE completed=1, quiz_score=%s",
                   (session['user_id'], course_id, score_percentage, score_percentage))
    conn.commit()
    cursor.close()
    conn.close()
    return f"<h3>Quiz Graded! Score: {score_percentage}%! XP Gained: {xp_gained}</h3><a href='/employee'>Back to Dashboard</a>"

if __name__ == '__main__':
    app.run(debug=True, port=5000)