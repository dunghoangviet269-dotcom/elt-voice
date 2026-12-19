from flask import Blueprint, render_template, session, redirect, url_for, request, jsonify
from app.models import Exercise, Submission, Student, Badge, StudentBadge
from app.extensions import db
from app.services.audio_analyzer import AudioAnalyzer
from sqlalchemy import func  
import os
import time
from flask import current_app

# SDK MỚI (Google khuyến nghị)
from google import genai

student_bp = Blueprint('student', __name__)

# --- TRANG DASHBOARD CỦA HỌC SINH ---
@student_bp.route('/dashboard')
def dashboard():
    if 'student_id' not in session:
        return redirect(url_for('auth.student_login'))
    
    student = Student.query.get(session['student_id'])
    
    # Lấy 10 bài nộp gần nhất để vẽ biểu đồ
    submissions = Submission.query.filter_by(student_id=session['student_id'])\
        .order_by(Submission.submitted_at.asc()).limit(10).all()
    
    chart_labels = [sub.submitted_at.strftime('%d/%m') for sub in submissions]
    chart_data = [sub.overall_score for sub in submissions]

    # Lấy danh sách huy hiệu học sinh đã đạt được
    my_badges = StudentBadge.query.filter_by(student_id=session['student_id']).all()
    
    # --- LẤY DANH SÁCH NHIỆM VỤ HÔM NAY ---
    from app.models import DailyQuest, StudentQuest
    from datetime import date
    today = date.today()
    all_quests = DailyQuest.query.filter_by(is_active=True).all()
    quests_data = []
    for q in all_quests:
        sq = StudentQuest.query.filter_by(student_id=session['student_id'], quest_id=q.id, date=today).first()
        quests_data.append({
            'quest': q,
            'completed': sq.completed if sq else False
        })
    # ----------------------------------------
    
    return render_template('student/dashboard.html', 
                           student=student, 
                           submissions=submissions,
                           chart_labels=chart_labels,
                           chart_data=chart_data,
                           my_badges=my_badges,
                           quests_data=quests_data)

# --- DANH SÁCH BÀI TẬP ---
@student_bp.route('/exercises')
def list_exercises():
    if 'student_id' not in session:
        return redirect(url_for('auth.student_login'))
    
    student = Student.query.get(session['student_id'])
    
    try:
        student_grade = int(student.class_name[0])
    except (ValueError, TypeError, IndexError):
        student_grade = 6 
    
    exercises = Exercise.query.filter(
        Exercise.grade_level == student_grade
    ).order_by(Exercise.title.asc(), Exercise.id.desc()).all()
        
    return render_template('student/exercises.html', exercises=exercises)

# --- CHI TIẾT BÀI TẬP ĐỂ LÀM ---
@student_bp.route('/exercise/<int:exercise_id>')
def exercise_detail(exercise_id):
    if 'student_id' not in session:
        return redirect(url_for('auth.student_login'))
    
    exercise = Exercise.query.get_or_404(exercise_id)
    return render_template('student/exercise.html', exercise=exercise)

# --- API NHẬN FILE GHI ÂM VÀ CHẤM ĐIỂM AI ---
@student_bp.route('/api/submit_audio/<int:exercise_id>', methods=['POST'])
def submit_audio(exercise_id):
    if 'student_id' not in session:
        return jsonify({"success": False, "message": "Chưa đăng nhập"}), 401
        
    if 'audio' not in request.files:
        return jsonify({"success": False, "message": "Không tìm thấy file ghi âm"}), 400
        
    audio_file = request.files['audio']
    exercise = Exercise.query.get_or_404(exercise_id)
    
    # Lưu file tạm để AI xử lý
    ext = os.path.splitext(audio_file.filename)[1] or '.webm'
    upload_dir = os.path.join(os.getcwd(), 'temp_audio')
    os.makedirs(upload_dir, exist_ok=True)
    
    unique_name = f"sub_{session['student_id']}_{exercise_id}_{int(time.time())}{ext}"
    audio_path = os.path.join(upload_dir, unique_name)
    audio_file.save(audio_path)
    
    # Gọi AI Phân tích TRƯỚC khi xóa file
    analyzer = AudioAnalyzer()
    result = analyzer.analyze_audio(audio_path, exercise.content)
    
    # Upload lên Cloudinary
    from app.services.cloud_storage import upload_audio
    relative_audio_path = upload_audio(audio_path, folder='elt_voice/submissions')
    
    # Xóa file tạm SAU KHI đã upload và phân tích xong
    try:
        os.remove(audio_path)
    except:
        pass
    
    if not result['success']:
        return jsonify({"success": False, "message": "Lỗi phân tích âm thanh"}), 500
        
    # Lưu kết quả bài nộp vào Database
    submission = Submission(
        student_id=session['student_id'],
        exercise_id=exercise_id,
        overall_score=result['overall_score'],
        pronunciation_score=result['scores']['pronunciation'],
        fluency_score=result['scores']['fluency'],
        transcript=result['transcript'],
        audio_path=relative_audio_path,
        prosody_score=result['scores']['prosody'],
        clarity_score=result['scores']['clarity'],
        confidence_score=result['scores']['confidence'],
        pace_score=result['scores']['speed']
    )
    db.session.add(submission)
    db.session.commit()
    
    # Tính điểm XP thưởng
    result['xp_earned'] = int(result['overall_score'] * 15)
    
    # --- CẬP NHẬT ĐIỂM XP VÀ LEVEL THẬT VÀO DATABASE ---
    try:
        student = Student.query.get(session['student_id'])
        if student:
            student.total_xp += result['xp_earned']
            student.level = (student.total_xp // 1000) + 1
            db.session.commit()
    except Exception as e:
        print(f"Lỗi cập nhật XP: {e}")
        db.session.rollback()
    # ----------------------------------------------------

    # --- CẬP NHẬT STREAK (CHUỖI NGÀY HỌC) ---
    from datetime import date, timedelta
    today = date.today()
    student = Student.query.get(session['student_id'])
    
    if student.last_activity_date is None:
        student.current_streak = 1
    elif student.last_activity_date == today:
        pass
    elif student.last_activity_date == today - timedelta(days=1):
        student.current_streak += 1
    else:
        student.current_streak = 1
        
    student.last_activity_date = today
    db.session.commit()
    # ----------------------------------------

    # --- KIỂM TRA HOÀN THÀNH NHIỆM VỤ HÀNG NGÀY ---
    from app.models import DailyQuest, StudentQuest
    from datetime import datetime
    today = date.today()
    
    active_quests = DailyQuest.query.filter_by(is_active=True).all()
    for q in active_quests:
        sq = StudentQuest.query.filter_by(student_id=session['student_id'], quest_id=q.id, date=today).first()
        
        if not sq:
            sq = StudentQuest(student_id=session['student_id'], quest_id=q.id, date=today)
            db.session.add(sq)
            
        if not sq.completed:
            completed_now = False
            if q.quest_type == 'submission':
                completed_now = True
            elif q.quest_type == 'high_score' and result['overall_score'] >= 8.0:
                completed_now = True
                
            if completed_now:
                sq.completed = True
                sq.completed_at = datetime.utcnow()
                # Cộng thưởng XP
                student = Student.query.get(session['student_id'])
                student.total_xp += q.xp_reward
                print(f"🎉 Học sinh hoàn thành nhiệm vụ: {q.title} (+{q.xp_reward} XP)")
                
    db.session.commit()
    # -----------------------------------------------
    
    # --- KIỂM TRA VÀ CẤP HUY HIỆU TỰ ĐỘNG ---
    total_subs = Submission.query.filter_by(student_id=session['student_id']).count()
    earned_badge_ids = [sb.badge_id for sb in StudentBadge.query.filter_by(student_id=session['student_id']).all()]
    all_badges = Badge.query.all()
    
    for badge in all_badges:
        if badge.id in earned_badge_ids:
            continue
            
        earned = False
        if badge.condition_type == 'submission_count' and total_subs >= badge.condition_value:
            earned = True
        elif badge.condition_type == 'high_score' and result['overall_score'] >= badge.condition_value:
            earned = True
            
        if earned:
            new_badge = StudentBadge(student_id=session['student_id'], badge_id=badge.id)
            db.session.add(new_badge)
    
    db.session.commit()
    # -----------------------------------------
    
    return jsonify({"success": True, "data": result})

# --- LỊCH SỬ LÀM BÀI CỦA HỌC SINH ---
@student_bp.route('/history')
def history():
    if 'student_id' not in session:
        return redirect(url_for('auth.student_login'))
    
    submissions = db.session.query(Submission, Exercise)\
        .join(Exercise, Submission.exercise_id == Exercise.id)\
        .filter(Submission.student_id == session['student_id'])\
        .order_by(Submission.submitted_at.desc()).all()
        
    return render_template('student/history.html', submissions=submissions)

# --- GỢI Ý BÀI TẬP THÔNG MINH ---
@student_bp.route('/recommendations')
def recommendations():
    if 'student_id' not in session:
        return redirect(url_for('auth.student_login'))
    
    student_id = session['student_id']
    
    stats = db.session.query(
        func.avg(Submission.pronunciation_score).label('avg_pron'),
        func.avg(Submission.fluency_score).label('avg_flu'),
        func.avg(Submission.overall_score).label('avg_total')
    ).filter(Submission.student_id == student_id).first()

    weak_point = "Tổng thể"
    if stats and stats.avg_pron is not None:
        if stats.avg_pron < 1.5:
            weak_point = "Phát âm (Pronunciation)"
        elif stats.avg_flu < 1.5:
            weak_point = "Độ trôi chảy (Fluency)"
    
    done_exercise_ids = [sub.exercise_id for sub in Submission.query.filter_by(student_id=student_id).all()]
    
    suggested_exercises = Exercise.query.filter(
        ~Exercise.id.in_(done_exercise_ids) if done_exercise_ids else True
    ).order_by(func.random()).limit(3).all()

    return render_template('student/recommendations.html', 
                           weak_point=weak_point, 
                           stats=stats,
                           suggestions=suggested_exercises)

# --- TRANG HỒ SƠ CÁ NHÂN HỌC SINH ---
@student_bp.route('/profile')
def profile():
    if 'student_id' not in session:
        return redirect(url_for('auth.student_login'))
    
    student = Student.query.get(session['student_id'])
    
    total_submissions = Submission.query.filter_by(student_id=session['student_id']).count()
    avg_score = db.session.query(func.avg(Submission.overall_score))\
        .filter(Submission.student_id == session['student_id']).scalar() or 0.0
    
    my_badges = StudentBadge.query.filter_by(student_id=session['student_id']).all()
    
    return render_template('student/profile.html', 
                           student=student, 
                           total_submissions=total_submissions,
                           avg_score=round(float(avg_score), 1),
                           my_badges=my_badges)

# --- BẢNG XẾP HẠNG ---
@student_bp.route('/leaderboard')
def leaderboard():
    if 'student_id' not in session:
        return redirect(url_for('auth.student_login'))
    
    top_students = Student.query.order_by(Student.total_xp.desc()).limit(20).all()
    current_student = Student.query.get(session['student_id'])
    all_students = Student.query.order_by(Student.total_xp.desc()).all()
    
    current_rank = next((i + 1 for i, s in enumerate(all_students) if s.id == current_student.id), None)
    
    return render_template('student/leaderboard.html', 
                           top_students=top_students, 
                           current_student=current_student,
                           current_rank=current_rank)

# --- CHATBOT AI ---
@student_bp.route('/api/chatbot', methods=['POST'])
def chatbot():
    if 'student_id' not in session:
        return jsonify({"success": False, "message": "Chưa đăng nhập"}), 401
        
    data = request.get_json()
    user_message = data.get('message', '')
    
    if not user_message:
        return jsonify({"success": False, "message": "Tin nhắn trống"}), 400

    try:
        client = genai.Client(api_key=current_app.config['GEMINI_API_KEY'])
        
        prompt = f"""
        Bạn là một giáo viên dạy tiếng Anh tận tâm, vui tính tên là ELT Bot. 
        Bạn đang trò chuyện trực tiếp với một học sinh cấp 2 (THCS) của mình.

        QUY TẮC BẮT BUỘC:
        1. Luôn trả lời bằng TIẾNG VIỆT.
        2. Trả lời ngắn gọn, súc tích (dưới 100 chữ), dễ hiểu.
        3. Nếu học sinh chào hỏi, hãy chào lại và hỏi xem em cần giúp gì.
        4. Nếu học sinh hỏi về ngữ pháp, hãy giải thích ngắn gọn và cho 1 ví dụ.
        5. Nếu học sinh hỏi từ vựng, hãy cung cấp từ tiếng Anh, nghĩa tiếng Việt và phiên âm IPA.
        6. Tuyệt đối KHÔNG trả lời bằng những câu vô nghĩa hoặc lặp lại câu hỏi.

        Câu hỏi của học sinh: "{user_message}"
        """
        
        max_retries = 3
        for attempt in range(max_retries):
            try:
                response = client.models.generate_content(
                    model='gemini-3.5-flash',
                    contents=prompt
                )
                return jsonify({"success": True, "reply": response.text})
                
            except Exception as e:
                error_str = str(e)
                if '503' in error_str and attempt < max_retries - 1:
                    print(f"⏳ Model quá tải (Lần {attempt + 1}), thử lại...")
                    time.sleep(2)
                    continue
                else:
                    raise e
                    
    except Exception as e:
        print(f"Lỗi Chatbot: {e}")
        return jsonify({"success": False, "message": "Hệ thống đang bận, thầy/cô vui lòng thử lại sau ít phút!"}), 500

# --- API MỞ HỘP QUÀ MAY MẮN ---
@student_bp.route('/api/lucky_box', methods=['POST'])
def lucky_box():
    if 'student_id' not in session:
        return jsonify({"success": False, "message": "Chưa đăng nhập"}), 401
    
    import random
    student = Student.query.get(session['student_id'])
    
    reward_type = random.choices(['xp', 'badge'], weights=[70, 30])[0]
    
    if reward_type == 'xp':
        bonus_xp = random.choice([10, 20, 30, 50, 100])
        student.total_xp += bonus_xp
        student.level = (student.total_xp // 1000) + 1
        db.session.commit()
        return jsonify({
            "success": True,
            "type": "xp",
            "reward": f"🎉 Chúc mừng! Bạn nhận được {bonus_xp} XP từ Hộp Quà May Mắn!",
            "bonus_xp": bonus_xp
        })
    else:
        all_badges = Badge.query.all()
        earned_ids = [sb.badge_id for sb in StudentBadge.query.filter_by(student_id=session['student_id']).all()]
        available_badges = [b for b in all_badges if b.id not in earned_ids]
        
        if available_badges:
            lucky_badge = random.choice(available_badges)
            new_badge = StudentBadge(student_id=session['student_id'], badge_id=lucky_badge.id)
            db.session.add(new_badge)
            db.session.commit()
            return jsonify({
                "success": True,
                "type": "badge",
                "reward": f"🏆 Đặc biệt! Bạn mở khóa Huy hiệu: {lucky_badge.name}!",
                "badge_name": lucky_badge.name
            })
        else:
            bonus_xp = 50
            student.total_xp += bonus_xp
            db.session.commit()
            return jsonify({
                "success": True,
                "type": "xp",
                "reward": f"🎉 Chúc mừng! Bạn nhận được {bonus_xp} XP từ Hộp Quà May Mắn!",
                "bonus_xp": bonus_xp
            })