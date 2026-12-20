from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Avg, Max
from django.utils import timezone

from accounts.models import PatientProfile, User

REVIEW_LABEL = "Clinician_Review_Required"


class Exercise(models.Model):
    class Category(models.TextChoices):
        ROM = "range_of_motion", "Range of motion"
        STRENGTH = "strength", "Strength"
        DEXTERITY = "dexterity", "Dexterity"
        COORDINATION = "coordination", "Coordination"
        ENDURANCE = "endurance", "Endurance"

    class Difficulty(models.TextChoices):
        EASY = "easy", "Easy"
        MEDIUM = "medium", "Medium"
        HARD = "hard", "Hard"

    class TargetArea(models.TextChoices):
        FINGERS = "fingers", "Fingers"
        THUMB = "thumb", "Thumb"
        WRIST = "wrist", "Wrist"
        PALM = "palm", "Palm / grip"
        WHOLE = "whole_hand", "Whole hand"

    name = models.CharField(max_length=100, unique=True)
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.ROM)
    description = models.TextField(blank=True, max_length=500)
    difficulty = models.CharField(max_length=10, choices=Difficulty.choices, blank=True)
    duration_seconds = models.PositiveIntegerField(null=True, blank=True)
    target_area = models.CharField(max_length=15, choices=TargetArea.choices, blank=True)
    is_active = models.BooleanField(default=True, help_text="Available for assignment")
    image = models.ImageField(upload_to="exercises/", blank=True)
    sets = models.PositiveIntegerField(default=3)
    target_reps = models.PositiveIntegerField(default=10)
    target_angle_deg = models.FloatField(null=True, blank=True, help_text="Target finger flexion angle")
    target_force_n = models.FloatField(null=True, blank=True, help_text="Target grip force (N)")

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class ExercisePlan(models.Model):
    patient = models.ForeignKey(PatientProfile, on_delete=models.CASCADE, related_name="plans")
    therapist = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="created_plans")
    exercises = models.ManyToManyField(Exercise, related_name="plans")
    start_date = models.DateField(default=timezone.localdate)
    end_date = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Plan for {self.patient.user.display_name} from {self.start_date}"


class Session(models.Model):
    patient = models.ForeignKey(PatientProfile, on_delete=models.CASCADE, related_name="sessions")
    plan = models.ForeignKey(ExercisePlan, null=True, blank=True, on_delete=models.SET_NULL, related_name="sessions")
    exercise = models.ForeignKey(Exercise, null=True, on_delete=models.SET_NULL, related_name="sessions")
    started_at = models.DateTimeField(default=timezone.now)
    ended_at = models.DateTimeField(null=True, blank=True)
    completed = models.BooleanField(default=False)
    reps_completed = models.PositiveIntegerField(default=0)
    pain_score = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MaxValueValidator(10)], help_text="0 = no pain, 10 = worst"
    )
    notes = models.TextField(blank=True)
    # per-session summaries (so charts don't need to scan raw readings)
    max_angle = models.FloatField(null=True, blank=True)
    avg_force = models.FloatField(null=True, blank=True)
    avg_emg = models.FloatField(null=True, blank=True)

    class Meta:
        ordering = ["-started_at"]

    def __str__(self):
        return f"{self.patient.user.display_name} - {self.exercise} - {self.started_at:%Y-%m-%d %H:%M}"

    @property
    def duration_minutes(self):
        if self.ended_at:
            return max(1, round((self.ended_at - self.started_at).total_seconds() / 60))
        return None

    def finish(self):
        """Close the session and compute summaries from raw glove readings (if any)."""
        self.ended_at = timezone.now()
        self.completed = True
        agg = self.readings.aggregate(
            max_angle=Max("finger_angle"), avg_force=Avg("grip_force"), avg_emg=Avg("emg")
        )
        if agg["max_angle"] is not None:
            self.max_angle = agg["max_angle"]
        if agg["avg_force"] is not None:
            self.avg_force = agg["avg_force"]
        if agg["avg_emg"] is not None:
            self.avg_emg = agg["avg_emg"]
        self.save()


class SessionReport(models.Model):
    """Structured Ollama analysis saved against one completed therapy session."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        GENERATED = "generated", "Generated"
        FAILED = "failed", "Failed"

    session = models.OneToOneField(
        Session, on_delete=models.CASCADE, related_name="ai_report"
    )
    report_data = models.JSONField(default=dict, blank=True)
    report_text = models.TextField(blank=True)
    status = models.CharField(
        max_length=12, choices=Status.choices, default=Status.PENDING
    )
    model_name = models.CharField(max_length=100, default="llama3.2:3b")
    error_message = models.TextField(blank=True)
    generated_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"AI Report - Session {self.session_id}"


class Appointment(models.Model):
    class Status(models.TextChoices):
        SCHEDULED = "scheduled", "Scheduled"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    patient = models.ForeignKey(PatientProfile, on_delete=models.CASCADE, related_name="appointments")
    therapist = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="appointments")
    scheduled_at = models.DateTimeField()
    title = models.CharField(max_length=120, default="Follow-up")
    notes = models.TextField(blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.SCHEDULED)

    class Meta:
        ordering = ["scheduled_at"]

    def __str__(self):
        return f"{self.title} - {self.patient.user.display_name} - {self.scheduled_at:%Y-%m-%d %H:%M}"


class TherapistNote(models.Model):
    patient = models.ForeignKey(PatientProfile, on_delete=models.CASCADE, related_name="notes")
    author = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


def _score(label):
    return models.PositiveSmallIntegerField(
        label, validators=[MinValueValidator(0), MaxValueValidator(4)], help_text="0-4"
    )


class HandAssessment(models.Model):
    """A therapist's hand assessment; the RehabFlex model turns it into an exercise-category suggestion."""

    patient = models.ForeignKey(PatientProfile, on_delete=models.CASCADE, related_name="assessments")
    assessed_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    flexion = _score("Flexion")
    extension = _score("Extension")
    thumb_opposition = _score("Thumb opposition")
    abduction = _score("Abduction")
    adduction = _score("Adduction")
    movement_control = _score("Movement control")
    active_rom = models.PositiveSmallIntegerField(
        "Active ROM (degrees)", validators=[MaxValueValidator(180)], help_text="Active range of motion"
    )
    pain = models.PositiveSmallIntegerField("Pain (0-10)", validators=[MaxValueValidator(10)])
    fatigue = models.PositiveSmallIntegerField("Fatigue (0-10)", validators=[MaxValueValidator(10)])
    clearance = models.BooleanField("Clinician clearance given", default=True)
    contraindication = models.BooleanField("Contraindication present", default=False)
    notes = models.TextField(blank=True)

    # model output (blank if the model was unavailable)
    suggested_label = models.CharField(max_length=60, blank=True)
    confidence = models.FloatField(null=True, blank=True)
    probabilities = models.JSONField(default=dict, blank=True)
    safety_reasons = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def features(self):
        return {
            "flexion": self.flexion, "extension": self.extension,
            "thumb_opposition": self.thumb_opposition, "abduction": self.abduction,
            "adduction": self.adduction, "movement_control": self.movement_control,
            "active_rom": self.active_rom, "pain": self.pain, "fatigue": self.fatigue,
            "clearance": int(self.clearance), "contraindication": int(self.contraindication),
        }

    @property
    def requires_review(self):
        return self.suggested_label == REVIEW_LABEL

    @property
    def suggestion_display(self):
        if self.requires_review:
            return "Clinician review required"
        return self.suggested_label.replace("_", " ")

    @property
    def confidence_pct(self):
        return round((self.confidence or 0) * 100)

    @property
    def prob_rows(self):
        rows = [{"label": k.replace("_", " "), "pct": round(v * 100)} for k, v in self.probabilities.items()]
        return sorted(rows, key=lambda r: -r["pct"])

    def __str__(self):
        return f"Assessment of {self.patient} on {self.created_at:%Y-%m-%d}"
