from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError

from service.models import Client


class RegistrationForm(UserCreationForm):
    full_name = forms.CharField(
        max_length=200,
        label="ФИО",
        widget=forms.TextInput(
            attrs={
                "class": "auth-input",
                "placeholder": "Иванов Иван Иванович",
                "autocomplete": "name",
            }
        ),
    )
    phone = forms.CharField(
        max_length=20,
        label="Телефон",
        widget=forms.TextInput(
            attrs={
                "class": "auth-input",
                "placeholder": "+7 999 123-45-67",
                "autocomplete": "tel",
                "inputmode": "tel",
            }
        ),
    )
    email = forms.EmailField(
        label="Электронная почта",
        widget=forms.EmailInput(
            attrs={
                "class": "auth-input",
                "placeholder": "name@example.com",
                "autocomplete": "email",
            }
        ),
    )

    class Meta:
        model = User
        fields = ("username", "full_name", "phone", "email", "password1", "password2")
        labels = {"username": "Логин"}
        widgets = {
            "username": forms.TextInput(
                attrs={
                    "class": "auth-input",
                    "placeholder": "Придумайте логин",
                    "autocomplete": "username",
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["password1"].label = "Пароль"
        self.fields["password1"].widget.attrs.update(
            {
                "class": "auth-input",
                "placeholder": "Не менее 8 символов",
                "autocomplete": "new-password",
            }
        )
        self.fields["password2"].label = "Повторите пароль"
        self.fields["password2"].widget.attrs.update(
            {
                "class": "auth-input",
                "placeholder": "Введите пароль ещё раз",
                "autocomplete": "new-password",
            }
        )
        self.fields[
            "username"
        ].help_text = "Логин понадобится для входа в личный кабинет."
        self.fields[
            "password1"
        ].help_text = "Используйте пароль, который сложно угадать."
        self.fields["password2"].help_text = "Введите тот же пароль для проверки."

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if Client.objects.filter(email__iexact=email).exists():
            raise ValidationError(
                "Аккаунт с такой электронной почтой уже зарегистрирован."
            )
        return email

    def clean_phone(self):
        phone = self.cleaned_data["phone"].strip()
        if Client.objects.filter(phone=phone).exists():
            raise ValidationError(
                "Аккаунт с таким номером телефона уже зарегистрирован."
            )
        return phone

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data["email"]
        if commit:
            user.save()
        return user
