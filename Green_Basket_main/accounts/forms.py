from django import forms
from django.contrib.auth.forms import SetPasswordForm, UserCreationForm
from django.contrib.auth.models import User


class PasswordResetRequestForm(forms.Form):
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={
            "class": "form-control",
            "autocomplete": "email",
            "autofocus": True,
            "placeholder": "Email address",
        })
    )


class PasswordResetOTPForm(forms.Form):
    otp = forms.RegexField(
        regex=r"^\d{6}$",
        max_length=6,
        min_length=6,
        error_messages={"invalid": "Enter the 6-digit code from your email."},
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "autocomplete": "one-time-code",
            "inputmode": "numeric",
            "placeholder": "6-digit code",
        }),
    )


class PasswordResetConfirmForm(SetPasswordForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"


class RegistrationForm(UserCreationForm):
    # Explicitly require email
    email = forms.EmailField(required=True)

    class Meta(UserCreationForm.Meta):
        model = User
        # Merge your custom fields into UserCreationForm's default fields
        fields = UserCreationForm.Meta.fields + (
            "email",
            "first_name",
            "last_name",
        )