import os
import librosa
import numpy as np
from difflib import SequenceMatcher

# Import Whisper AI
try:
    import whisper
    WHISPER_AVAILABLE = True
except ImportError:
    WHISPER_AVAILABLE = False
    print("⚠️ Chưa cài đặt Whisper, vui lòng chạy: pip install openai-whisper")

class AudioAnalyzer:
    def __init__(self):
        self.model = None
        if WHISPER_AVAILABLE:
            print("⏳ Đang tải mô hình Whisper (base)...")
            # base là model nhẹ, chạy khá nhanh và đủ tốt cho tiếng Anh
            self.model = whisper.load_model("base") 

    def analyze_audio(self, audio_path, reference_text):
        """Pipeline xử lý âm thanh và chấm điểm đa tiêu chí"""
        try:
            # Bước 1: Trích xuất đặc trưng âm học (Librosa xử lý được webm trực tiếp)
            y, sr_rate = librosa.load(audio_path, sr=16000)
            duration = float(librosa.get_duration(y=y, sr=sr_rate))
            rms = librosa.feature.rms(y=y)[0]
            pitches, magnitudes = librosa.piptrack(y=y, sr=sr_rate)
            
            # Bước 2: Nhận dạng giọng nói (Speech-to-Text)
            if self.model:
                # Sử dụng Whisper AI (nhận diện chuẩn hơn, hỗ trợ webm trực tiếp)
                result = self.model.transcribe(audio_path, language='en', fp16=False)
                transcript = result.get('text', '').strip().lower()
            else:
                # Fallback nếu không có Whisper
                transcript = "whisper_not_available"
            
            # Xử lý trường hợp không nghe thấy gì
            if not transcript:
                transcript = "cannot_understand_audio"

            # Bước 3: Tính điểm 6 tiêu chí
            scores = self._calculate_scores(
                transcript, reference_text, duration, rms, pitches
            )
            
            # Bước 4: Phân tích từng từ
            word_analysis = self._analyze_words(transcript, reference_text)
            
            # Bước 5: Trả về JSON (Đảm bảo mọi số liệu là float chuẩn của Python)
            return {
                "success": True,
                "transcript": transcript,
                "overall_score": float(scores["overall"]),
                "scores": {
                    "pronunciation": float(scores["scores"]["pronunciation"]),
                    "fluency": float(scores["scores"]["fluency"]),
                    "clarity": float(scores["scores"]["clarity"]),
                    "confidence": float(scores["scores"]["confidence"]),
                    "speed": float(scores["scores"]["speed"]),
                    "prosody": float(scores["scores"]["prosody"])
                },
                "feedback": str(scores["feedback"]),
                "word_analysis": word_analysis
            }
            
        except Exception as e:
            print(f"Lỗi phân tích âm thanh: {e}")
            return {"success": False, "error": str(e)}

    def _calculate_scores(self, transcript, reference, duration, rms, pitches):
        """Thuật toán chấm điểm đa tiêu chí (Tổng 10 điểm) - ĐÃ SỬA LỖI LOGIC"""
        scores = {}
        
        if transcript in ["cannot_understand_audio", "whisper_not_available"]:
            return {
                "scores": {k: 0.0 for k in ["pronunciation", "fluency", "clarity", "confidence", "speed", "prosody"]},
                "overall": 0.0,
                "feedback": "Không thể nhận diện giọng nói. Vui lòng kiểm tra lại Micro và thử lại."
            }

        # 1. Phát âm (Tối đa 2.0)
        similarity = SequenceMatcher(None, reference.lower(), transcript).ratio()
        scores["pronunciation"] = round(similarity * 2.0, 1)
        
        # 2. Độ trôi chảy (Tối đa 2.0)
        word_count = len(transcript.split())
        wpm = (word_count / max(duration, 1)) * 60
        if 90 <= wpm <= 130: fluency_score = 2.0
        elif wpm < 90: fluency_score = 2.0 - ((90 - wpm) / 90)
        else: fluency_score = 2.0 - ((wpm - 130) / 130)
        scores["fluency"] = round(max(0.5, min(2.0, fluency_score)), 1)
        
        # 3. Độ rõ ràng (Tối đa 2.0)
        avg_rms = float(np.mean(rms))
        clarity_score = 2.0 if avg_rms > 0.02 else 1.0 + (avg_rms / 0.02)
        scores["clarity"] = round(max(0.5, min(2.0, clarity_score)), 1)
        
        # 4. Tự tin (Tối đa 1.5)
        valid_pitches = pitches[pitches > 0]
        if len(valid_pitches) > 0:
            pitch_std = float(np.std(valid_pitches))
            confidence_score = 1.5 - min(1.0, (pitch_std / 100))
        else:
            confidence_score = 0.75
        scores["confidence"] = round(max(0.5, confidence_score), 1)
        
        # 5. Tốc độ (Tối đa 1.5)
        if 90 <= wpm <= 130: speed_score = 1.5
        elif wpm < 90: speed_score = 1.5 - ((90 - wpm) / 90)
        else: speed_score = 1.5 - ((wpm - 130) / 130)
        scores["speed"] = round(max(0.5, min(1.5, speed_score)), 1)

        # 6. Ngữ điệu (Tối đa 1.0)
        if len(valid_pitches) > 1:
            pitch_range = float(np.max(valid_pitches) - np.min(valid_pitches))
            prosody_score = min(1.0, (pitch_range / 100.0) * 1.0)
        else:
            prosody_score = 0.5
        scores["prosody"] = round(max(0.5, prosody_score), 1)
        
        # Tính tổng điểm thô (Tối đa 10)
        total_raw = sum(scores.values())
        
        # --- THUẬT TOÁN PHẠT (PENALTY LOGIC) ---
        # Nếu điểm phát âm quá thấp (đọc sai từ), điểm tổng không thể cao.
        # Quy tắc: Điểm tổng tối đa = (Điểm phát âm) * 3.5 + 2.5
        # Ví dụ: Phát âm 0.4 -> Max tổng = (0.4 * 3.5) + 2.5 = 3.9 điểm
        # Phát âm 2.0 -> Max tổng = (2.0 * 3.5) + 2.5 = 9.5 điểm (Không bao giờ cho điểm 10 tuyệt đối dễ dãi)
        max_allowed_score = (scores["pronunciation"] * 3.5) + 2.5
        
        overall = min(total_raw, max_allowed_score)
        overall = round(overall, 1)
        
        # Tạo Feedback thông minh hơn
        if similarity < 0.5:
            feedback = f"Độ chính xác quá thấp ({int(similarity*100)}%). Có vẻ bạn đang đọc sai từ hoặc nói không đúng câu mẫu. Hãy thử lại!"
        else:
            feedback = f"Độ chính xác: {int(similarity*100)}%. "
            if overall >= 8: feedback += "Phát âm rất tốt, tiếp tục phát huy!"
            elif overall >= 5: feedback += "Khá tốt, cần chú ý tốc độ nói."
            else: feedback += "Cần luyện tập thêm."

        return {"scores": scores, "overall": overall, "feedback": feedback}

    def _analyze_words(self, transcript, reference):
        """Phân tích từ-level"""
        if transcript in ["cannot_understand_audio", "whisper_not_available"]:
            return []
            
        ref_words = reference.lower().split()
        trans_words = transcript.lower().split()
        matcher = SequenceMatcher(None, ref_words, trans_words)
        
        word_analysis = []
        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag == 'equal':
                for w in ref_words[i1:i2]:
                    word_analysis.append({"word": str(w), "status": "correct"})
            elif tag == 'replace':
                for w in trans_words[j1:j2]:
                    word_analysis.append({"word": str(w), "status": "incorrect"})
            elif tag == 'delete': # Thiếu từ
                for w in ref_words[i1:i2]:
                    word_analysis.append({"word": str(w), "status": "missing"})
            elif tag == 'insert': # Thừa từ
                for w in trans_words[j1:j2]:
                    word_analysis.append({"word": str(w), "status": "extra"})
        return word_analysis