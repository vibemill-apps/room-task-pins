import os
import uuid
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for

try:
    from flask_sqlalchemy import SQLAlchemy
    from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
    from sqlalchemy import Integer, String, Boolean, Text, DateTime
    HAS_SQLALCHEMY = True
except ImportError:
    hasattr  # noqa
    HAS_SQLALCHEMY = False

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev")

# ------------------- DATABASE SETUP (SQLite with SQLAlchemy) -------------------
basedir = os.path.abspath(os.path.dirname(__file__))
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get(
    "DATABASE_URL", f"sqlite:///{os.path.join(basedir, 'tasks.db')}"
)
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)


class Task(db.Model):
    __tablename__ = "tasks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=True, default="")
    due_date: Mapped[str] = mapped_column(String(50), nullable=True, default="")  # ISO date string
    priority: Mapped[str] = mapped_column(String(10), nullable=True, default="medium")  # low, medium, high, urgent
    completed: Mapped[bool] = mapped_column(Boolean, default=False)
    location_hint: Mapped[str] = mapped_column(String(100), nullable=True, default="")  # e.g. "desk", "closet", "fridge"
    mood_emoji: Mapped[str] = mapped_column(String(10), nullable=True, default="😐")  # creative feature
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "due_date": self.due_date,
            "priority": self.priority,
            "completed": self.completed,
            "location_hint": self.location_hint,
            "mood_emoji": self.mood_emoji,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


with app.app_context():
    db.create_all()


# ------------------- CREATIVE FEATURE HELPERS -------------------
MOOD_OPTIONS = [
    ("😊", "Happy"),
    ("😐", "Neutral"),
    ("😰", "Anxious"),
    ("😤", "Frustrated"),
    ("🥱", "Tired"),
    ("🔥", "Motivated"),
]

PRIORITY_ICONS = {
    "low": "🟢",
    "medium": "🟡",
    "high": "🔴",
    "urgent": "⛔",
}

# Default tasks if database is empty (first run seed)
def seed_default_tasks():
    if Task.query.first() is None:
        defaults = [
            Task(
                id=str(uuid.uuid4()),
                title="📚 Finish AR paper on spatial anchors",
                description="Complete the draft for the VisionOS spatial mapping section.",
                due_date="2025-05-10",
                priority="high",
                location_hint="desk",
                mood_emoji="😰",
            ),
            Task(
                id=str(uuid.uuid4()),
                title="👕 Do laundry (virtual reminder at closet)",
                description="Wash the dark load – it's been three days.",
                due_date="2025-04-28",
                priority="medium",
                location_hint="closet",
                mood_emoji="🥱",
            ),
            Task(
                id=str(uuid.uuid4()),
                title="🧹 Take out recycling (bin by kitchen)",
                description="Cans and cardboard.",
                due_date="2025-04-27",
                priority="low",
                location_hint="kitchen",
                mood_emoji="😐",
            ),
            Task(
                id=str(uuid.uuid4()),
                title="💻 Week 5 project checkpoint",
                description="Submit progress report for spatial task list prototype.",
                due_date="2025-05-02",
                priority="urgent",
                location_hint="desk",
                mood_emoji="🔥",
            ),
        ]
        for task in defaults:
            db.session.add(task)
        db.session.commit()


with app.app_context():
    seed_default_tasks()


# ------------------- ROUTES -------------------

@app.route("/")
def index():
    sort_by = request.args.get("sort", "created")
    filter_location = request.args.get("location", "")
    filter_priority = request.args.get("priority", "")

    query = Task.query

    if filter_location:
        query = query.filter(Task.location_hint.ilike(f"%{filter_location}%"))
    if filter_priority:
        query = query.filter(Task.priority == filter_priority)

    if sort_by == "due_date":
        query = query.order_by(Task.due_date.asc().nullslast())
    elif sort_by == "priority":
        query = query.order_by(
            db.case(
                (Task.priority == "urgent", 0),
                (Task.priority == "high", 1),
                (Task.priority == "medium", 2),
                (Task.priority == "low", 3),
                else_=4,
            )
        )
    elif sort_by == "location":
        query = query.order_by(Task.location_hint.asc().nullslast())
    else:
        query = query.order_by(Task.created_at.desc())

    tasks = query.all()
    locations = db.session.query(Task.location_hint).distinct().all()
    location_list = sorted(set([l[0] for l in locations if l[0]]))

    return render_template(
        "index.html",
        tasks=tasks,
        priority_icons=PRIORITY_ICONS,
        mood_options=MOOD_OPTIONS,
        current_sort=sort_by,
        current_location=filter_location,
        current_priority=filter_priority,
        location_list=location_list,
    )


@app.route("/add", methods=["POST"])
def add_task():
    title = request.form.get("title", "").strip()
    if not title:
        return redirect(url_for("index"))
    description = request.form.get("description", "").strip()
    due_date = request.form.get("due_date", "").strip()
    priority = request.form.get("priority", "medium")
    location_hint = request.form.get("location_hint", "").strip()
    mood_emoji = request.form.get("mood_emoji", "😐")

    task = Task(
        id=str(uuid.uuid4()),
        title=title,
        description=description,
        due_date=due_date if due_date else None,
        priority=priority,
        location_hint=location_hint,
        mood_emoji=mood_emoji,
    )
    db.session.add(task)
    db.session.commit()
    return redirect(url_for("index"))


@app.route("/edit/<task_id>", methods=["GET", "POST"])
def edit_task(task_id):
    task = db.session.get(Task, task_id)
    if not task:
        return redirect(url_for("index"))

    if request.method == "POST":
        task.title = request.form.get("title", task.title).strip()
        task.description = request.form.get("description", "").strip()
        task.due_date = request.form.get("due_date", "").strip() or None
        task.priority = request.form.get("priority", task.priority)
        task.location_hint = request.form.get("location_hint", "").strip()
        task.mood_emoji = request.form.get("mood_emoji", task.mood_emoji)
        db.session.commit()
        return redirect(url_for("index"))

    return render_template(
        "edit.html",
        task=task,
        mood_options=MOOD_OPTIONS,
    )


@app.route("/toggle/<task_id>", methods=["POST"])
def toggle_task(task_id):
    task = db.session.get(Task, task_id)
    if task:
        task.completed = not task.completed
        db.session.commit()
    return redirect(url_for("index"))


@app.route("/delete/<task_id>", methods=["POST"])
def delete_task(task_id):
    task = db.session.get(Task, task_id)
    if task:
        db.session.delete(task)
        db.session.commit()
    return redirect(url_for("index"))


# ------------------- ENTRY POINT -------------------
if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)
# tweak
