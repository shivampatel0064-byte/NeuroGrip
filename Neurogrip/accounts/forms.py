from django import forms
from django.contrib.auth.password_validation import validate_password

from .activity import log
from .models import PatientProfile, TherapistProfile, User


class UserCreateForm(forms.ModelForm):
    password = forms.CharField(widget=forms.PasswordInput)

    class Meta:
        model = User
        fields = ["username", "first_name", "last_name", "email", "role"]

    def clean_password(self):
        pw = self.cleaned_data["password"]
        validate_password(pw)
        return pw

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password"])
        if user.role == User.Role.ADMIN:
            user.is_staff = True
            user.is_superuser = True
        user.save()
        if user.role == User.Role.PATIENT:
            PatientProfile.objects.get_or_create(user=user)
            log(f"New patient registered: {user.display_name}", user, "bi-person-plus")
        elif user.role == User.Role.THERAPIST:
            TherapistProfile.objects.get_or_create(user=user)
            log(f"Therapist added: {user.display_name}", user, "bi-person-badge")
        return user


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["first_name", "last_name", "email"]
