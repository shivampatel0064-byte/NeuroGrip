"""Create demo users, exercises, plans, 8 weeks of sessions, devices, appointments and notes."""
import random
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.activity import log
from accounts.models import ActivityLog, PatientProfile, TherapistProfile, User
from devices.models import Device
from therapy.models import Appointment, Exercise, ExercisePlan, Session, TherapistNote

PASSWORD = "demo12345"

PATIENTS = [
    # username, first, last, hand, diagnosis, sessions-per-week (adherence), device, battery, online
    ("patient1", "Priya", "Sharma", "right", "Post-op (Day 12)", 0.85, "D473", 85, True),
    ("patient2", "Rahul", "Verma", "left", "Wrist injury (Day 5)", 0.6, "D482", 76, True),
    ("patient3", "Ananya", "Rao", "right", "Neurological (Day 8)", 0.45, "D501", 92, True),
    ("patient4", "Vikram", "Patel", "right", "Stroke", 0.3, "D516", 38, False),
    ("patient5", "Sneha", "Iyer", "left", "Spinal cord injury", 0.7, "D530", 67, True),
]


class Command(BaseCommand):
    help = "Seed demo data (run on a fresh database)."

    def handle(self, *args, **opts):
        if User.objects.filter(username="therapist1").exists():
            self.stdout.write("Demo data already present - skipping.")
            return
        rnd = random.Random(7)
        now = timezone.now()

        admin = User.objects.create_user(
            "admin1", email="admin@example.com", password=PASSWORD, first_name="Admin",
            role="admin", is_staff=True, is_superuser=True,
        )
        th = User.objects.create_user(
            "therapist1", email="meera@example.com", password=PASSWORD,
            first_name="Meera", last_name="Singh", role="therapist",
        )
        TherapistProfile.objects.create(user=th, specialization="Neuro rehabilitation", license_number="MH-2041")

        exercises = [
            Exercise.objects.create(
                name=n, sets=3, target_reps=10, description=d, category=c, difficulty=df, target_area=ta, duration_seconds=dur
            )
            for n, d, c, df, ta, dur in [
                ("Finger Flexion & Extension", "Slowly close and open all fingers.", "range_of_motion", "easy", "fingers", 30),
                ("Thumb Opposition", "Touch the thumb to each fingertip in turn.", "dexterity", "medium", "thumb", 45),
                ("Grip Strength", "Squeeze and hold for 3 seconds.", "strength", "medium", "palm", 30),
                ("Wrist Rotation", "Rotate the wrist through its full range.", "range_of_motion", "easy", "wrist", 40),
                ("Finger Abduction & Adduction", "Spread the fingers apart, then bring them together.", "range_of_motion", "easy", "fingers", 30),
                ("Gentle Hand Control Practice", "Slow, light open-and-close movements with focus on control.", "coordination", "easy", "whole_hand", 60),
            ]
        ]

        patients = []
        for uname, first, last, hand, dx, rate, serial, batt, online in PATIENTS:
            u = User.objects.create_user(
                uname, email=f"{first.lower()}@example.com", password=PASSWORD,
                first_name=first, last_name=last, role="patient",
            )
            p = PatientProfile.objects.create(user=u, therapist=th, affected_hand=hand, diagnosis=dx)
            patients.append(p)
            plan = ExercisePlan.objects.create(
                patient=p, therapist=th, start_date=(now - timedelta(days=56)).date(),
                end_date=(now + timedelta(days=28)).date(), notes="Daily. Stop if pain is above 6.",
            )
            plan.exercises.set(exercises)
            for d in range(56, 0, -1):
                if rnd.random() > rate:
                    continue  # a missed day
                progress = (56 - d) / 56
                for ex in exercises:
                    if rnd.random() < 0.15:
                        continue
                    start = now - timedelta(days=d, hours=rnd.randint(0, 5), minutes=rnd.randint(0, 50))
                    Session.objects.create(
                        patient=p, plan=plan, exercise=ex, started_at=start,
                        ended_at=start + timedelta(minutes=rnd.randint(6, 12)), completed=True,
                        reps_completed=10, pain_score=rnd.randint(1, 5),
                        max_angle=round(38 + progress * 34 + rnd.uniform(-3, 3), 1),
                        avg_force=round(7 + progress * 8 + rnd.uniform(-1, 1), 1),
                        avg_emg=round(0.2 + progress * 0.25 + rnd.uniform(-0.03, 0.03), 2),
                    )
            Device.objects.create(
                serial_number=serial, patient=p, firmware_version="0.1.0", battery_level=batt,
                last_seen=now - timedelta(minutes=rnd.randint(1, 8)) if online else now - timedelta(hours=2),
            )
            if p.diagnosis:
                TherapistNote.objects.create(patient=p, author=th, text=f"Initial assessment: {dx}. Good motivation, starting gentle range-of-motion work.")

        # demo hand assessments from the synthetic CSV, run through the RehabFlex model
        from therapy import ml
        from therapy.models import HandAssessment

        try:
            for p, (feats, _label) in zip(patients, ml.read_demo_csv(limit=len(patients), start=1)):
                a = HandAssessment(patient=p, assessed_by=th, clearance=bool(feats["clearance"]),
                                   contraindication=bool(feats["contraindication"]),
                                   **{k: int(v) for k, v in feats.items() if k not in ("clearance", "contraindication")})
                r = ml.predict(a.features())
                a.suggested_label, a.confidence = r["label"], r["confidence"]
                a.probabilities, a.safety_reasons = r["probabilities"], r["safety_reasons"]
                a.save()
        except (ml.ModelUnavailable, OSError) as exc:
            self.stdout.write(self.style.WARNING(f"Skipped demo assessments: {exc}"))

        for i, p in enumerate(patients[:4]):
            Appointment.objects.create(
                patient=p, therapist=th, title=["Follow-up", "Exercise review", "New assessment", "Follow-up"][i],
                scheduled_at=(now + timedelta(days=0 if i < 3 else 1)).replace(hour=[10, 11, 14, 16][i], minute=[0, 30, 0, 30][i]),
            )

        ActivityLog.objects.all().delete()
        for msg, icon in [
            ("Backup completed", "bi-cloud-check"),
            ("Report generated: Monthly report", "bi-file-earmark-text"),
            ("Device connected: D530", "bi-cpu"),
            ("Therapist added: Meera Singh", "bi-person-badge"),
            ("New patient registered: Priya Sharma", "bi-person-plus"),
        ]:
            log(msg, admin, icon)

        self.stdout.write(self.style.SUCCESS("Demo data ready."))
        self.stdout.write(f"  admin1 / therapist1 / patient1..patient5   password: {PASSWORD}")
        d = Device.objects.get(serial_number="D473")
        self.stdout.write(f"  Glove D473 (patient1) API key: {d.api_key}")
