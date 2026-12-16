from django import forms
from django.contrib.auth.forms import UserCreationForm

from .models import Application, Profile, Programme, Scholarship
from .services import crypto

DATE = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")


class SignupForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        fields = ("username",)


class ProfileForm(forms.ModelForm):
    new_ai_key = forms.CharField(label="AI key", required=False, widget=forms.PasswordInput,
                                 help_text="Stored encrypted and never shown again. Leave blank to keep the saved one.")
    remove_ai_key = forms.BooleanField(label="Remove the saved AI key", required=False)

    class Meta:
        model = Profile
        exclude = ["user"]

    def save(self, commit=True):
        profile = super().save(commit=False)
        if self.cleaned_data["remove_ai_key"]:
            profile.ai_key = ""
        elif self.cleaned_data["new_ai_key"]:
            profile.ai_key = crypto.encrypt(self.cleaned_data["new_ai_key"].strip())
        if commit:
            profile.save()
        return profile


class ProgrammeForm(forms.ModelForm):
    class Meta:
        model = Programme
        exclude = ["owner"]
        widgets = {"deadline": DATE}


class ScholarshipForm(forms.ModelForm):
    class Meta:
        model = Scholarship
        exclude = ["owner"]
        widgets = {"deadline": DATE}


class ApplicationForm(forms.ModelForm):
    class Meta:
        model = Application
        fields = ["status", "applied_on", "my_deadline", "notes"]
        widgets = {"applied_on": DATE, "my_deadline": DATE}


class OfferForm(forms.ModelForm):
    class Meta:
        model = Application
        fields = ["offer_tuition", "offer_scholarship", "living_cost", "reply_by"]
        widgets = {"reply_by": DATE}
