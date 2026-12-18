import os
import csv
from io import StringIO
from werkzeug.utils import secure_filename
from flask import Blueprint, render_template, session, redirect, url_for, request, flash, current_app, Response
from app.models import Student, Exercise, Submission, Teacher, TeacherClass, TeachingMaterial, StudentBadge
from app.extensions import db
from sqlalchemy import func

# Khởi tạo Blueprint
teacher_bp = Blueprint('teacher', __name__)

@teacher_bp.route('/dashboard')
def dashboard():
    if 'teacher_id' not in session:
        return redirect(url_for('auth.teacher_login'))
    
    total_students = Student.query.count()
    total_exercises = Exercise.query.count()
    total_submissions = Submission.query.count()
    
    avg_score_query = db.session.query(func.avg(Submission.overall_score)).scalar()
    avg_score = round(float(avg_score_query), 1) if avg_score_query else 0.0
    
    recent_submissions = db.session.query(Submission, Student, Exercise)\
        .join(Student, Submission.student_id == Student.id)\
        .join(Exercise, Submission.exercise_id == Exercise.id)\
        .order_by(Submission.submitted_at.desc()).limit(10).all()

    # Phân loại điểm để vẽ biểu đồ tròn
    gioi = Submission.query.filter(Submission.overall_score >= 8).count()
    kha = Submission.query.filter(Submission.overall_score >= 6.5, Submission.overall_score < 8).count()
    tb = Submission.query.filter(Submission.overall_score >= 5, Submission.overall_score < 6.5).count()
    yeu = Submission.query.filter(Submission.overall_score < 5).count()

    teacher = Teacher.query.get(session['teacher_id'])
    
    return render_template('teacher/dashboard.html', 
                           teacher=teacher, total_students=total_students,
                           total_exercises=total_exercises, total_submissions=total_submissions,
                           avg_score=avg_score, recent_submissions=recent_submissions,
                           gioi=gioi, kha=kha, tb=tb, yeu=yeu)

@teacher_bp.route('/exercises')
def manage_exercises():
    if 'teacher_id' not in session:
        return redirect(url_for('auth.teacher_login'))
    
    exercises = Exercise.query.filter_by(teacher_id=session['teacher_id'])\
        .order_by(Exercise.title.asc(), Exercise.id.desc()).all()
    return render_template('teacher/exercises.html', exercises=exercises)

@teacher_bp.route('/create_exercise', methods=['GET', 'POST'])
def create_exercise():
    if 'teacher_id' not in session:
        return redirect(url_for('auth.teacher_login'))

    if request.method == 'POST':
        try:
            title = request.form.get('title')
            content = request.form.get('content')
            vietnamese_meaning = request.form.get('vietnamese_meaning')
            ipa_pronunciation = request.form.get('ipa_pronunciation')
            difficulty = request.form.get('difficulty', 'beginner')
            grade_level = int(request.form.get('grade_level', 8))
            
            # Lấy class_id (có thể rỗng nếu giao cho tất cả)
            class_id = request.form.get('class_id')
            if class_id == '': class_id = None
            
            # --- XỬ LÝ ÂM THANH MẪU ---
            audio_file = request.files.get('audio_sample')
            audio_path = None
            
            # Ưu tiên 1: Nếu giáo viên có tải file lên
            if audio_file and audio_file.filename != '':
                upload_folder = os.path.join(current_app.root_path, 'static', 'uploads')
                os.makedirs(upload_folder, exist_ok=True)
                
                filename = secure_filename(audio_file.filename)
                import time
                unique_filename = f"ex_{int(time.time())}_{filename}"
                save_path = os.path.join(upload_folder, unique_filename)
                
                audio_file.save(save_path)
                audio_path = f"uploads/{unique_filename}"
            
            # Ưu tiên 2: Nếu không có file tải lên, TỰ ĐỘNG TẠO AUDIO BẰNG AI (gTTS)
            elif content:
                try:
                    from gtts import gTTS
                    upload_folder = os.path.join(current_app.root_path, 'static', 'uploads')
                    os.makedirs(upload_folder, exist_ok=True)
                    
                    import time
                    unique_filename = f"auto_tts_{int(time.time())}.mp3"
                    save_path = os.path.join(upload_folder, unique_filename)
                    
                    # Tạo audio từ văn bản tiếng Anh
                    tts = gTTS(text=content, lang='en', slow=False)
                    tts.save(save_path)
                    
                    audio_path = f"uploads/{unique_filename}"
                    print(f"✅ Đã tự động tạo audio AI cho câu: {content}")
                    
                except Exception as e:
                    print(f"⚠️ Không thể tự động tạo audio: {e}")
                    audio_path = None
            
            # Tạo bài tập mới
            new_ex = Exercise(
                title=title, content=content,
                vietnamese_meaning=vietnamese_meaning,
                ipa_pronunciation=ipa_pronunciation,
                difficulty=difficulty, grade_level=grade_level,
                topic="Custom", teacher_id=session['teacher_id'],
                audio_path=audio_path,
                class_id=class_id
            )
            
            db.session.add(new_ex)
            db.session.commit()
            
            flash('Tạo bài tập thành công!', 'success')
            return redirect(url_for('teacher.manage_exercises'))
            
        except Exception as e:
            print(f"Lỗi tạo bài tập: {e}")
            flash('Có lỗi xảy ra, vui lòng thử lại!', 'danger')
            
    # Lấy danh sách lớp học của giáo viên để hiển thị ở Form
    classes = TeacherClass.query.filter_by(teacher_id=session['teacher_id']).all()
    return render_template('teacher/create_exercise.html', classes=classes)

@teacher_bp.route('/submission/<int:submission_id>')
def view_submission(submission_id):
    if 'teacher_id' not in session:
        return redirect(url_for('auth.teacher_login'))
    
    data = db.session.query(Submission, Student, Exercise)\
        .join(Student, Submission.student_id == Student.id)\
        .join(Exercise, Submission.exercise_id == Exercise.id)\
        .filter(Submission.id == submission_id).first()
        
    if not data:
        flash('Không tìm thấy bài nộp!', 'danger')
        return redirect(url_for('teacher.dashboard'))
        
    sub, student, exercise = data
    return render_template('teacher/submission_detail.html', sub=sub, student=student, exercise=exercise)

# --- QUẢN LÝ LỚP HỌC ---
@teacher_bp.route('/classes', methods=['GET', 'POST'])
def manage_classes():
    if 'teacher_id' not in session:
        return redirect(url_for('auth.teacher_login'))
    
    if request.method == 'POST':
        class_name = request.form.get('class_name')
        subject = request.form.get('subject', 'English')
        if class_name:
            new_class = TeacherClass(teacher_id=session['teacher_id'], class_name=class_name, subject=subject)
            db.session.add(new_class)
            db.session.commit()
            flash('Tạo lớp học thành công!', 'success')
        return redirect(url_for('teacher.manage_classes'))
        
    classes = TeacherClass.query.filter_by(teacher_id=session['teacher_id']).all()
    return render_template('teacher/classes.html', classes=classes)

# --- THƯ VIỆN TÀI LIỆU ---
@teacher_bp.route('/materials', methods=['GET', 'POST'])
def manage_materials():
    if 'teacher_id' not in session:
        return redirect(url_for('auth.teacher_login'))
    
    if request.method == 'POST':
        title = request.form.get('title')
        description = request.form.get('description')
        file = request.files.get('file')
        
        file_path = None
        file_type = None
        if file and file.filename != '':
            upload_folder = os.path.join(current_app.root_path, 'static', 'uploads', 'materials')
            os.makedirs(upload_folder, exist_ok=True)
            import time
            filename = secure_filename(file.filename)
            unique_filename = f"mat_{int(time.time())}_{filename}"
            save_path = os.path.join(upload_folder, unique_filename)
            file.save(save_path)
            file_path = f"uploads/materials/{unique_filename}"
            file_type = filename.split('.')[-1].upper()
            
        if title:
            new_mat = TeachingMaterial(
                teacher_id=session['teacher_id'], title=title,
                description=description, file_path=file_path, file_type=file_type
            )
            db.session.add(new_mat)
            db.session.commit()
            flash('Upload tài liệu thành công!', 'success')
        return redirect(url_for('teacher.manage_materials'))
        
    materials = TeachingMaterial.query.filter_by(teacher_id=session['teacher_id']).order_by(TeachingMaterial.id.desc()).all()
    return render_template('teacher/materials.html', materials=materials)

# --- XÓA BÀI TẬP ---
@teacher_bp.route('/exercise/delete/<int:id>', methods=['POST'])
def delete_exercise(id):
    if 'teacher_id' not in session:
        return redirect(url_for('auth.teacher_login'))
    
    ex = Exercise.query.get_or_404(id)
    if ex.audio_path:
        file_path = os.path.join(current_app.root_path, 'static', ex.audio_path)
        if os.path.exists(file_path):
            os.remove(file_path)
            
    db.session.delete(ex)
    db.session.commit()
    flash('Đã xóa bài tập thành công!', 'success')
    return redirect(url_for('teacher.manage_exercises'))

# --- XÓA LỚP HỌC ---
@teacher_bp.route('/class/delete/<int:id>', methods=['POST'])
def delete_class(id):
    if 'teacher_id' not in session:
        return redirect(url_for('auth.teacher_login'))
    
    c = TeacherClass.query.get_or_404(id)
    db.session.delete(c)
    db.session.commit()
    flash('Đã xóa lớp học!', 'success')
    return redirect(url_for('teacher.manage_classes'))

# --- XÓA TÀI LIỆU ---
@teacher_bp.route('/material/delete/<int:id>', methods=['POST'])
def delete_material(id):
    if 'teacher_id' not in session:
        return redirect(url_for('auth.teacher_login'))
    
    m = TeachingMaterial.query.get_or_404(id)
    if m.file_path:
        file_path = os.path.join(current_app.root_path, 'static', m.file_path)
        if os.path.exists(file_path):
            os.remove(file_path)
            
    db.session.delete(m)
    db.session.commit()
    flash('Đã xóa tài liệu!', 'success')
    return redirect(url_for('teacher.manage_materials'))

# --- CHỈNH SỬA BÀI TẬP ---
@teacher_bp.route('/exercise/edit/<int:id>', methods=['GET', 'POST'])
def edit_exercise(id):
    if 'teacher_id' not in session:
        return redirect(url_for('auth.teacher_login'))
    
    ex = Exercise.query.get_or_404(id)
    
    if request.method == 'POST':
        try:
            ex.title = request.form.get('title')
            ex.content = request.form.get('content')
            ex.vietnamese_meaning = request.form.get('vietnamese_meaning')
            ex.ipa_pronunciation = request.form.get('ipa_pronunciation')
            ex.difficulty = request.form.get('difficulty')
            ex.grade_level = int(request.form.get('grade_level'))
            
            class_id = request.form.get('class_id')
            ex.class_id = None if class_id == '' else class_id
            
            # Xử lý nếu giáo viên muốn tải lên file âm thanh mới
            audio_file = request.files.get('audio_sample')
            if audio_file and audio_file.filename != '':
                # Xóa file cũ nếu có
                if ex.audio_path:
                    old_path = os.path.join(current_app.root_path, 'static', ex.audio_path)
                    if os.path.exists(old_path):
                        os.remove(old_path)
                
                upload_folder = os.path.join(current_app.root_path, 'static', 'uploads')
                filename = secure_filename(audio_file.filename)
                import time
                unique_filename = f"ex_{int(time.time())}_{filename}"
                save_path = os.path.join(upload_folder, unique_filename)
                audio_file.save(save_path)
                ex.audio_path = f"uploads/{unique_filename}"
            
            # Nếu nội dung thay đổi và không có file mới, tự động tạo lại audio AI
            elif request.form.get('content') != ex.content:
                try:
                    from gtts import gTTS
                    if ex.audio_path:
                        old_path = os.path.join(current_app.root_path, 'static', ex.audio_path)
                        if os.path.exists(old_path): os.remove(old_path)
                    
                    import time
                    unique_filename = f"auto_tts_{int(time.time())}.mp3"
                    save_path = os.path.join(upload_folder, unique_filename)
                    tts = gTTS(text=ex.content, lang='en', slow=False)
                    tts.save(save_path)
                    ex.audio_path = f"uploads/{unique_filename}"
                except:
                    pass
            
            db.session.commit()
            flash('Cập nhật bài tập thành công!', 'success')
            return redirect(url_for('teacher.manage_exercises'))
            
        except Exception as e:
            print(f"Lỗi sửa bài tập: {e}")
            flash('Lỗi cập nhật bài tập!', 'danger')
            
    classes = TeacherClass.query.filter_by(teacher_id=session['teacher_id']).all()
    return render_template('teacher/edit_exercise.html', ex=ex, classes=classes)

# ==========================================
# CÁC ROUTE MỚI CHO PHÂN TÍCH VÀ XUẤT BÁO CÁO
# ==========================================

# --- TRANG ANALYTICS CHO GIÁO VIÊN (CÓ LỌC THEO KHỐI) ---
@teacher_bp.route('/analytics')
def analytics():
    if 'teacher_id' not in session:
        return redirect(url_for('auth.teacher_login'))
    
    # Lấy Khối được chọn từ thanh Dropdown (mặc định là 0 = Tất cả)
    selected_grade = request.args.get('grade', type=int, default=0)
    
    # --- 1. THỐNG KÊ LƯỢT NỘP BÀI THEO BÀI TẬP ---
    query_counts = db.session.query(Exercise.title, func.count(Submission.id))\
        .join(Submission, Exercise.id == Submission.exercise_id)
        
    if selected_grade > 0:
        query_counts = query_counts.filter(Exercise.grade_level == selected_grade)
        
    exercise_counts = query_counts.group_by(Exercise.id).all()
    
    labels = [item[0] for item in exercise_counts]
    data = [item[1] for item in exercise_counts]

    # --- 2. TOP 5 HỌC SINH XUẤT SẮC ---
    query_top = db.session.query(
        Student.full_name, 
        func.avg(Submission.overall_score).label('avg_score')
    ).join(Submission, Student.id == Submission.student_id)
    
    if selected_grade > 0:
        query_top = query_top.filter(Exercise.grade_level == selected_grade)\
            .join(Exercise, Submission.exercise_id == Exercise.id)
            
    top_students = query_top.group_by(Student.id)\
     .order_by(func.avg(Submission.overall_score).desc())\
     .limit(5).all()

    return render_template('teacher/analytics.html', 
                           labels=labels, data=data, top_students=top_students,
                           selected_grade=selected_grade)

# --- XUẤT BÁO CÁO ĐIỂM RA FILE CSV (MỞ BẰNG EXCEL) ---
@teacher_bp.route('/export/excel')
def export_excel():
    if 'teacher_id' not in session:
        return redirect(url_for('auth.teacher_login'))
    
    # Lấy toàn bộ dữ liệu bài nộp
    submissions = db.session.query(Submission, Student, Exercise)\
        .join(Student, Submission.student_id == Student.id)\
        .join(Exercise, Submission.exercise_id == Exercise.id)\
        .order_by(Submission.submitted_at.desc()).all()
    
    # Tạo file CSV trong bộ nhớ
    si = StringIO()
    cw = csv.writer(si)
    # Viết dòng tiêu đề
    cw.writerow(['Mã Bài Nộp', 'Tên Học Sinh', 'Lớp', 'Bài Tập', 'Điểm Tổng', 'Điểm Phát Âm', 'Điểm Trôi Chảy', 'Thời Gian Nộp'])
    
    for sub, student, exercise in submissions:
        cw.writerow([
            sub.id, student.full_name, student.class_name, exercise.title,
            sub.overall_score, sub.pronunciation_score, sub.fluency_score,
            sub.submitted_at.strftime('%d/%m/%Y %H:%M')
        ])
    
    output = si.getvalue()
    # Thêm BOM để Excel hiển thị đúng tiếng Việt
    output = '\ufeff' + output 
    
    return Response(
        output,
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment;filename=bao_cao_diem_elt_voice.csv"}
    )

# --- QUẢN LÝ TOÀN BỘ HỌC SINH ---
@teacher_bp.route('/students')
def manage_students():
    if 'teacher_id' not in session:
        return redirect(url_for('auth.teacher_login'))
    
    # Lấy tất cả tên lớp duy nhất, chuẩn hóa chữ hoa (VD: 6a1 -> 6A1)
    raw_classes = db.session.query(Student.class_name).distinct().all()
    all_classes = sorted(set([c[0].upper() for c in raw_classes if c[0]]))
    
    # Lọc theo lớp nếu có yêu cầu (không phân biệt hoa thường)
    selected_class = request.args.get('class_name', '').strip().upper()
    
    query = db.session.query(
        Student,
        func.count(Submission.id).label('total_submissions'),
        func.avg(Submission.overall_score).label('avg_score')
    ).outerjoin(Submission, Student.id == Submission.student_id)
    
    if selected_class:
        # Dùng func.upper để so sánh không phân biệt hoa thường
        query = query.filter(func.upper(Student.class_name) == selected_class)
        
    students_data = query.group_by(Student.id).order_by(Student.created_at.desc()).all()

    return render_template('teacher/students.html', 
                           students=students_data, 
                           all_classes=all_classes,
                           selected_class=selected_class)

# --- GIÁO VIÊN CHẤM ĐIỂM LẠI VÀ NHẬN XÉT ---
@teacher_bp.route('/submission/<int:submission_id>/grade', methods=['POST'])
def grade_submission(submission_id):
    if 'teacher_id' not in session:
        return redirect(url_for('auth.teacher_login'))
    
    sub = Submission.query.get_or_404(submission_id)
    
    # Lấy điểm và nhận xét từ form
    new_score = request.form.get('teacher_score')
    feedback = request.form.get('teacher_feedback')
    
    if new_score:
        sub.teacher_score = float(new_score)
    if feedback:
        sub.teacher_feedback = feedback
        
    db.session.commit()
    flash('Đã lưu đánh giá của giáo viên thành công!', 'success')
    
    return redirect(url_for('teacher.view_submission', submission_id=sub.id))

# --- XUẤT PHIẾU ĐIỂM PDF (PRINT VIEW) ---
@teacher_bp.route('/export_pdf/<int:submission_id>')
def export_pdf(submission_id):
    if 'teacher_id' not in session:
        return redirect(url_for('auth.teacher_login'))
    
    # Lấy thông tin bài nộp
    data = db.session.query(Submission, Student, Exercise)\
        .join(Student, Submission.student_id == Student.id)\
        .join(Exercise, Submission.exercise_id == Exercise.id)\
        .filter(Submission.id == submission_id).first()
        
    if not data:
        flash('Không tìm thấy bài nộp!', 'danger')
        return redirect(url_for('teacher.dashboard'))
        
    sub, student, exercise = data
    
    # Render một giao diện đặc biệt dành riêng cho việc in ấn
    return render_template('teacher/print_report.html', sub=sub, student=student, exercise=exercise)

# --- XEM TẤT CẢ BÀI NỘP ---
@teacher_bp.route('/submissions')
def view_all_submissions():
    if 'teacher_id' not in session:
        return redirect(url_for('auth.teacher_login'))
    
    # Lấy tất cả bài nộp, sắp xếp mới nhất lên đầu
    all_submissions = db.session.query(Submission, Student, Exercise)\
        .join(Student, Submission.student_id == Student.id)\
        .join(Exercise, Submission.exercise_id == Exercise.id)\
        .order_by(Submission.submitted_at.desc()).all()
        
    return render_template('teacher/all_submissions.html', submissions=all_submissions)

# --- QUẢN LÝ HỌC SINH TRONG LỚP ---
@teacher_bp.route('/class/<int:class_id>/students')
def class_students(class_id):
    if 'teacher_id' not in session:
        return redirect(url_for('auth.teacher_login'))
    
    # Lấy thông tin lớp học
    class_obj = TeacherClass.query.get_or_404(class_id)
    
    # Tìm tất cả học sinh có tên lớp trùng với tên lớp này (không phân biệt hoa/thường)
    students = Student.query.filter(
        func.upper(Student.class_name) == class_obj.class_name.upper()
    ).order_by(Student.created_at.desc()).all()
    
    # Thống kê bài nộp và điểm trung bình cho từng học sinh
    students_data = []
    for st in students:
        total_subs = Submission.query.filter_by(student_id=st.id).count()
        avg_score = db.session.query(func.avg(Submission.overall_score))\
            .filter(Submission.student_id == st.id).scalar() or 0.0
        students_data.append({
            'student': st,
            'total_subs': total_subs,
            'avg_score': round(float(avg_score), 1)
        })
    
    return render_template('teacher/class_students.html', 
                           class_obj=class_obj, 
                           students_data=students_data)

# --- XEM CHI TIẾT HỌC SINH ---
@teacher_bp.route('/student/<int:student_id>')
def view_student(student_id):
    if 'teacher_id' not in session:
        return redirect(url_for('auth.teacher_login'))
    
    student = Student.query.get_or_404(student_id)
    
    # Lấy tất cả bài nộp của học sinh này
    submissions = db.session.query(Submission, Exercise)\
        .join(Exercise, Submission.exercise_id == Exercise.id)\
        .filter(Submission.student_id == student_id)\
        .order_by(Submission.submitted_at.desc()).all()
    
    # Thống kê
    total_subs = len(submissions)
    avg_score = db.session.query(func.avg(Submission.overall_score))\
        .filter(Submission.student_id == student_id).scalar() or 0.0
    
    my_badges = StudentBadge.query.filter_by(student_id=student_id).all()
    
    return render_template('teacher/student_detail.html', 
                           student=student, 
                           submissions=submissions,
                           total_subs=total_subs,
                           avg_score=round(float(avg_score), 1),
                           my_badges=my_badges)