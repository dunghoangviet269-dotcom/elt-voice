from datetime import datetime
from app.extensions import db
from werkzeug.security import generate_password_hash, check_password_hash

class Teacher(db.Model):
    __tablename__ = 'teachers'
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    full_name = db.Column(db.String(255), nullable=False)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Student(db.Model):
    __tablename__ = 'students'
    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(100), nullable=False)
    class_name = db.Column(db.String(50))
    total_xp = db.Column(db.Integer, default=0)
    level = db.Column(db.Integer, default=1)
    
    # THÊM CỘT NÀY:
    password_hash = db.Column(db.String(255)) 
    current_streak = db.Column(db.Integer, default=0)
    last_activity_date = db.Column(db.Date, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    # THÊM 2 HÀM NÀY:
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
        
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Exercise(db.Model):
    __tablename__ = 'exercises'
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text, nullable=False)
    topic = db.Column(db.String(100))
    difficulty = db.Column(db.String(20), default='beginner')
    grade_level = db.Column(db.Integer)
    vietnamese_meaning = db.Column(db.Text)
    ipa_pronunciation = db.Column(db.Text)
    audio_path = db.Column(db.String(500)) # Đường dẫn file âm thanh mẫu
    reference_text = db.Column(db.Text)    # Văn bản tham khảo (nếu cần)
    teacher_id = db.Column(db.Integer, db.ForeignKey('teachers.id'))
    class_id = db.Column(db.Integer, db.ForeignKey('teacher_classes.id'), nullable=True)

class Submission(db.Model):
    __tablename__ = 'submissions'
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('students.id'))
    exercise_id = db.Column(db.Integer, db.ForeignKey('exercises.id'))
    overall_score = db.Column(db.Float, default=0.0)
    pronunciation_score = db.Column(db.Float, default=0.0)
    fluency_score = db.Column(db.Float, default=0.0)
    transcript = db.Column(db.Text)
    detailed_feedback = db.Column(db.Text)
    submitted_at = db.Column(db.DateTime, default=datetime.utcnow)
    audio_path = db.Column(db.String(500))
    teacher_score = db.Column(db.Float, nullable=True)  
    teacher_feedback = db.Column(db.Text, nullable=True) 
    exercise = db.relationship('Exercise', backref='submissions')
    student = db.relationship('Student', backref='submissions')
    prosody_score = db.Column(db.Float, default=0.0)
    clarity_score = db.Column(db.Float, default=0.0)
    confidence_score = db.Column(db.Float, default=0.0)
    pace_score = db.Column(db.Float, default=0.0)

class TeacherClass(db.Model):
    __tablename__ = 'teacher_classes'
    id = db.Column(db.Integer, primary_key=True)
    teacher_id = db.Column(db.Integer, db.ForeignKey('teachers.id'))
    class_name = db.Column(db.String(100), nullable=False)
    subject = db.Column(db.String(50), default='English')
    created_at = db.Column(db.DateTime, default=db.func.current_timestamp())

class TeachingMaterial(db.Model):
    __tablename__ = 'teaching_materials'
    id = db.Column(db.Integer, primary_key=True)
    teacher_id = db.Column(db.Integer, db.ForeignKey('teachers.id'))
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    file_path = db.Column(db.String(500))
    file_type = db.Column(db.String(50))
    created_at = db.Column(db.DateTime, default=db.func.current_timestamp())

class Badge(db.Model):
    __tablename__ = 'badges'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    icon = db.Column(db.String(50)) # Tên icon FontAwesome (VD: fa-star)
    description = db.Column(db.String(255))
    condition_type = db.Column(db.String(50)) # 'submission_count', 'perfect_score'
    condition_value = db.Column(db.Integer)

class StudentBadge(db.Model):
    __tablename__ = 'student_badges'
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('students.id'))
    badge_id = db.Column(db.Integer, db.ForeignKey('badges.id'))
    earned_at = db.Column(db.DateTime, default=db.func.current_timestamp())
    
    badge = db.relationship('Badge')

class DailyQuest(db.Model):
    __tablename__ = 'daily_quests'
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.String(255))
    xp_reward = db.Column(db.Integer, default=50)
    quest_type = db.Column(db.String(50)) # 'submission', 'high_score', 'chat'
    is_active = db.Column(db.Boolean, default=True)

class StudentQuest(db.Model):
    __tablename__ = 'student_quests'
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('students.id'))
    quest_id = db.Column(db.Integer, db.ForeignKey('daily_quests.id'))
    completed = db.Column(db.Boolean, default=False)
    completed_at = db.Column(db.DateTime)
    date = db.Column(db.Date, default=db.func.current_date())
    
    quest = db.relationship('DailyQuest')