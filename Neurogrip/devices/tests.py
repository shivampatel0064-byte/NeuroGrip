import json

from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import PatientProfile, User
from therapy.models import Exercise, ExercisePlan, Session
from devices.command_manager import CommandManager
from unittest.mock import patch


class HardwareIntegrationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.therapist = User.objects.create_user("therapist", password="pw-Test-123", role="therapist")
        cls.patient = User.objects.create_user("patient", password="pw-Test-123", role="patient")

    @override_settings(ESP32_BASE_URL="")
    def test_console_and_status_work_without_hardware(self):
        self.client.force_login(self.therapist)
        self.assertEqual(self.client.get(reverse("hardware_console")).status_code, 200)
        response = self.client.get(reverse("api_hardware_status"))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["configured"])

    @override_settings(ESP32_BASE_URL="")
    def test_servo_returns_clear_unavailable_response(self):
        self.client.force_login(self.therapist)
        response = self.client.post(
            reverse("api_servo_command"),
            json.dumps({"servo_id": 1, "angle": 90, "speed": 30}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 503)
        self.assertIn("not configured", response.json()["error"])

    def test_patient_cannot_access_hardware_controls(self):
        self.client.force_login(self.patient)
        self.assertEqual(self.client.get(reverse("hardware_console")).status_code, 403)
        self.assertEqual(self.client.get(reverse("api_hardware_status")).status_code, 403)


    def test_patient_cannot_call_mirror_assist(self):
        self.client.force_login(self.patient)
        response = self.client.post(
            reverse("api_mirror_assist"),
            json.dumps({"enabled": True, "session_id": 1, "bends": {}}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 403)

    def test_therapist_mirror_assist_is_session_independent_and_uses_manager(self):
        self.client.force_login(self.therapist)
        payload = {
            "enabled": True,
            "speed": 30,
            "bends": {"Thumb": 20, "Index": 30, "Middle": 40, "Ring": 50, "Little": 60},
        }
        with patch("devices.views.command_manager.send_mirror_bends", return_value={"status": "sent", "sent": True}) as send:
            response = self.client.post(reverse("api_mirror_assist"), json.dumps(payload), content_type="application/json")
        self.assertEqual(response.status_code, 200)
        send.assert_called_once_with(payload["bends"], speed=30)

    def test_mirror_page_does_not_require_an_active_session(self):
        self.client.force_login(self.therapist)
        response = self.client.get(reverse("hand_mirror"))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'id="mirror-session"')

    def test_assigned_patient_session_step_routes_through_manager(self):
        therapist_profile_user = self.therapist
        patient_profile = PatientProfile.objects.create(user=self.patient, therapist=therapist_profile_user)
        exercise = Exercise.objects.create(name="Approved finger movement")
        plan = ExercisePlan.objects.create(patient=patient_profile, therapist=therapist_profile_user)
        plan.exercises.add(exercise)
        session = Session.objects.create(patient=patient_profile, plan=plan, exercise=exercise)
        self.client.force_login(self.patient)
        with patch("devices.views.command_manager.send_batch", return_value={"status": "completed", "commands": []}) as send:
            response = self.client.post(
                reverse("api_session_exercise_step", args=[session.pk]),
                json.dumps({"step": "open", "speed": 80}),
                content_type="application/json",
            )
        self.assertEqual(response.status_code, 200)
        commands = send.call_args.args[0]
        self.assertEqual(len(commands), 5)
        self.assertEqual({item["angle"] for item in commands}, {82})

    def test_unassigned_session_cannot_move_servos(self):
        patient_profile = PatientProfile.objects.create(user=self.patient, therapist=self.therapist)
        exercise = Exercise.objects.create(name="Unassigned movement")
        session = Session.objects.create(patient=patient_profile, exercise=exercise)
        self.client.force_login(self.patient)
        response = self.client.post(
            reverse("api_session_exercise_step", args=[session.pk]),
            json.dumps({"step": "close"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 403)



class CommandManagerValidationTests(TestCase):
    def setUp(self):
        self.manager = CommandManager()

    def test_servo_validation_accepts_prototype_range_0_to_180(self):
        self.assertEqual(self.manager._validate(1, 0, 30), (1, 0, 30))
        self.assertEqual(self.manager._validate(1, 180, 30), (1, 180, 30))
        with self.assertRaises(ValueError):
            self.manager._validate(1, 181, 30)
        with self.assertRaises(ValueError):
            self.manager._validate(6, 90, 30)

    def test_batch_rejects_duplicate_servo_ids(self):
        with self.assertRaises(ValueError):
            self.manager.send_batch([
                {"servo_id": 1, "angle": 90, "speed": 30},
                {"servo_id": 1, "angle": 95, "speed": 30},
            ])

    def test_mirror_mapping_stays_inside_calibrated_range(self):
        with patch.object(self.manager, "send_batch", return_value={"commands": []}) as send:
            result = self.manager.send_mirror_bends(
                {"Thumb": 180, "Index": 0, "Middle": 90, "Ring": 45, "Little": 135},
                min_interval=0,
                smoothing=0.35,
            )
        self.assertEqual(result["status"], "sent")
        commands = send.call_args.args[0]
        self.assertEqual(len(commands), 5)
        self.assertTrue(all(0 <= item["angle"] <= 180 for item in commands))
        self.assertEqual(commands[0]["angle"], 122)  # 35% smoothing from 90 toward 180

    def test_full_batch_uses_one_atomic_firmware_endpoint(self):
        commands = [
            {"servo_id": servo_id, "angle": 90 + servo_id, "speed": 30}
            for servo_id in range(1, 6)
        ]
        with patch.object(self.manager, "_assert_not_stopped"), \
             patch.object(self.manager, "_request", return_value={"status": "batch_accepted"}) as request, \
             patch.object(self.manager, "_wait_until_idle", return_value={"completion_verified": True}):
            result = self.manager.send_batch(commands)
        self.assertTrue(result["coordinated"])
        self.assertEqual(request.call_count, 1)
        self.assertIn("/batch?", request.call_args.args[0])
