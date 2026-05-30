#!/usr/bin/env python3
import sqlite3
import json
import os
import re
from http.server import HTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'piano.db')
STATIC_DIR = os.path.dirname(os.path.abspath(__file__))

LEVEL_OPTIONS = ['汤普森1', '汤普森2', '汤普森3', '汤普森4', '汤普森5',
                 '拜厄', '车尔尼', '肖邦级', '自由曲目']


def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    level_check = " OR ".join([f"level = '{l}'" for l in LEVEL_OPTIONS])
    
    c.execute(f'''CREATE TABLE IF NOT EXISTS students
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  name TEXT NOT NULL,
                  age INTEGER NOT NULL,
                  level TEXT NOT NULL CHECK ({level_check}),
                  parent_phone TEXT NOT NULL,
                  created_at TEXT DEFAULT CURRENT_TIMESTAMP)''')

    c.execute('''CREATE TABLE IF NOT EXISTS schedules
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  student_id INTEGER NOT NULL,
                  teacher TEXT NOT NULL,
                  day_of_week INTEGER NOT NULL,
                  time_slot TEXT NOT NULL,
                  fee INTEGER NOT NULL CHECK (fee > 0),
                  created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                  FOREIGN KEY (student_id) REFERENCES students(id),
                  UNIQUE(teacher, day_of_week, time_slot))''')

    c.execute('''CREATE TABLE IF NOT EXISTS lessons
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  schedule_id INTEGER NOT NULL,
                  lesson_date TEXT NOT NULL,
                  actual_duration INTEGER NOT NULL CHECK (actual_duration > 0),
                  teacher_comments TEXT,
                  homework TEXT,
                  created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                  FOREIGN KEY (schedule_id) REFERENCES schedules(id))''')
    conn.commit()
    conn.close()


def json_response(handler, data, status=200):
    handler.send_response(status)
    handler.send_header('Content-Type', 'application/json; charset=utf-8')
    handler.send_header('Access-Control-Allow-Origin', '*')
    handler.send_header('Access-Control-Allow-Methods', 'GET, POST, PUT, DELETE, OPTIONS')
    handler.send_header('Access-Control-Allow-Headers', 'Content-Type')
    handler.end_headers()
    handler.wfile.write(json.dumps(data, ensure_ascii=False).encode('utf-8'))


def read_body(handler):
    content_length = int(handler.headers.get('Content-Length', 0))
    body = handler.rfile.read(content_length)
    return json.loads(body.decode('utf-8'))


class RequestHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=STATIC_DIR, **kwargs)

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, PUT, DELETE, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path == '/':
            self.path = '/index.html'
            return super().do_GET()

        if path == '/api/students':
            self.list_students()
        elif path == '/api/schedules':
            self.list_schedules()
        elif path == '/api/lessons':
            self.list_lessons()
        elif path == '/api/levels':
            json_response(self, {'levels': LEVEL_OPTIONS})
        elif path == '/api/statistics':
            self.get_statistics()
        elif path.startswith('/api/students/'):
            self.get_student(int(path.split('/')[-1]))
        elif path.startswith('/api/schedules/'):
            self.get_schedule(int(path.split('/')[-1]))
        else:
            return super().do_GET()

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path == '/api/students':
            self.create_student()
        elif path == '/api/schedules':
            self.create_schedule()
        elif path == '/api/lessons':
            self.create_lesson()
        else:
            json_response(self, {'error': 'Not found'}, 404)

    def do_PUT(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path.startswith('/api/students/'):
            self.update_student(int(path.split('/')[-1]))
        elif path.startswith('/api/schedules/'):
            self.update_schedule(int(path.split('/')[-1]))
        elif path.startswith('/api/lessons/'):
            self.update_lesson(int(path.split('/')[-1]))
        else:
            json_response(self, {'error': 'Not found'}, 404)

    def do_DELETE(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path.startswith('/api/students/'):
            self.delete_student(int(path.split('/')[-1]))
        elif path.startswith('/api/schedules/'):
            self.delete_schedule(int(path.split('/')[-1]))
        elif path.startswith('/api/lessons/'):
            self.delete_lesson(int(path.split('/')[-1]))
        else:
            json_response(self, {'error': 'Not found'}, 404)

    def list_students(self):
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        c.execute('SELECT * FROM students ORDER BY created_at DESC')
        students = [dict(row) for row in c.fetchall()]
        conn.close()
        json_response(self, {'students': students})

    def get_student(self, student_id):
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        c.execute('SELECT * FROM students WHERE id = ?', (student_id,))
        row = c.fetchone()
        conn.close()
        if row:
            json_response(self, {'student': dict(row)})
        else:
            json_response(self, {'error': 'Student not found'}, 404)

    def create_student(self):
        data = read_body(self)
        name = data.get('name', '').strip()
        age = data.get('age')
        level = data.get('level', '').strip()
        parent_phone = data.get('parent_phone', '').strip()

        if not name or not age or not level or not parent_phone:
            json_response(self, {'error': '所有字段都是必填项'}, 400)
            return
        if level not in LEVEL_OPTIONS:
            json_response(self, {'error': '无效的级别'}, 400)
            return
        if not re.match(r'^1[3-9]\d{9}$', parent_phone):
            json_response(self, {'error': '请输入有效的手机号'}, 400)
            return

        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('INSERT INTO students (name, age, level, parent_phone) VALUES (?, ?, ?, ?)',
                  (name, age, level, parent_phone))
        conn.commit()
        student_id = c.lastrowid
        conn.close()
        json_response(self, {'id': student_id, 'message': '学生创建成功'}, 201)

    def update_student(self, student_id):
        data = read_body(self)
        name = data.get('name', '').strip()
        age = data.get('age')
        level = data.get('level', '').strip()
        parent_phone = data.get('parent_phone', '').strip()

        if not name or not age or not level or not parent_phone:
            json_response(self, {'error': '所有字段都是必填项'}, 400)
            return
        if level not in LEVEL_OPTIONS:
            json_response(self, {'error': '无效的级别'}, 400)
            return
        if not re.match(r'^1[3-9]\d{9}$', parent_phone):
            json_response(self, {'error': '请输入有效的手机号'}, 400)
            return

        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('UPDATE students SET name=?, age=?, level=?, parent_phone=? WHERE id=?',
                  (name, age, level, parent_phone, student_id))
        conn.commit()
        conn.close()
        json_response(self, {'message': '学生信息更新成功'})

    def delete_student(self, student_id):
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('SELECT COUNT(*) FROM schedules WHERE student_id = ?', (student_id,))
        count = c.fetchone()[0]
        if count > 0:
            conn.close()
            json_response(self, {'error': '该学生有关联的课程安排，请先删除课程安排'}, 400)
            return
        c.execute('DELETE FROM students WHERE id = ?', (student_id,))
        conn.commit()
        conn.close()
        json_response(self, {'message': '学生删除成功'})

    def list_schedules(self):
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        c.execute('''SELECT s.*, st.name as student_name 
                     FROM schedules s 
                     JOIN students st ON s.student_id = st.id 
                     ORDER BY s.day_of_week, s.time_slot''')
        schedules = [dict(row) for row in c.fetchall()]
        conn.close()
        json_response(self, {'schedules': schedules})

    def get_schedule(self, schedule_id):
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        c.execute('''SELECT s.*, st.name as student_name 
                     FROM schedules s 
                     JOIN students st ON s.student_id = st.id 
                     WHERE s.id = ?''', (schedule_id,))
        row = c.fetchone()
        conn.close()
        if row:
            json_response(self, {'schedule': dict(row)})
        else:
            json_response(self, {'error': 'Schedule not found'}, 404)

    def create_schedule(self):
        data = read_body(self)
        student_id = data.get('student_id')
        teacher = data.get('teacher', '').strip()
        day_of_week = data.get('day_of_week')
        time_slot = data.get('time_slot', '').strip()
        fee = data.get('fee')

        if not student_id or not teacher or day_of_week is None or not time_slot or fee is None:
            json_response(self, {'error': '所有字段都是必填项'}, 400)
            return
        if not isinstance(day_of_week, int) or day_of_week < 0 or day_of_week > 6:
            json_response(self, {'error': '星期几必须是0-6之间的整数（0=周日，6=周六）'}, 400)
            return
        if not re.match(r'^\d{2}:\d{2}-\d{2}:\d{2}$', time_slot):
            json_response(self, {'error': '时间段格式应为 HH:MM-HH:MM，例如 09:00-10:00'}, 400)
            return
        if not isinstance(fee, int) or fee <= 0:
            json_response(self, {'error': '课时费必须是正整数（单位：分）'}, 400)
            return

        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        try:
            c.execute('BEGIN TRANSACTION')
            c.execute('''SELECT COUNT(*) FROM schedules 
                         WHERE teacher = ? AND day_of_week = ? AND time_slot = ?''',
                      (teacher, day_of_week, time_slot))
            if c.fetchone()[0] > 0:
                conn.rollback()
                json_response(self, {'error': '该教师在该时间段已有课程安排'}, 409)
                return
            c.execute('''INSERT INTO schedules (student_id, teacher, day_of_week, time_slot, fee) 
                         VALUES (?, ?, ?, ?, ?)''',
                      (student_id, teacher, day_of_week, time_slot, fee))
            schedule_id = c.lastrowid
            conn.commit()
            json_response(self, {'id': schedule_id, 'message': '课程安排创建成功'}, 201)
        except sqlite3.IntegrityError:
            conn.rollback()
            json_response(self, {'error': '该教师在该时间段已有课程安排'}, 409)
        finally:
            conn.close()

    def update_schedule(self, schedule_id):
        data = read_body(self)
        student_id = data.get('student_id')
        teacher = data.get('teacher', '').strip()
        day_of_week = data.get('day_of_week')
        time_slot = data.get('time_slot', '').strip()
        fee = data.get('fee')

        if not student_id or not teacher or day_of_week is None or not time_slot or fee is None:
            json_response(self, {'error': '所有字段都是必填项'}, 400)
            return
        if not isinstance(day_of_week, int) or day_of_week < 0 or day_of_week > 6:
            json_response(self, {'error': '星期几必须是0-6之间的整数（0=周日，6=周六）'}, 400)
            return
        if not re.match(r'^\d{2}:\d{2}-\d{2}:\d{2}$', time_slot):
            json_response(self, {'error': '时间段格式应为 HH:MM-HH:MM，例如 09:00-10:00'}, 400)
            return
        if not isinstance(fee, int) or fee <= 0:
            json_response(self, {'error': '课时费必须是正整数（单位：分）'}, 400)
            return

        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        try:
            c.execute('BEGIN TRANSACTION')
            c.execute('''SELECT COUNT(*) FROM schedules 
                         WHERE teacher = ? AND day_of_week = ? AND time_slot = ? AND id != ?''',
                      (teacher, day_of_week, time_slot, schedule_id))
            if c.fetchone()[0] > 0:
                conn.rollback()
                json_response(self, {'error': '该教师在该时间段已有课程安排'}, 409)
                return
            c.execute('''UPDATE schedules SET student_id=?, teacher=?, day_of_week=?, time_slot=?, fee=?
                         WHERE id=?''',
                      (student_id, teacher, day_of_week, time_slot, fee, schedule_id))
            conn.commit()
            json_response(self, {'message': '课程安排更新成功'})
        except sqlite3.IntegrityError:
            conn.rollback()
            json_response(self, {'error': '该教师在该时间段已有课程安排'}, 409)
        finally:
            conn.close()

    def delete_schedule(self, schedule_id):
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('SELECT COUNT(*) FROM lessons WHERE schedule_id = ?', (schedule_id,))
        count = c.fetchone()[0]
        if count > 0:
            conn.close()
            json_response(self, {'error': '该课程安排有关联的上课记录，请先删除上课记录'}, 400)
            return
        c.execute('DELETE FROM schedules WHERE id = ?', (schedule_id,))
        conn.commit()
        conn.close()
        json_response(self, {'message': '课程安排删除成功'})

    def list_lessons(self):
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)
        student_id = params.get('student_id', [None])[0]

        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()

        if student_id:
            c.execute('''SELECT l.*, s.teacher, s.time_slot, s.fee, st.name as student_name
                         FROM lessons l
                         JOIN schedules s ON l.schedule_id = s.id
                         JOIN students st ON s.student_id = st.id
                         WHERE s.student_id = ?
                         ORDER BY l.lesson_date DESC''', (student_id,))
        else:
            c.execute('''SELECT l.*, s.teacher, s.time_slot, s.fee, st.name as student_name
                         FROM lessons l
                         JOIN schedules s ON l.schedule_id = s.id
                         JOIN students st ON s.student_id = st.id
                         ORDER BY l.lesson_date DESC''')

        lessons = [dict(row) for row in c.fetchall()]
        conn.close()
        json_response(self, {'lessons': lessons})

    def create_lesson(self):
        data = read_body(self)
        schedule_id = data.get('schedule_id')
        lesson_date = data.get('lesson_date', '').strip()
        actual_duration = data.get('actual_duration')
        teacher_comments = data.get('teacher_comments', '').strip()
        homework = data.get('homework', '').strip()

        if not schedule_id or not lesson_date or not actual_duration:
            json_response(self, {'error': '课程安排、日期和实际上课时长是必填项'}, 400)
            return
        if not re.match(r'^\d{4}-\d{2}-\d{2}$', lesson_date):
            json_response(self, {'error': '日期格式应为 YYYY-MM-DD'}, 400)
            return
        if not isinstance(actual_duration, int) or actual_duration <= 0:
            json_response(self, {'error': '实际上课时长必须是正整数（单位：分钟）'}, 400)
            return

        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('''INSERT INTO lessons (schedule_id, lesson_date, actual_duration, teacher_comments, homework)
                     VALUES (?, ?, ?, ?, ?)''',
                  (schedule_id, lesson_date, actual_duration, teacher_comments, homework))
        conn.commit()
        lesson_id = c.lastrowid
        conn.close()
        json_response(self, {'id': lesson_id, 'message': '上课记录创建成功'}, 201)

    def update_lesson(self, lesson_id):
        data = read_body(self)
        schedule_id = data.get('schedule_id')
        lesson_date = data.get('lesson_date', '').strip()
        actual_duration = data.get('actual_duration')
        teacher_comments = data.get('teacher_comments', '').strip()
        homework = data.get('homework', '').strip()

        if not schedule_id or not lesson_date or not actual_duration:
            json_response(self, {'error': '课程安排、日期和实际上课时长是必填项'}, 400)
            return
        if not re.match(r'^\d{4}-\d{2}-\d{2}$', lesson_date):
            json_response(self, {'error': '日期格式应为 YYYY-MM-DD'}, 400)
            return
        if not isinstance(actual_duration, int) or actual_duration <= 0:
            json_response(self, {'error': '实际上课时长必须是正整数（单位：分钟）'}, 400)
            return

        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('''UPDATE lessons SET schedule_id=?, lesson_date=?, actual_duration=?, teacher_comments=?, homework=?
                     WHERE id=?''',
                  (schedule_id, lesson_date, actual_duration, teacher_comments, homework, lesson_id))
        conn.commit()
        conn.close()
        json_response(self, {'message': '上课记录更新成功'})

    def delete_lesson(self, lesson_id):
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('DELETE FROM lessons WHERE id = ?', (lesson_id,))
        conn.commit()
        conn.close()
        json_response(self, {'message': '上课记录删除成功'})

    def get_statistics(self):
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)
        student_id = params.get('student_id', [None])[0]
        month = params.get('month', [None])[0]

        if not student_id or not month:
            json_response(self, {'error': '请提供学生ID和月份（YYYY-MM）'}, 400)
            return
        if not re.match(r'^\d{4}-\d{2}$', month):
            json_response(self, {'error': '月份格式应为 YYYY-MM'}, 400)
            return

        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()

        c.execute('''SELECT 
                        COUNT(l.id) as lesson_count,
                        SUM(l.actual_duration) as total_duration,
                        SUM(s.fee) as total_fee
                     FROM lessons l
                     JOIN schedules s ON l.schedule_id = s.id
                     WHERE s.student_id = ? AND l.lesson_date LIKE ?''',
                  (student_id, month + '%'))

        row = c.fetchone()
        result = {
            'student_id': student_id,
            'month': month,
            'lesson_count': row['lesson_count'] or 0,
            'total_duration_minutes': row['total_duration'] or 0,
            'total_fee_cents': row['total_fee'] or 0,
            'total_fee_yuan': (row['total_fee'] or 0) / 100
        }

        c.execute('''SELECT l.*, s.teacher, s.time_slot, s.fee
                     FROM lessons l
                     JOIN schedules s ON l.schedule_id = s.id
                     WHERE s.student_id = ? AND l.lesson_date LIKE ?
                     ORDER BY l.lesson_date ASC''',
                  (student_id, month + '%'))
        result['lessons'] = [dict(row) for row in c.fetchall()]

        conn.close()
        json_response(self, result)

    def log_message(self, format, *args):
        pass


def main():
    init_db()
    server = HTTPServer(('localhost', 8100), RequestHandler)
    print('钢琴教室管理系统已启动')
    print('访问地址: http://localhost:8100')
    print('按 Ctrl+C 停止服务器')
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\n服务器已停止')
        server.server_close()


if __name__ == '__main__':
    main()
