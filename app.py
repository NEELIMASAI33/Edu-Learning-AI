from flask import Flask, render_template, request, redirect, session, jsonify
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from groq import Groq
from reportlab.pdfgen import canvas
import os

app = Flask(__name__)
app.secret_key = "secret123"

app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///edulearn.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)

# ================= DATABASE =================

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(100))
    email = db.Column(db.String(120), unique=True)
    password_hash = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=db.func.current_timestamp())


class Course(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200))
    description = db.Column(db.Text)
    instructor = db.Column(db.String(100))
    level = db.Column(db.String(50))  # Beginner, Intermediate, Advanced
    lessons = db.relationship('Lesson', backref='course', lazy=True)


class Lesson(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.Integer, db.ForeignKey('course.id'))
    title = db.Column(db.String(200))
    order = db.Column(db.Integer)
    videos = db.relationship('Video', backref='lesson', lazy=True)


class Video(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    lesson_id = db.Column(db.Integer, db.ForeignKey('lesson.id'))
    title = db.Column(db.String(200))
    filename = db.Column(db.String(200))
    duration = db.Column(db.Integer)  # in seconds
    
    @property
    def video_url(self):
        """Returns the full URL path to the video"""
        # If filename starts with http, it's a YouTube URL, return as-is
        if self.filename.startswith('http'):
            return self.filename
        # Otherwise, treat as local video file
        return f"/static/videos/{self.filename}"


class Enrollment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    course_id = db.Column(db.Integer, db.ForeignKey('course.id'))
    progress_percentage = db.Column(db.Integer, default=0)
    enrolled_at = db.Column(db.DateTime, default=db.func.current_timestamp())


class VideoProgress(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    video_id = db.Column(db.Integer, db.ForeignKey('video.id'))
    completed = db.Column(db.Boolean, default=False)
    completed_at = db.Column(db.DateTime)


class Assessment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.Integer, db.ForeignKey('course.id'))
    title = db.Column(db.String(200))
    questions = db.Column(db.Text)  # JSON string of questions


class AssessmentResult(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    course_id = db.Column(db.Integer, db.ForeignKey('course.id'))
    score = db.Column(db.Integer)
    passed = db.Column(db.Boolean)
    attempted_at = db.Column(db.DateTime, default=db.func.current_timestamp())


def get_fallback_response(msg):
    """Smart keyword-based responses that always work - mimics real AI"""
    
    msg_lower = msg.lower()
    
    # Enrollment guide
    if any(word in msg_lower for word in ['enroll', 'enrolment', 'course', 'join', 'start course']):
        return """## 🎓 How to Enroll in Courses on EduLearn

**Step-by-Step Guide:**

1. **Login** first: Go to /login or /register new account
2. **Browse Courses**: Visit **/courses** page  
3. **Click Enroll**: Find your course → Click **'Enroll Now'** button
4. **Start Learning**: Redirected to course videos automatically
5. **Track Progress**: Dashboard shows your progress (videos watched)

**Dashboard Navigation (/dashboard):**
- Enrolled courses & completion %
- Continue watching videos
- Take assessments (70%+ to pass)

## Resources
• [Courses Page](/courses) - Browse all courses
• [Microsoft Learn](https://learn.microsoft.com/en-us/training/) - Free courses
• [Dashboard](/dashboard) - Your progress

**Pro Tip**: Complete videos in order → Auto-tracks progress → Assessment → Certificate! 🎉"""

    # Python questions
    elif any(word in msg_lower for word in ['python', 'py']):
        return """## 🐍 What is Python?

**Python** is a **versatile programming language** loved for:
- **Simple syntax** (easy to read/write)
- **Beginner-friendly** 
- **Multi-purpose**: Web, Data Science, AI, Automation, Games

### Key Features:
```python
# Simple & Readable
print('Hello, EduLearn!')
name = 'Student'
age = 25
if age >= 18:
    print('Welcome to advanced courses!')
```

**Uses in EduLearn Courses:**
- Backend development (like this Flask app)
- Data analysis 
- AI/ML models

## 🚀 Quick Start Resources:
• [W3Schools Python](https://www.w3schools.com/python/) - Interactive tutorial
• [Microsoft Learn Python](https://learn.microsoft.com/en-us/training/python/) - Official guide  
• [YouTube: Python Crash Course](https://www.youtube.com/watch?v=rfscVS0vtbw) - 4hr full course

**Try It**: Open VSCode → `print('Hello World!')` 💻"""

    # ML/AI questions
    elif any(word in msg_lower for word in ['ml', 'machine learning', 'ai', 'artificial']):
        return """## 🤖 What is Machine Learning (ML)?

**Machine Learning** = Computers learning from **data** without being explicitly programmed.

### Types of ML:
1. **Supervised** (labeled data): Email spam detection
2. **Unsupervised** (no labels): Customer grouping  
3. **Reinforcement** (trial/error): Game AI

### Real-World Examples:
```python
# Simple ML prediction (scikit-learn)
from sklearn.linear_model import LinearRegression
model = LinearRegression()
model.fit(X_train, y_train)  # Learn from data
prediction = model.predict(new_data)
```

**Why ML matters:**
- **Personalization** (Netflix recommendations)
- **Automation** (self-driving cars)
- **Prediction** (stock prices, weather)

## 🎓 Learning Path:
1. **Python basics** first
2. **Math**: Linear Algebra + Statistics
3. **Libraries**: scikit-learn → TensorFlow/PyTorch

## Resources:
• [Microsoft ML Beginner](https://learn.microsoft.com/en-us/training/machine-learning/)
• [W3Schools ML Intro](https://www.w3schools.com/python/python_ml_getting_started.asp) 
• [YouTube: ML A-Z](https://www.youtube.com/watch?v=GwIo3gDZCVQ)

**EduLearn Course**: Check **Python Programming Fundamentals** course! 📚"""

    # Dashboard/Courses navigation
    elif any(word in msg_lower for word in ['dashboard', 'progress', 'my courses']):
        return """## 📊 EduLearn Dashboard Guide

**Your Learning Hub at /dashboard:**

✅ **Enrolled Courses** - All your active courses
✅ **Progress Bars** - % complete per course  
✅ **Next Videos** - Continue exactly where you left off
✅ **Certificates** - Download completed course certs

**Quick Navigation:**
```
Home → Dashboard → Courses → Videos → Assessment → Certificate
                    ↓
                Track Progress Auto-magically ✨
```

**Pro Tips:**
• Videos **auto-track** completion
• **70%+** assessment = Certificate unlocked
• Use **AI Chat** anytime during learning

## Navigation Links:
• [/dashboard] - Your progress overview
• [/courses] - Browse & enroll  
• [/chat] - Ask me anything! (Current page)

**Ready? → Go to Dashboard now!** 🚀"""

    else:
        return """## ✨ Hi! I'm your EduLearn AI Assistant

I can help with:
• **Course enrollment** - How to join courses
• **Python programming** - Concepts + code examples  
• **Machine Learning** - AI/ML explanations
• **Study tips** - Effective learning strategies
• **Platform navigation** - Dashboard/courses guide

**EduLearn Workflow:**
1. Login/Register
2. Browse **/courses** 
3. **Enroll** → Watch videos
4. Assessment (70%+) → **Certificate** 🎉

## Quick Resources:
• [Microsoft Learn](https://learn.microsoft.com/en-us/training/)
• [W3Schools](https://www.w3schools.com/)
• [Courses](/courses) - Start learning!

**Ask me**: 'how to enroll courses', 'what is python', 'explain ML', etc.

**What would you like to learn today?** 📚💡"""


# ================= AI CHATBOT =================

try:
    api_key = os.getenv("GROQ_API_KEY")
    if api_key:
        client = Groq(api_key=api_key)
    else:
        print("Warning: No GROQ_API_KEY found. Chatbot will use fallback responses.")
        client = None
except Exception as e:
    print(f"Warning: Groq initialization failed: {e}")
    client = None

@app.route("/api/chatbot", methods=["POST"])
def chatbot():
    data = request.json
    msg = data.get("message", "").lower()

    # Enhanced system prompt with EduLearn platform guide and external resources
    system_prompt = """You are an AI tutor for EduLearn AI Platform. Your role is to help students learn by providing:
1. Clear explanations of concepts
2. Step-by-step problem solutions
3. Links to external learning resources (Microsoft Learn, W3Schools, YouTube, Infosys Springboard)

## 🎓 EduLearn Platform Guide
Help users navigate EduLearn:
1. **Login/Register**: Go to /login or /register
2. **Browse Courses**: Visit /courses to see all available courses
3. **Enroll**: Click "Enroll Now" button on any course → redirects to course videos
4. **Watch Videos**: Complete lessons in order (progress tracked automatically)
5. **Take Assessment**: 70%+ to pass and get Certificate
6. **Dashboard**: /dashboard shows your enrolled courses and progress
7. **AI Chat**: Current page - ask learning questions anytime!

For enrollment queries, provide these exact steps.

When answering questions:
- Provide clear, well-structured explanations
- Include code examples when relevant
- Suggest relevant YouTube videos, Microsoft Learn tutorials, W3Schools pages, or Infosys Springboard courses
- Always include clickable links to external resources
- Format your response with proper headings, bullet points, and code blocks

Available External Resources:
- Microsoft Learn: https://learn.microsoft.com/en-us/training/
- W3Schools: https://www.w3schools.com/
- YouTube Tutorials: Ask for specific topics and I'll suggest relevant videos
- Infosys Springboard: https://www.infosys.com/learn/

Example response format:
## Explanation
[Your explanation here]

## Resources
- [Microsoft Learn](link): Description
- [W3Schools](link): Description  
- [YouTube Video](link): Description

## Code Example
```python
# Example code here
```"""

    # Try Groq first, fallback to keyword responses
    if client:
        try:
            chat = client.chat.completions.create(
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": msg}
                ],
                model="llama-3.1-8b-instant"
            )
            reply = chat.choices[0].message.content
            return jsonify({"response": reply})
        except Exception as e:
            print(f"Groq error, using fallback: {e}")

    # Fallback keyword responses - always works!
    reply = get_fallback_response(msg)
    return jsonify({"response": reply})


# ================= ROUTES =================

@app.route("/")
def home():
    return render_template("index.html")


@app.route("/register", methods=["GET","POST"])
def register():

    if request.method=="POST":

        username=request.form.get("username","").strip()
        email=request.form.get("email","").strip()
        password=request.form.get("password","")
        confirmPassword=request.form.get("confirmPassword","")

        # Validation
        if not username or not email or not password:
            return render_template("register.html", error="All fields are required")

        if password != confirmPassword:
            return render_template("register.html", error="Passwords do not match")

        if len(password) < 4:
            return render_template("register.html", error="Password must be at least 4 characters long")

        # Check if email already exists
        existing_user = User.query.filter_by(email=email).first()
        if existing_user:
            return render_template("register.html", error="This email is already registered. Please use a different email or login.")

        try:
            hashed=generate_password_hash(password)
            user=User(username=username,email=email,password_hash=hashed)
            db.session.add(user)
            db.session.commit()
            return redirect("/login")
        except Exception as e:
            db.session.rollback()
            return render_template("register.html", error=f"Registration failed. Please try again.")

    return render_template("register.html")


@app.route("/login", methods=["GET","POST"])
def login():

    if request.method=="POST":

        email=request.form.get("email","").strip()
        password=request.form.get("password","")

        if not email or not password:
            return render_template("login.html", error="Please enter both email and password")

        user=User.query.filter_by(email=email).first()

        if user and check_password_hash(user.password_hash,password):
            session["user"]=user.username
            return redirect("/dashboard")
        else:
            return render_template("login.html", error="Invalid email or password")

    return render_template("login.html")


@app.route("/dashboard")
def dashboard():
    try:
        if "user" not in session:
            return redirect("/login")

        # Fetch the full user object from database
        user = User.query.filter_by(username=session["user"]).first()
        
        if not user:
            return redirect("/login")

        # Get user's enrollments with course details
        enrollments = db.session.query(Enrollment, Course).join(Course).filter(
            Enrollment.user_id == user.id
        ).all()
        
        # Calculate statistics
        total_courses = len(enrollments)
        completed_courses = sum(1 for e, c in enrollments if e.progress_percentage >= 100)
        total_progress = sum(e.progress_percentage for e, c in enrollments) if enrollments else 0
        avg_progress = int(total_progress / total_courses) if total_courses > 0 else 0
        completed_lessons = 0  # Calculate completed lessons if needed

        # Prepare course data for template
        enrolled_courses = []
        for enrollment, course in enrollments:
            # Get lessons and videos for progress calculation
            lessons = Lesson.query.filter_by(course_id=course.id).order_by(Lesson.order).all()
            
            course_data = {
                'id': course.id,
                'title': course.title,
                'description': course.description,
                'instructor': course.instructor,
                'level': course.level,
                'progress': enrollment.progress_percentage,
                'lessons_count': len(lessons),
                'enrolled_at': enrollment.enrolled_at
            }
            enrolled_courses.append(course_data)

        return render_template("dashboard.html", 
            user=user, 
            enrolled_courses=enrolled_courses,
            total_courses=total_courses,
            completed_courses=completed_courses,
            avg_progress=avg_progress
        )
    except Exception as e:
        print(f"Error in dashboard: {e}")
        return f"Error loading dashboard: {e}", 500


@app.route("/courses")
def courses():
    if "user" not in session:
        return redirect("/login")
    
    user = User.query.filter_by(username=session["user"]).first()
    if not user:
        return redirect("/login")
    
    # Get all courses with enrollment status
    all_courses = Course.query.all()
    user_enrollments = {e.course_id: e for e in Enrollment.query.filter_by(user_id=user.id).all()}
    
    courses_data = []
    for course in all_courses:
        courses_data.append({
            "id": course.id,
            "title": course.title,
            "description": course.description,
            "instructor": course.instructor,
            "level": course.level,
            "enrolled": course.id in user_enrollments
        })
    
    return render_template("courses.html", courses=courses_data)


@app.route("/assessment")
def assessment():
    return render_template("assessment.html")


@app.route("/certificate")
def certificate():

    username=session.get("user","student")

    filename=f"certificate_{username}.pdf"

    c=canvas.Canvas(filename)

    c.drawString(200,500,"Certificate of Completion")
    c.drawString(200,470,f"Awarded to {username}")
    c.drawString(200,440,"EduLearning AI Platform")

    c.save()

    return filename


@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")


# ================= CHAT ====
@app.route("/chat")
def chat():
    """AI Chatbot page"""
    if "user" not in session:
        return redirect("/login")
    
    user = User.query.filter_by(username=session["user"]).first()
    return render_template("chatbot.html", user=user)



# ================= FORGOT PASSWORD =================

@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        
        if not email:
            return render_template("forgot_password.html", error="Please enter your email address")
        
        # Check if user exists
        user = User.query.filter_by(email=email).first()
        
        if user:
            # In production, send actual email with reset link
            # For demo, we'll show the reset form directly
            session["reset_email"] = email
            return redirect("/reset-password")
        else:
            # Don't reveal if email exists or not for security
            return render_template("forgot_password.html", 
                success="If an account exists with this email, you will receive password reset instructions.")
    
    return render_template("forgot_password.html")


@app.route("/reset-password", methods=["GET", "POST"])
def reset_password():
    # Verify user came from forgot password
    if "reset_email" not in session:
        return redirect("/forgot-password")
    
    if request.method == "POST":
        new_password = request.form.get("new_password", "")
        confirm_password = request.form.get("confirm_password", "")
        
        if not new_password or not confirm_password:
            return render_template("reset_password.html", error="All fields are required")
        
        if new_password != confirm_password:
            return render_template("reset_password.html", error="Passwords do not match")
        
        if len(new_password) < 4:
            return render_template("reset_password.html", error="Password must be at least 4 characters")
        
        # Update password
        user = User.query.filter_by(email=session["reset_email"]).first()
        if user:
            user.password_hash = generate_password_hash(new_password)
            db.session.commit()
            session.pop("reset_email", None)
            return render_template("login.html", success="Password reset successful! Please login with your new password.")
    
    return render_template("reset_password.html")


# ================= EXTERNAL RESOURCES =================

@app.route("/external-resources")
def external_resources():
    if "user" not in session:
        return redirect("/login")
    
    # External learning resources data
    resources = {
        "microsoft": [
            {"title": "Python for Beginners", "url": "https://learn.microsoft.com/en-us/training/python/", "description": "Learn Python from Microsoft"},
            {"title": "Web Development Fundamentals", "url": "https://learn.microsoft.com/en-us/training/web/", "description": "HTML, CSS, JavaScript tutorials"},
            {"title": "Data Science with Python", "url": "https://learn.microsoft.com/en-us/training/data-science/", "description": "Data analysis and machine learning"},
            {"title": "Azure Cloud Fundamentals", "url": "https://learn.microsoft.com/en-us/training/azure/", "description": "Cloud computing with Azure"},
            {"title": "JavaScript Essentials", "url": "https://learn.microsoft.com/en-us/training/javascript/", "description": "Modern JavaScript development"},
        ],
        "w3schools": [
            {"title": "HTML Tutorial", "url": "https://www.w3schools.com/html/", "description": "Learn HTML from basics to advanced"},
            {"title": "CSS Tutorial", "url": "https://www.w3schools.com/css/", "description": "Styling web pages with CSS"},
            {"title": "JavaScript Tutorial", "url": "https://www.w3schools.com/js/", "description": "Interactive web development"},
            {"title": "Python Tutorial", "url": "https://www.w3schools.com/python/", "description": "Python programming language"},
            {"title": "SQL Tutorial", "url": "https://www.w3schools.com/sql/", "description": "Database management"},
        ],
        "youtube": [
            {"title": "Python Full Course", "video_id": "rfscVS0vtbw", "description": "Complete Python tutorial"},
            {"title": "Web Development Bootcamp", "video_id": "QD2EC86J1kk", "description": "Full stack web development"},
            {"title": "JavaScript Crash Course", "video_id": "W6NZfCO5SIk", "description": "Learn JavaScript fast"},
            {"title": "React JS Tutorial", "video_id": "Ke90Tje7VS0", "description": "React.js for beginners"},
            {"title": "Machine Learning A-Z", "video_id": "GwIo3gDZCVQ", "description": "AI and ML concepts"},
        ],
        "infosys": [
            {"title": "Springboard - Python Basics", "url": "https://www.infosys.com/learn/learning-paths.html", "description": "Python fundamentals"},
            {"title": "Springboard - Data Structures", "url": "https://www.infosys.com/learn/learning-paths.html", "description": "DSA concepts"},
            {"title": "Springboard - Web Technologies", "url": "https://www.infosys.com/learn/learning-paths.html", "description": "Modern web development"},
            {"title": "Springboard - Cloud Computing", "url": "https://www.infosys.com/learn/learning-paths.html", "description": "Cloud fundamentals"},
            {"title": "Springboard - AI & ML", "url": "https://www.infosys.com/learn/learning-paths.html", "description": "Artificial Intelligence"},
        ]
    }
    
    return render_template("external_resources.html", resources=resources, user=session["user"])


# ================= COURSE WORKFLOW =================

@app.route("/api/courses")
def api_courses():
    """API to get all courses with enrollment status"""
    if "user" not in session:
        return jsonify({"error": "Not logged in"}), 401
    
    user = User.query.filter_by(username=session["user"]).first()
    if not user:
        return jsonify({"error": "User not found"}), 404
    
    courses = Course.query.all()
    user_enrollments = {e.course_id: e for e in Enrollment.query.filter_by(user_id=user.id).all()}
    
    result = []
    for course in courses:
        enrolled = course.id in user_enrollments
        result.append({
            "id": course.id,
            "title": course.title,
            "description": course.description,
            "instructor": course.instructor,
            "level": course.level,
            "enrolled": enrolled
        })
    
    return jsonify(result)


@app.route("/api/enroll/<int:course_id>", methods=["POST"])
def enroll_course(course_id):
    """Enroll user in a course"""
    if "user" not in session:
        return jsonify({"success": False, "error": "Please login first"}), 401
    
    user = User.query.filter_by(username=session["user"]).first()
    if not user:
        return jsonify({"success": False, "error": "User not found"}), 404
    
    # Check if already enrolled
    existing = Enrollment.query.filter_by(user_id=user.id, course_id=course_id).first()
    if existing:
        return jsonify({"success": True, "message": "Already enrolled"})
    
    # Create enrollment
    enrollment = Enrollment(user_id=user.id, course_id=course_id, progress_percentage=0)
    db.session.add(enrollment)
    db.session.commit()
    
    return jsonify({"success": True, "message": "Enrolled successfully"})


@app.route("/course/<int:course_id>")
def course_detail(course_id):
    """Show course detail with lessons and videos"""
    try:
        if "user" not in session:
            return redirect("/login")
        
        user = User.query.filter_by(username=session["user"]).first()
        if not user:
            return redirect("/login")
        
        course = Course.query.get_or_404(course_id)
        
        # Get enrollment
        enrollment = Enrollment.query.filter_by(user_id=user.id, course_id=course_id).first()
        if not enrollment:
            # If not enrolled, try to auto-enroll (for testing)
            enrollment = Enrollment(user_id=user.id, course_id=course_id, progress_percentage=0)
            db.session.add(enrollment)
            db.session.commit()
        
        # Get lessons with videos
        lessons = Lesson.query.filter_by(course_id=course_id).order_by(Lesson.order).all()
        
        # Get video progress
        completed_videos = {vp.video_id for vp in VideoProgress.query.filter_by(
            user_id=user.id, completed=True).all()}
        
        lessons_data = []
        for lesson in lessons:
            lesson_videos = []
            for video in lesson.videos:
                lesson_videos.append({
                    "id": video.id,
                    "title": video.title,
                    "filename": video.filename,
                    "duration": video.duration,
                    "completed": video.id in completed_videos
                })
            lessons_data.append({
                "id": lesson.id,
                "title": lesson.title,
                "completed": all(v.id in completed_videos for v in lesson.videos),
                "videos": lesson_videos
            })
        
        return render_template("course_detail.html", 
            course=course, 
            lessons=lessons_data,  # Changed from lessons_data to lessons
            enrollment=enrollment,
            user=user)
    except Exception as e:
        print(f"Error in course_detail: {e}")
        return f"Error loading course: {e}", 500


@app.route("/video/<int:video_id>")
def view_video(video_id):
    """View a video"""
    if "user" not in session:
        return redirect("/login")
    
    user = User.query.filter_by(username=session["user"]).first()
    video = Video.query.get_or_404(video_id)
    lesson = Lesson.query.get(video.lesson_id)
    course = Course.query.get(lesson.course_id)
    
    # Check enrollment
    enrollment = Enrollment.query.filter_by(user_id=user.id, course_id=course.id).first()
    if not enrollment:
        return redirect("/courses")
    
    return render_template("video_player.html", 
        video=video, 
        lesson=lesson,
        course=course,
        user=user)


@app.route("/api/video/complete/<int:video_id>", methods=["POST"])
def mark_video_complete(video_id):
    """Mark a video as completed and update progress"""
    if "user" not in session:
        return jsonify({"success": False, "error": "Please login first"}), 401
    
    user = User.query.filter_by(username=session["user"]).first()
    video = Video.query.get_or_404(video_id)
    lesson = Lesson.query.get(video.lesson_id)
    course = Course.query.get(lesson.course_id)
    
    # Check if already marked
    existing = VideoProgress.query.filter_by(user_id=user.id, video_id=video_id).first()
    if not existing:
        vp = VideoProgress(user_id=user.id, video_id=video_id, completed=True)
        db.session.add(vp)
    
    # Update enrollment progress
    enrollment = Enrollment.query.filter_by(user_id=user.id, course_id=course.id).first()
    if enrollment:
        total_videos = Video.query.join(Lesson).filter(Lesson.course_id == course.id).count()
        completed_videos = VideoProgress.query.join(Video).join(Lesson).filter(
            VideoProgress.user_id == user.id,
            VideoProgress.completed == True,
            Lesson.course_id == course.id
        ).count()
        
        enrollment.progress_percentage = int((completed_videos / total_videos) * 100) if total_videos > 0 else 0
        db.session.commit()
    
    return jsonify({"success": True, "progress": enrollment.progress_percentage if enrollment else 0})


@app.route("/assessment/<int:course_id>")
def assessment_page(course_id):
    """Show assessment page for a course"""
    if "user" not in session:
        return redirect("/login")
    
    user = User.query.filter_by(username=session["user"]).first()
    course = Course.query.get_or_404(course_id)
    
    # Check enrollment
    enrollment = Enrollment.query.filter_by(user_id=user.id, course_id=course_id).first()
    if not enrollment:
        return redirect("/courses")
    
    # Get assessment
    assessment = Assessment.query.filter_by(course_id=course_id).first()
    if not assessment:
        return render_template("assessment.html", course=course, assessment=None, user=user, attempts=0)
    
    # Parse assessment questions from JSON
    import json
    try:
        questions = json.loads(assessment.questions)
        assessment.questions = questions  # Add parsed questions to assessment object
    except json.JSONDecodeError:
        assessment.questions = []  # Fallback to empty list if JSON is invalid
    
    # Get previous attempts
    previous_attempts = AssessmentResult.query.filter_by(
        user_id=user.id, 
        course_id=course_id
    ).count()
    
    # Add missing properties to assessment object
    assessment.passing_score = 70  # Default passing score
    assessment.assessment_type = 'quiz'  # Default assessment type
    
    return render_template("assessment.html", 
        course=course, 
        assessment=assessment, 
        user=user, 
        attempts=previous_attempts
    )


@app.route("/api/submit-assessment/<int:course_id>", methods=["POST"])
def submit_assessment(course_id):
    """Submit assessment and generate certificate if passed"""
    if "user" not in session:
        return jsonify({"success": False, "error": "Please login first"}), 401
    
    data = request.json
    answers = data.get("answers", {})
    
    user = User.query.filter_by(username=session["user"]).first()
    course = Course.query.get_or_404(course_id)
    
    # Get assessment questions
    assessment = Assessment.query.filter_by(course_id=course_id).first()
    if not assessment:
        return jsonify({"success": False, "error": "Assessment not found"}), 404
    
    # Calculate score (simple matching - in production, use proper answer key)
    import json
    questions = json.loads(assessment.questions)
    correct = 0
    total = len(questions)
    
    for i, q in enumerate(questions):
        if str(i) in answers and answers[str(i)].lower() == q.get("answer", "").lower():
            correct += 1
    
    score = int((correct / total) * 100) if total > 0 else 0
    passed = score >= 70  # 70% to pass
    
    # Save result
    result = AssessmentResult(
        user_id=user.id,
        course_id=course_id,
        score=score,
        passed=passed
    )
    db.session.add(result)
    db.session.commit()
    
    return jsonify({
        "success": True,
        "score": score,
        "passed": passed,
        "certificate": passed
    })


@app.route("/lesson-notes/<int:lesson_id>")
def lesson_notes(lesson_id):
    """Show study notes for a lesson"""
    if "user" not in session:
        return redirect("/login")
    
    user = User.query.filter_by(username=session["user"]).first()
    lesson = Lesson.query.get_or_404(lesson_id)
    course = Course.query.get(lesson.course_id)
    
    # Check enrollment
    enrollment = Enrollment.query.filter_by(user_id=user.id, course_id=course.id).first()
    if not enrollment:
        return redirect("/courses")
    
    # Generate study notes based on lesson content
    notes_content = f"""
# {lesson.title}

## 📚 Study Notes

### Key Concepts
- This lesson covers essential topics for {course.title}
- Focus on understanding the core principles
- Practice with the provided video materials

### Learning Objectives
- Master the fundamental concepts
- Apply knowledge through practical examples
- Complete all video materials for comprehensive understanding

### Study Tips
1. **Watch videos in order**: Each video builds upon previous content
2. **Take notes**: Pause and write down important points
3. **Practice**: Try implementing concepts yourself
4. **Review**: Re-watch difficult sections

### Additional Resources
- Course videos provide visual explanations
- Use the AI chat for questions
- Refer to external learning materials when needed

### Assessment Preparation
- Review all video content
- Practice key concepts
- Use the chat assistant for clarification

---
*Generated for {user.username} on {lesson.title}*
"""
    
    return render_template("lesson_notes.html", 
        lesson=lesson, 
        course=course,
        notes_content=notes_content,
        user=user)


@app.route("/certificate/<int:course_id>")
def get_certificate(course_id):
    """Generate and download certificate"""
    if "user" not in session:
        return redirect("/login")
    
    user = User.query.filter_by(username=session["user"]).first()
    course = Course.query.get_or_404(course_id)
    
    # Check if passed
    result = AssessmentResult.query.filter_by(
        user_id=user.id, 
        course_id=course_id, 
        passed=True
    ).first()
    
    if not result:
        return "Certificate not available. Please pass the assessment first.", 403
    
    # Generate PDF certificate
    filename = f"certificate_{user.username}_{course_id}.pdf"
    filepath = os.path.join("static", "certificates", filename)
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    
    c = canvas.Canvas(filepath)
    
    # Certificate design
    c.setFont("Helvetica-Bold", 36)
    c.drawString(150, 500, "Certificate of Completion")
    
    c.setFont("Helvetica", 20)
    c.drawString(180, 440, f"This is to certify that")
    
    c.setFont("Helvetica-Bold", 28)
    c.drawString(200, 390, f"{user.username}")
    
    c.setFont("Helvetica", 18)
    c.drawString(150, 340, f"has successfully completed the course")
    
    c.setFont("Helvetica-Bold", 24)
    c.drawString(200, 290, f"{course.title}")
    
    c.setFont("Helvetica", 14)
    c.drawString(200, 240, f"Score: {result.score}%")
    c.drawString(200, 220, f"Date: {result.attempted_at.strftime('%B %d, %Y')}")
    
    c.save()
    
    return f"/static/certificates/{filename}"


# ================= DATA INITIALIZATION =================

def init_sample_data():
    """Initialize sample courses, lessons, videos, and assessments"""
    # Check if data already exists
    if Course.query.first():
        return
    
    # Create courses
    courses_data = [
        {"title": "Python Programming Fundamentals", "description": "Learn Python from scratch. Perfect for beginners.", "instructor": "Dr. Sarah Johnson", "level": "Beginner"},
        {"title": "Web Development with HTML & CSS", "description": "Build beautiful websites from scratch.", "instructor": "Mike Chen", "level": "Beginner"},
        {"title": "JavaScript Essentials", "description": "Master JavaScript for interactive web pages.", "instructor": "Emily Brown", "level": "Intermediate"},
    ]
    
    for cd in courses_data:
        course = Course(**cd)
        db.session.add(course)
    
    db.session.commit()
    
    # Create lessons and videos for each course
    # YouTube video URLs for different courses
    youtube_videos = [
        # Python Programming
        ["https://www.youtube.com/embed/rfscVS0vtbw", "https://www.youtube.com/embed/_uQrJ0TkZlc"],  # Python full course
        # Web Development
        ["https://www.youtube.com/embed/mU6anWqZJjU", "https://www.youtube.com/embed/kUMe1FH4CHE"],  # HTML/CSS course
        # JavaScript
        ["https://www.youtube.com/embed/W6NZfCO5SIk", "https://www.youtube.com/embed/PkZNo7MFNF4"],  # JavaScript course
        # Data Science
        ["https://www.youtube.com/embed/ua-CiDNNjT0", "https://www.youtube.com/embed/8d-LVHL9mbo"],  # Data Science intro
        # Machine Learning
        ["https://www.youtube.com/embed/GwIo3gDZCVQ", "https://www.youtube.com/embed/7EHnA0y14z8"],  # ML course
        # React JS
        ["https://www.youtube.com/embed/Ke90Tje7VS0", "https://www.youtube.com/embed/SqcY0GlETPk"],  # React course
        # SQL Database
        ["https://www.youtube.com/embed/HXV3zeQKqGY", "https://www.youtube.com/embed/FR4QIeZaPeM"],  # SQL course
        # AWS Cloud
        ["https://www.youtube.com/embed/a9__D53Wsus", "https://www.youtube.com/embed/ifMo3lfSFTI"],  # AWS course
        # DevOps
        ["https://www.youtube.com/embed/hGAC1VKnxOk", "https://www.youtube.com/embed/9zReXlc5v0M"],  # DevOps course
        # Mobile App Development
        ["https://www.youtube.com/embed/mF5cqV54c_Y", "https://www.youtube.com/embed/611Fs-3tAaM"],  # Mobile dev course
        # Cybersecurity
        ["https://www.youtube.com/embed/inWWhr5TNVA", "https://www.youtube.com/embed/3kSxQew-i3g"],  # Cybersecurity course
        # Artificial Intelligence
        ["https://www.youtube.com/embed/aircAruvnKk", "https://www.youtube.com/embed/5qWX5QvzO5g"]   # AI course
    ]
    
    course_index = 0
    for course in Course.query.all():
        for i in range(1, 4):  # 3 lessons per course
            lesson = Lesson(
                course_id=course.id,
                title=f"Lesson {i}: {'Introduction' if i==1 else 'Core Concepts' if i==2 else 'Advanced Topics'}",
                order=i
            )
            db.session.add(lesson)
            db.session.commit()
            
            # Add 2 videos per lesson using YouTube URLs
            for j in range(1, 3):
                # Get appropriate YouTube video based on course
                video_url = youtube_videos[course_index % len(youtube_videos)][(i-1) * 2 + (j-1)]
                
                video = Video(
                    lesson_id=lesson.id,
                    title=f"Part {j}: {'Getting Started' if j==1 else 'Deep Dive'}",
                    filename=video_url,  # Store YouTube URL instead of filename
                    duration=600  # 10 minutes average
                )
                db.session.add(video)
        
        course_index += 1
        
        # Add assessment
        questions = [
            {"question": "What is Python?", "options": ["A snake", "A programming language", "A movie", "A fruit"], "answer": "A programming language"},
            {"question": "What is HTML?", "options": ["Programming language", "Markup language", "Database", "Operating system"], "answer": "Markup language"},
            {"question": "What is CSS?", "options": ["Programming language", "Style sheet", "Database", "Server"], "answer": "Style sheet"},
        ]
        
        import json
        assessment = Assessment(
            course_id=course.id,
            title=f"{course.title} - Final Assessment",
            questions=json.dumps(questions)
        )
        db.session.add(assessment)
    
    db.session.commit()
    print("Sample data initialized!")


# ================= EMBEDDED VIDEO PLAYER =================

@app.route("/watch")
def watch_video():
    if "user" not in session:
        return redirect("/login")
    
    video_id = request.args.get("id", "")
    video_type = request.args.get("type", "youtube")  # youtube, microsoft, w3schools
    title = request.args.get("title", "Video")
    
    return render_template("embedded_video.html", 
        video_id=video_id, 
        video_type=video_type,
        title=title,
        user=session["user"])


if __name__=="__main__":

    with app.app_context():
        db.create_all()
        init_sample_data()  # Initialize sample courses

    app.run(debug=True)
