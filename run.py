import os
from app import create_app
from app.extensions import db
from app.models import Teacher, Exercise, Badge, Student, DailyQuest
from sqlalchemy import text, inspect

app = create_app()

# Chỉ chạy khởi tạo database khi ở Local (không có biến DATABASE_URL)
if not os.environ.get('DATABASE_URL'):
    with app.app_context():
        db.create_all()
        
        # --- NÂNG CẤP DATABASE AN TOÀN ---
        try:
            inspector = inspect(db.engine)
            
            # 1. Nâng cấp bảng students
            columns_students = [col['name'] for col in inspector.get_columns('students')]
            if 'password_hash' not in columns_students:
                print("🔄 Đang nâng cấp Database: Thêm cột password_hash vào bảng students...")
                db.session.execute(text('ALTER TABLE students ADD COLUMN password_hash VARCHAR(255)'))
                db.session.commit()
                print("✅ Đã thêm cột password_hash.")
                
            # 2. Nâng cấp bảng submissions
            columns_sub = [col['name'] for col in inspector.get_columns('submissions')]
            if 'clarity_score' not in columns_sub:
                print("🔄 Đang thêm cột clarity_score, confidence_score, pace_score vào bảng submissions...")
                db.session.execute(text('ALTER TABLE submissions ADD COLUMN clarity_score FLOAT DEFAULT 0.0'))
                db.session.execute(text('ALTER TABLE submissions ADD COLUMN confidence_score FLOAT DEFAULT 0.0'))
                db.session.execute(text('ALTER TABLE submissions ADD COLUMN pace_score FLOAT DEFAULT 0.0'))
                db.session.commit()
                print("✅ Đã thêm 3 cột điểm vào bảng submissions.")

            # 3. Nâng cấp bảng students: thêm cột streak
            if 'current_streak' not in columns_students:
                print("🔄 Đang thêm cột current_streak, last_activity_date vào bảng students...")
                db.session.execute(text('ALTER TABLE students ADD COLUMN current_streak INTEGER DEFAULT 0'))
                db.session.execute(text('ALTER TABLE students ADD COLUMN last_activity_date DATE'))
                db.session.commit()
                print("✅ Đã thêm cột streak vào bảng students.")            

            # 4. Nâng cấp bảng students: thêm cột created_at
            if 'created_at' not in columns_students:
                print("🔄 Đang thêm cột created_at vào bảng students...")
                db.session.execute(text('ALTER TABLE students ADD COLUMN created_at DATETIME'))
                db.session.execute(text("UPDATE students SET created_at = CURRENT_TIMESTAMP WHERE created_at IS NULL"))
                db.session.commit()
                print("✅ Đã thêm cột created_at.")

        except Exception as e:
            print(f"⚠️ Lỗi nâng cấp Database: {e}")
        # ------------------------------------------

        # --- CẤP MẬT KHẨU MẶC ĐỊNH CHO HỌC SINH CŨ ---
        old_students = Student.query.filter(Student.password_hash == None).all()
        if old_students:
            for st in old_students:
                st.set_password("123456")
            db.session.commit()
            print(f"✅ Đã cấp mật khẩu mặc định (123456) cho {len(old_students)} học sinh cũ.")
        # -----------------------------------------------------

        # 1. Tạo giáo viên test
        if not Teacher.query.first():
            t = Teacher(email="teacher@test.com", full_name="Giáo Viên Test")
            t.set_password("123456")
            db.session.add(t)
            db.session.commit()
            print("✅ Đã tạo tài khoản giáo viên test: teacher@test.com / 123456")
            
        # 2. Tạo bài tập mẫu
        if not Exercise.query.first():
            ex = Exercise(
                title="Community Service",
                content="We work together to help people in need.",
                topic="Community",
                difficulty="intermediate",
                grade_level=8,
                vietnamese_meaning="Chúng tôi cùng nhau làm việc để giúp đỡ những người gặp khó khăn.",
                ipa_pronunciation="/wiː wɜːrk təˈɡɛðər tuː hɛlp ˈpiːpəl ɪn niːd/"
            )
            db.session.add(ex)
            db.session.commit()
            print("✅ Đã tạo bài tập mẫu: Community Service")
        
        # 3. Tạo dữ liệu Huy hiệu mẫu
        if not Badge.query.first():
            badges = [
                Badge(name="Khởi Đầu", icon="fa-seedling", description="Hoàn thành bài tập đầu tiên", condition_type="submission_count", condition_value=1),
                Badge(name="Chăm Chỉ", icon="fa-book", description="Hoàn thành 5 bài tập", condition_type="submission_count", condition_value=5),
                Badge(name="Siêu Sao", icon="fa-star", description="Đạt điểm 9.0 trở lên", condition_type="high_score", condition_value=9),
                Badge(name="Bậc Thầy", icon="fa-crown", description="Hoàn thành 20 bài tập", condition_type="submission_count", condition_value=20)
            ]
            db.session.add_all(badges)
            db.session.commit()
            print("✅ Đã tạo dữ liệu Huy hiệu mẫu")

        # 4. Tạo dữ liệu Nhiệm vụ hàng ngày
        if not DailyQuest.query.first():
            quests = [
                DailyQuest(title="Khởi động ngày mới", description="Hoàn thành ít nhất 1 bài tập", xp_reward=50, quest_type="submission"),
                DailyQuest(title="Chinh phục thử thách", description="Đạt điểm từ 8.0 trở lên trong một bài tập", xp_reward=100, quest_type="high_score"),
                DailyQuest(title="Trò chuyện cùng AI", description="Hỏi ELT Bot ít nhất 1 câu hỏi", xp_reward=30, quest_type="chat"),
            ]
            db.session.add_all(quests)
            db.session.commit()
            print("✅ Đã tạo dữ liệu Nhiệm vụ hàng ngày")

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    print(f"🚀 Đang khởi động ELT Voice trên port {port}...")
    app.run(host='0.0.0.0', port=port, debug=False)