from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from app.models import Student, Teacher
from app.extensions import db
import random
import string

auth_bp = Blueprint('auth', __name__)

# --- ĐĂNG NHẬP HỌC SINH ---
@auth_bp.route('/student/login', methods=['GET', 'POST'])
def student_login():
    if request.method == 'POST':
        full_name = request.form.get('full_name', '').strip()
        class_name = request.form.get('class_name', '').strip()
        password = request.form.get('password', '')
        
        if not full_name or not class_name or not password:
            flash('Vui lòng nhập đầy đủ thông tin!', 'danger')
            return redirect(url_for('auth.student_login'))
            
        student = Student.query.filter_by(full_name=full_name, class_name=class_name).first()
        
        if student:
            # Nếu tài khoản đã có mật khẩu -> Kiểm tra
            if student.password_hash:
                if student.check_password(password):
                    session['student_id'] = student.id
                    session['student_name'] = student.full_name
                    flash(f'Chào mừng {student.full_name} quay trở lại!', 'success')
                    return redirect(url_for('student.dashboard'))
                else:
                    flash('Mật khẩu không chính xác!', 'danger')
                    return redirect(url_for('auth.student_login'))
            else:
                # Trường hợp hy hữu (tài khoản mới toanh chưa có pass)
                student.set_password(password)
                db.session.commit()
                session['student_id'] = student.id
                session['student_name'] = student.full_name
                return redirect(url_for('student.dashboard'))
        else:
            # CHƯA CÓ TÀI KHOẢN -> Tự động đăng ký với mật khẩu vừa nhập
            new_student = Student(full_name=full_name, class_name=class_name)
            new_student.set_password(password)
            db.session.add(new_student)
            db.session.commit()
            
            session['student_id'] = new_student.id
            session['student_name'] = new_student.full_name
            flash(f'Đã tạo tài khoản mới cho {new_student.full_name}!', 'success')
            return redirect(url_for('student.dashboard'))

    return render_template('auth/login.html', role='Học Sinh', color='success')

# --- ĐĂNG NHẬP GIÁO VIÊN ---
@auth_bp.route('/teacher/login', methods=['GET', 'POST'])
def teacher_login():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        
        teacher = Teacher.query.filter_by(email=email).first()
        if teacher and teacher.check_password(password):
            session['teacher_id'] = teacher.id
            session['teacher_name'] = teacher.full_name
            flash(f'Chào mừng thầy/cô {teacher.full_name}!', 'success')
            return redirect(url_for('teacher.dashboard'))
            
        flash('Email hoặc mật khẩu không đúng!', 'danger')
        
    return render_template('auth/login.html', role='Giáo Viên', color='primary')

# --- ĐĂNG KÝ GIÁO VIÊN (MỚI THÊM) ---
@auth_bp.route('/teacher/register', methods=['GET', 'POST'])
def teacher_register():
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        full_name = request.form.get('full_name', '').strip()
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')
        
        # 1. Kiểm tra dữ liệu đầu vào
        if not email or not full_name or not password:
            flash('Vui lòng điền đầy đủ thông tin!', 'danger')
            return redirect(url_for('auth.teacher_register'))
            
        if password != confirm_password:
            flash('Mật khẩu xác nhận không khớp!', 'danger')
            return redirect(url_for('auth.teacher_register'))
            
        if len(password) < 6:
            flash('Mật khẩu phải có ít nhất 6 ký tự!', 'danger')
            return redirect(url_for('auth.teacher_register'))

        # 2. Kiểm tra email đã tồn tại chưa
        existing_teacher = Teacher.query.filter_by(email=email).first()
        if existing_teacher:
            flash('Email này đã được sử dụng. Vui lòng chọn email khác!', 'danger')
            return redirect(url_for('auth.teacher_register'))

        # 3. Tạo tài khoản mới
        try:
            new_teacher = Teacher(email=email, full_name=full_name)
            new_teacher.set_password(password)
            
            db.session.add(new_teacher)
            db.session.commit()
            
            flash('Đăng ký tài khoản thành công! Vui lòng đăng nhập.', 'success')
            return redirect(url_for('auth.teacher_login'))
        except Exception as e:
            print(f"Lỗi đăng ký: {e}")
            flash('Có lỗi xảy ra trong quá trình đăng ký. Vui lòng thử lại!', 'danger')
            return redirect(url_for('auth.teacher_register'))

    # Nếu là GET, hiển thị form đăng ký
    return render_template('auth/register.html')

# --- ĐĂNG XUẤT ---
@auth_bp.route('/logout')
def logout():
    session.clear()
    flash('Đã đăng xuất thành công!', 'info')
    return redirect(url_for('index'))

# --- ĐỔI MẬT KHẨU CHO GIÁO VIÊN ---
@auth_bp.route('/teacher/change_password', methods=['GET', 'POST'])
def change_password():
    if 'teacher_id' not in session:
        return redirect(url_for('auth.teacher_login'))
    
    if request.method == 'POST':
        old_pass = request.form.get('old_password')
        new_pass = request.form.get('new_password')
        confirm_pass = request.form.get('confirm_password')
        
        teacher = Teacher.query.get(session['teacher_id'])
        
        if not teacher.check_password(old_pass):
            flash('Mật khẩu cũ không đúng!', 'danger')
        elif new_pass != confirm_pass:
            flash('Mật khẩu xác nhận không khớp!', 'danger')
        elif len(new_pass) < 6:
            flash('Mật khẩu mới phải từ 6 ký tự!', 'danger')
        else:
            teacher.set_password(new_pass)
            db.session.commit()
            flash('Đổi mật khẩu thành công!', 'success')
            return redirect(url_for('teacher.dashboard'))
            
    return render_template('auth/change_password.html')

# --- QUÊN MẬT KHẨU (CẤP LẠI MẬT KHẨU TẠM THỜI) ---
@auth_bp.route('/teacher/forgot_password', methods=['GET', 'POST'])
def forgot_password():
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        
        teacher = Teacher.query.filter_by(email=email).first()
        if teacher:
            # Tạo mật khẩu ngẫu nhiên 8 ký tự
            new_pass = ''.join(random.choices(string.ascii_letters + string.digits, k=8))
            teacher.set_password(new_pass)
            db.session.commit()
            
            # Trong thực tế sẽ gửi email. Ở đây ta hiển thị qua Flash Message
            flash(f'Mật khẩu mới của bạn là: {new_pass} . Hãy đăng nhập và đổi lại ngay!', 'success')
            return redirect(url_for('auth.teacher_login'))
        else:
            flash('Email không tồn tại trong hệ thống!', 'danger')
            return redirect(url_for('auth.forgot_password'))
            
    return render_template('auth/forgot_password.html')

# --- ĐỔI MẬT KHẨU CHO HỌC SINH ---
@auth_bp.route('/student/change_password', methods=['GET', 'POST'])
def student_change_password():
    if 'student_id' not in session:
        return redirect(url_for('auth.student_login'))
    
    if request.method == 'POST':
        old_pass = request.form.get('old_password')
        new_pass = request.form.get('new_password')
        confirm_pass = request.form.get('confirm_password')
        
        student = Student.query.get(session['student_id'])
        
        if not student.password_hash or not student.check_password(old_pass):
            flash('Mật khẩu cũ không đúng!', 'danger')
        elif new_pass != confirm_pass:
            flash('Mật khẩu xác nhận không khớp!', 'danger')
        elif len(new_pass) < 6:
            flash('Mật khẩu mới phải từ 6 ký tự!', 'danger')
        else:
            student.set_password(new_pass)
            db.session.commit()
            flash('Đổi mật khẩu thành công!', 'success')
            return redirect(url_for('student.dashboard'))
            
    return render_template('auth/change_password.html', is_student=True)