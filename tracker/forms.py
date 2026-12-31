from django import forms
from django.contrib.auth.forms import UserCreationForm

from .models import LEVELS, Application, Contact, Profile, Programme, Scholarship, Task
from .services import crypto

DATE = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")


class SignupForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        fields = ("username", "email")

    email = forms.EmailField(required=False, help_text="Optional. Needed to reset a forgotten password.")


class ProfileForm(forms.ModelForm):
    new_ai_key = forms.CharField(label="AI key", required=False, widget=forms.PasswordInput,
                                 help_text="Stored encrypted and never shown again. Leave blank to keep the saved one.")
    email = forms.EmailField(required=False, help_text="For password reset and reminders.")
    remove_ai_key = forms.BooleanField(label="Remove the saved AI key", required=False)

    class Meta:
        model = Profile
        exclude = ["user"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["email"].initial = self.instance.user.email

    def save(self, commit=True):
        self.instance.user.email = self.cleaned_data["email"]
        self.instance.user.save(update_fields=["email"])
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
    levels = forms.MultipleChoiceField(choices=LEVELS, required=False, widget=forms.CheckboxSelectMultiple)

    class Meta:
        model = Scholarship
        exclude = ["owner", "checked_on", "round_closed"]
        widgets = {"deadline": DATE}

    def __init__(self, data=None, *args, **kwargs):
        # A web form's QueryDict is a dict too, and unpacking it turns every value into a list.
        if type(data) is dict and isinstance(data.get("levels"), str):  # a CSV cell: "master,phd"
            data = {**data, "levels": [v.strip() for v in data["levels"].split(",") if v.strip()]}
        super().__init__(data, *args, **kwargs)

    def clean_levels(self):
        return ",".join(self.cleaned_data["levels"])


class TaskForm(forms.ModelForm):
    class Meta:
        model = Task
        fields = ["title", "due"]
        widgets = {"due": DATE}


class ContactForm(forms.ModelForm):
    class Meta:
        model = Contact
        exclude = ["owner"]
        widgets = {"follow_up": DATE, "notes": forms.Textarea(attrs={"rows": 3})}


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
