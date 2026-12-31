from django import forms
from django.contrib.auth.forms import UserCreationForm

from .models import LEVELS, Application, Contact, Profile, Programme, Scholarship, Task
from .services import countries, crypto

DATE = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")


class SignupForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        fields = ("username", "email")

    email = forms.EmailField(required=False, help_text="Optional. Needed to reset a forgotten password.")


BLANK = [("", "---------")]


class CountryField(forms.ChoiceField):
    """A drop-down of countries that also accepts the common spellings (for CSV imports and old values)."""

    def __init__(self, places=countries.PLACES, **kwargs):
        super().__init__(choices=BLANK + [(c, c) for c in places], **kwargs)

    def to_python(self, value):
        return countries.canonical(super().to_python(value))


class ProfileForm(forms.ModelForm):
    home_country = CountryField(places=countries.COUNTRIES, required=False)
    target_countries = forms.MultipleChoiceField(label="Countries you want to study in", required=False,
                                                 widget=forms.CheckboxSelectMultiple)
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
        chosen = countries.names(self.instance.target_countries)
        self.initial["target_countries"] = chosen
        self.initial["home_country"] = countries.canonical(self.instance.home_country)
        offered = sorted(set(countries.STUDY) | {c for c in chosen if c in countries.PLACES})
        self.fields["target_countries"].choices = [(c, c) for c in offered]

    def clean_target_countries(self):
        joined = ", ".join(self.cleaned_data["target_countries"])
        if len(joined) > 200:
            raise forms.ValidationError("Pick fewer countries, about a dozen at most.")
        return joined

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
    country = CountryField()

    class Meta:
        model = Programme
        exclude = ["owner"]
        widgets = {"deadline": DATE}


class ScholarshipForm(forms.ModelForm):
    country = CountryField()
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
        if self.instance.pk:  # stored as "master,phd"; the tick boxes need a list
            self.initial["levels"] = self.instance.level_list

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
