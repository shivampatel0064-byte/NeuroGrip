from django import forms

from .models import Appointment, Exercise, ExercisePlan, HandAssessment, Session, TherapistNote


class FinishSessionForm(forms.ModelForm):
    pain_score = forms.IntegerField(min_value=0, max_value=10, label="Pain (0-10)")

    class Meta:
        model = Session
        fields = ["reps_completed", "pain_score", "notes"]
        widgets = {"notes": forms.Textarea(attrs={"rows": 2})}


class PlanForm(forms.ModelForm):
    class Meta:
        model = ExercisePlan
        fields = ["exercises", "start_date", "end_date", "notes"]
        widgets = {
            "exercises": forms.CheckboxSelectMultiple,
            "start_date": forms.DateInput(attrs={"type": "date"}),
            "end_date": forms.DateInput(attrs={"type": "date"}),
            "notes": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["exercises"].queryset = Exercise.objects.filter(is_active=True)

    def clean(self):
        data = super().clean()
        s, e = data.get("start_date"), data.get("end_date")
        if s and e and e < s:
            self.add_error("end_date", "End date must be after start date.")
        return data


class ExerciseForm(forms.ModelForm):
    MAX_IMAGE_BYTES = 5 * 1024 * 1024

    category = forms.ChoiceField(
        choices=[("", "Select a category"), *Exercise.Category.choices],
        widget=forms.Select(attrs={"class": "form-select icon-input"}),
    )
    difficulty = forms.ChoiceField(
        required=False,
        choices=[("", "Select difficulty"), *Exercise.Difficulty.choices],
        widget=forms.Select(attrs={"class": "form-select icon-input"}),
    )
    target_area = forms.ChoiceField(
        required=False,
        choices=[("", "Select target area"), *Exercise.TargetArea.choices],
        widget=forms.Select(attrs={"class": "form-select icon-input"}),
    )
    description = forms.CharField(
        required=False,
        max_length=500,
        widget=forms.Textarea(attrs={
            "class": "form-control", "rows": 5, "maxlength": 500,
            "placeholder": "Describe the exercise, its purpose and key instructions...",
        }),
    )
    duration_seconds = forms.IntegerField(
        required=False, min_value=1, max_value=3600,
        widget=forms.NumberInput(attrs={"class": "form-control icon-input", "placeholder": "e.g. 30"}),
    )

    class Meta:
        model = Exercise
        fields = [
            "name", "category", "description", "difficulty", "duration_seconds",
            "target_area", "sets", "target_reps", "is_active", "image",
        ]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. Hand Squeeze"}),
            "sets": forms.NumberInput(attrs={"class": "form-control", "min": 1}),
            "target_reps": forms.NumberInput(attrs={"class": "form-control", "min": 1}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input", "role": "switch"}),
            "image": forms.FileInput(attrs={"class": "d-none", "accept": "image/png,image/jpeg,image/gif"}),
        }
        labels = {"target_reps": "Reps per set"}

    def clean_image(self):
        img = self.cleaned_data.get("image")
        if img and hasattr(img, "size"):
            if img.size > self.MAX_IMAGE_BYTES:
                raise forms.ValidationError("Image must be 5 MB or smaller.")
            fmt = getattr(getattr(img, "image", None), "format", None)
            if fmt not in ("PNG", "JPEG", "GIF"):
                raise forms.ValidationError("Use a PNG, JPG or GIF image.")
        return img


class AppointmentForm(forms.ModelForm):
    class Meta:
        model = Appointment
        fields = ["scheduled_at", "title", "notes"]
        widgets = {
            "scheduled_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
            "notes": forms.Textarea(attrs={"rows": 2}),
        }


class NoteForm(forms.ModelForm):
    class Meta:
        model = TherapistNote
        fields = ["text"]
        widgets = {"text": forms.Textarea(attrs={"rows": 3, "placeholder": "Write a clinical note…"})}
        labels = {"text": ""}


class AssessmentForm(forms.ModelForm):
    SCORE_FIELDS = ["flexion", "extension", "thumb_opposition", "abduction", "adduction", "movement_control"]
    SYMPTOM_FIELDS = ["active_rom", "pain", "fatigue"]
    SAFETY_FIELDS = ["clearance", "contraindication"]

    class Meta:
        model = HandAssessment
        fields = ["flexion", "extension", "thumb_opposition", "abduction", "adduction", "movement_control",
                  "active_rom", "pain", "fatigue", "clearance", "contraindication", "notes"]
        widgets = {
            **{f: forms.Select(choices=[(i, i) for i in range(5)], attrs={"class": "form-select"})
               for f in ["flexion", "extension", "thumb_opposition", "abduction", "adduction", "movement_control"]},
            "active_rom": forms.NumberInput(attrs={"class": "form-control", "min": 0, "max": 180}),
            "pain": forms.NumberInput(attrs={"class": "form-control", "min": 0, "max": 10}),
            "fatigue": forms.NumberInput(attrs={"class": "form-control", "min": 0, "max": 10}),
            "clearance": forms.CheckboxInput(attrs={"class": "form-check-input", "role": "switch"}),
            "contraindication": forms.CheckboxInput(attrs={"class": "form-check-input", "role": "switch"}),
            "notes": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
        }
