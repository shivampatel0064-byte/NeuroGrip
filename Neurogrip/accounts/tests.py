import json

from django.test import TestCase
from django.urls import reverse

from accounts.models import PatientProfile, User
from devices.models import Device
from therapy.models import Exercise, Session


class RoleAccessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser("adm", password="pw-Admin-123")
        cls.th1 = User.objects.create_user("th1", password="pw-Test-123", role="therapist")
        cls.th2 = User.objects.create_user("th2", password="pw-Test-123", role="therapist")
        cls.p1u = User.objects.create_user("p1", password="pw-Test-123", role="patient")
        cls.p2u = User.objects.create_user("p2", password="pw-Test-123", role="patient")
        cls.p1 = PatientProfile.objects.create(user=cls.p1u, therapist=cls.th1)
        cls.p2 = PatientProfile.objects.create(user=cls.p2u, therapist=cls.th2)
        cls.ex = Exercise.objects.create(name="Grip")

    def test_login_redirects_by_role(self):
        for user, target in [(self.p1u, "patient_dashboard"), (self.th1, "therapist_dashboard"), (self.admin, "admin_dashboard")]:
            self.client.force_login(user)
            self.assertRedirects(self.client.get(reverse("role_redirect")), reverse(target))

    def test_patient_cannot_open_other_dashboards(self):
        self.client.force_login(self.p1u)
        self.assertEqual(self.client.get(reverse("therapist_dashboard")).status_code, 403)
        self.assertEqual(self.client.get(reverse("admin_dashboard")).status_code, 403)

    def test_therapist_only_sees_own_patients(self):
        self.client.force_login(self.th1)
        self.assertEqual(self.client.get(reverse("patient_detail", args=[self.p1.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("patient_detail", args=[self.p2.pk])).status_code, 404)

    def test_patient_cannot_open_other_patients_session(self):
        s = Session.objects.create(patient=self.p2, exercise=self.ex)
        self.client.force_login(self.p1u)
        self.assertEqual(self.client.get(reverse("session_detail", args=[s.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("api_session_readings", args=[s.pk])).status_code, 403)

    def test_all_dashboards_render(self):
        self.client.force_login(self.p1u)
        self.assertEqual(self.client.get(reverse("patient_dashboard")).status_code, 200)
        for name in ["patient_exercises", "patient_progress", "patient_appointments", "profile"]:
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        for qs in ["?tab=all", "?tab=completed"]:
            self.assertEqual(self.client.get(reverse("patient_exercises") + qs).status_code, 200)
        self.client.force_login(self.th1)
        for name in ["therapist_dashboard", "therapist_patients", "therapist_plans", "exercise_library",
                     "therapist_sessions", "therapist_reports", "profile"]:
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        for tab in ["overview", "plan", "progress", "notes"]:
            r = self.client.get(reverse("patient_detail", args=[self.p1.pk]) + f"?tab={tab}")
            self.assertEqual(r.status_code, 200, tab)
        self.client.force_login(self.admin)
        for name in ["admin_dashboard", "admin_users", "admin_user_create", "admin_devices", "admin_patients",
                     "admin_therapists", "admin_reports", "admin_settings", "profile"]:
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        for role in ["patient", "therapist", "admin"]:
            self.assertEqual(self.client.get(reverse("admin_users") + f"?role={role}").status_code, 200)

    def test_full_session_flow_and_ingestion(self):
        dev = Device.objects.create(serial_number="G1", patient=self.p1)
        self.client.force_login(self.p1u)
        r = self.client.post(reverse("start_session", args=[self.ex.pk]))
        s = Session.objects.get(patient=self.p1)
        self.assertRedirects(r, reverse("session_detail", args=[s.pk]))
        body = {"session_id": s.pk, "readings": [
            {"timestamp": "2026-01-01T10:00:00Z", "finger_angle": 40, "grip_force": 10, "emg": 0.3},
            {"timestamp": "2026-01-01T10:00:01Z", "finger_angle": 60, "grip_force": 14, "emg": 0.5}]}
        bad = self.client.post(reverse("api_readings"), json.dumps(body), content_type="application/json", HTTP_X_API_KEY="nope")
        self.assertEqual(bad.status_code, 401)
        ok = self.client.post(reverse("api_readings"), json.dumps(body), content_type="application/json", HTTP_X_API_KEY=dev.api_key)
        self.assertEqual(ok.json()["saved"], 2)
        self.client.post(reverse("session_detail", args=[s.pk]), {"reps_completed": 10, "pain_score": 3, "notes": ""})
        s.refresh_from_db()
        self.assertTrue(s.completed)
        self.assertEqual(s.max_angle, 60)
        self.assertEqual(s.avg_force, 12)

    def test_admin_creates_users_and_assigns(self):
        self.client.force_login(self.admin)
        self.client.post(reverse("admin_user_create"), {
            "username": "newpat", "first_name": "N", "last_name": "P", "email": "", "role": "patient", "password": "Str0ng-pass-99"})
        prof = PatientProfile.objects.get(user__username="newpat")
        self.client.post(reverse("admin_assign_patient", args=[prof.pk]), {"therapist": self.th1.pk})
        prof.refresh_from_db()
        self.assertEqual(prof.therapist, self.th1)

    def test_therapist_schedules_appointment_and_adds_note_and_plan(self):
        self.client.force_login(self.th1)
        url = reverse("patient_detail", args=[self.p1.pk])
        self.client.post(url, {"form": "appointment", "scheduled_at": "2030-01-05T10:30", "title": "Review"})
        self.client.post(url, {"form": "note", "text": "Doing well"})
        r = self.client.post(url, {"form": "plan", "exercises": [self.ex.pk], "start_date": "2026-01-01", "end_date": ""})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.p1.appointments.count(), 1)
        self.assertEqual(self.p1.notes.count(), 1)
        self.assertEqual(self.p1.plans.count(), 1)
        # other therapist cannot post to this patient
        self.client.force_login(self.th2)
        self.assertEqual(self.client.post(url, {"form": "note", "text": "x"}).status_code, 404)
        # patient sees the appointment
        self.client.force_login(self.p1u)
        self.assertContains(self.client.get(reverse("patient_appointments")), "Review")

    def test_report_csv_and_user_toggle(self):
        self.client.force_login(self.th1)
        r = self.client.get(reverse("therapist_reports") + "?download=1&days=30")
        self.assertEqual(r["Content-Type"], "text/csv")
        self.client.force_login(self.admin)
        self.client.post(reverse("admin_user_toggle", args=[self.p1u.pk]))
        self.p1u.refresh_from_db()
        self.assertFalse(self.p1u.is_active)
        self.client.post(reverse("admin_user_toggle", args=[self.admin.pk]))
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)  # cannot deactivate yourself

    def test_device_registration_logs_activity_and_battery(self):
        self.client.force_login(self.admin)
        self.client.post(reverse("admin_devices"), {"serial_number": "D900", "patient": self.p1.pk, "firmware_version": "1", "status": "active"})
        dev = Device.objects.get(serial_number="D900")
        s = Session.objects.create(patient=self.p1, exercise=self.ex)
        body = {"session_id": s.pk, "battery": 55, "readings": [{"finger_angle": 10}]}
        self.client.post(reverse("api_readings"), json.dumps(body), content_type="application/json", HTTP_X_API_KEY=dev.api_key)
        dev.refresh_from_db()
        self.assertEqual(dev.battery_level, 55)
        self.assertTrue(dev.is_online)

    def test_profile_view_and_edit(self):
        self.client.force_login(self.p1u)
        self.assertContains(self.client.get(reverse("profile")), "Account information")
        self.assertContains(self.client.get(reverse("profile") + "?edit=1"), "Save changes")
        self.client.post(reverse("profile"), {"first_name": "Asha", "last_name": "K", "email": "a@x.com"})
        self.p1u.refresh_from_db()
        self.assertEqual((self.p1u.first_name, self.p1u.email), ("Asha", "a@x.com"))
