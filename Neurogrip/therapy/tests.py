import shutil
import unittest
from io import StringIO
import tempfile
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from accounts.models import User
from therapy.forms import PlanForm
from therapy.models import Exercise

TMP_MEDIA = tempfile.mkdtemp()


def png_bytes(fmt="PNG"):
    buf = BytesIO()
    Image.new("RGB", (8, 8), "blue").save(buf, fmt)
    return buf.getvalue()


@override_settings(MEDIA_ROOT=TMP_MEDIA)
class ExerciseCreateTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.th = User.objects.create_user("th", password="pw-Test-123", role="therapist")
        cls.pat = User.objects.create_user("pt", password="pw-Test-123", role="patient")

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP_MEDIA, ignore_errors=True)

    def data(self, **extra):
        d = {"name": "Hand Squeeze", "category": "strength", "description": "Squeeze the ball.",
             "difficulty": "easy", "duration_seconds": "30", "target_area": "palm",
             "sets": "3", "target_reps": "10", "is_active": "on"}
        d.update(extra)
        return d

    def test_page_renders_and_is_therapist_only(self):
        self.client.force_login(self.pat)
        self.assertEqual(self.client.get(reverse("exercise_create")).status_code, 403)
        self.client.force_login(self.th)
        r = self.client.get(reverse("exercise_create"))
        self.assertContains(r, "Add Exercise")
        self.assertContains(r, "Click to upload an image")

    def test_create_with_image(self):
        self.client.force_login(self.th)
        img = SimpleUploadedFile("ball.png", png_bytes(), content_type="image/png")
        r = self.client.post(reverse("exercise_create"), self.data(image=img))
        self.assertRedirects(r, reverse("exercise_library"))
        ex = Exercise.objects.get(name="Hand Squeeze")
        self.assertTrue(ex.image.name.startswith("exercises/"))
        self.assertEqual((ex.category, ex.difficulty, ex.duration_seconds, ex.is_active), ("strength", "easy", 30, True))
        self.assertContains(self.client.get(reverse("exercise_library")), ex.image.url)

    def test_category_required_and_bad_image_rejected(self):
        self.client.force_login(self.th)
        r = self.client.post(reverse("exercise_create"), self.data(category=""))
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Exercise.objects.exists())
        bad = SimpleUploadedFile("x.png", b"not an image", content_type="image/png")
        r = self.client.post(reverse("exercise_create"), self.data(image=bad))
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Exercise.objects.exists())
        bmp = SimpleUploadedFile("x.bmp", png_bytes("BMP"), content_type="image/bmp")
        self.assertEqual(self.client.post(reverse("exercise_create"), self.data(image=bmp)).status_code, 200)
        self.assertFalse(Exercise.objects.exists())

    def test_inactive_exercise_not_assignable(self):
        Exercise.objects.create(name="Old", is_active=False)
        Exercise.objects.create(name="New", is_active=True)
        names = [e.name for e in PlanForm().fields["exercises"].queryset]
        self.assertEqual(names, ["New"])


# ------------------------------------------------------------------ RehabFlex model
import pickle  # noqa: E402

from django.core.management import call_command  # noqa: E402

from accounts.models import PatientProfile  # noqa: E402
from therapy import ml  # noqa: E402
from therapy.models import REVIEW_LABEL as REVIEW  # noqa: E402
from therapy.models import ExercisePlan, HandAssessment  # noqa: E402

try:
    ml.get_model()
    MODEL_OK = True
except ml.ModelUnavailable:
    MODEL_OK = False

GOOD = {"flexion": 3, "extension": 3, "thumb_opposition": 3, "abduction": 3, "adduction": 3,
        "movement_control": 3, "active_rom": 70, "pain": 2, "fatigue": 3, "clearance": 1, "contraindication": 0}


class _Evil:
    def __reduce__(self):
        import os
        return (os.system, ("echo pwned",))


class RestrictedLoaderTests(TestCase):
    def test_malicious_pickle_is_blocked(self):
        with tempfile.NamedTemporaryFile(suffix=".pkl", delete=False) as fh:
            pickle.dump(_Evil(), fh)
        with self.assertRaises(ml.ModelUnavailable):
            ml.load_model(fh.name)

    def test_missing_file(self):
        with self.assertRaises(ml.ModelUnavailable):
            ml.load_model("/nonexistent/model.pkl")

    def test_safety_rules_without_model(self):
        self.assertEqual(ml.safety_reasons(GOOD), [])
        self.assertEqual(len(ml.safety_reasons({**GOOD, "contraindication": 1, "clearance": 0, "pain": 9})), 3)


@unittest.skipUnless(MODEL_OK, "RehabFlex model not available")
class RehabFlexTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.th = User.objects.create_user("th", password="pw-Test-123", role="therapist")
        cls.th2 = User.objects.create_user("th2", password="pw-Test-123", role="therapist")
        cls.pu = User.objects.create_user("pt", password="pw-Test-123", role="patient")
        cls.patient = PatientProfile.objects.create(user=cls.pu, therapist=cls.th)

    def test_safety_rules_override_model(self):
        for bad in ({"contraindication": 1}, {"clearance": 0}, {"pain": 9}):
            r = ml.predict({**GOOD, **bad})
            self.assertEqual(r["label"], "Clinician_Review_Required")
            self.assertTrue(r["safety_reasons"])

    def test_prediction_shape(self):
        r = ml.predict(GOOD)
        self.assertAlmostEqual(sum(r["probabilities"].values()), 1.0, places=5)
        self.assertIn(r["label"], r["probabilities"])

    def test_model_matches_demo_csv_reasonably(self):
        rows = ml.read_demo_csv(limit=300)
        raw = ml.raw_predict_many(ml.get_model(), [f for f, _ in rows])
        ok = sum((REVIEW if ml.safety_reasons(f) else r) == y for (f, y), (r, _) in zip(rows, raw))
        self.assertGreater(ok / len(rows), 0.9)

    def test_assessment_view_and_plan_creation(self):
        Exercise.objects.create(name="Finger Flexion & Extension")
        Exercise.objects.create(name="Thumb Opposition")
        url = reverse("patient_detail", args=[self.patient.pk])
        self.client.force_login(self.th)
        self.assertContains(self.client.get(url + "?tab=assessment"), "New hand assessment")
        form = {"form": "assessment", "flexion": 0, "extension": 1, "thumb_opposition": 4, "abduction": 3,
                "adduction": 3, "movement_control": 4, "active_rom": 70, "pain": 2, "fatigue": 3, "clearance": "on"}
        self.assertEqual(self.client.post(url, form).status_code, 302)
        a = HandAssessment.objects.get()
        self.assertTrue(a.suggested_label)
        self.assertAlmostEqual(sum(a.probabilities.values()), 1.0, places=5)
        # a review-required assessment never creates a plan
        review = HandAssessment.objects.create(patient=self.patient, **{**{k: v for k, v in GOOD.items() if k not in ("clearance", "contraindication")}, "pain": 9}, clearance=True,
                                               suggested_label="Clinician_Review_Required", confidence=0.9)
        self.client.post(url, {"form": "plan_from_assessment", "assessment_id": review.pk})
        self.assertFalse(ExercisePlan.objects.exists())
        # a normal suggestion with a matching library exercise does
        a.suggested_label = "Thumb_Opposition"
        a.save()
        self.client.post(url, {"form": "plan_from_assessment", "assessment_id": a.pk, "confirm_clinician_review": "on"})
        plan = ExercisePlan.objects.get()
        self.assertEqual([e.name for e in plan.exercises.all()], ["Thumb Opposition"])

    def test_other_therapist_and_patient_blocked(self):
        url = reverse("patient_detail", args=[self.patient.pk]) + "?tab=assessment"
        self.client.force_login(self.th2)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.pu)
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_evaluate_command(self):
        out = StringIO()
        call_command("evaluate_model", stdout=out)
        self.assertIn("Model + safety rules", out.getvalue())
