import uuid
from pathlib import Path

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.utils import timezone

from .services import countries

User = settings.AUTH_USER_MODEL

LEVELS = [("bachelor", "Bachelor's"), ("master", "Master's"), ("phd", "PhD"), ("diploma", "Diploma / certificate")]
TESTS = [("", "No test yet"), ("ielts", "IELTS"), ("toefl", "TOEFL iBT"), ("pte", "PTE Academic"), ("duolingo", "Duolingo")]
PAGE_STATES = [("unknown", "Not checked"), ("open", "Page is up"), ("closed", "Closed or removed")]


class SiteConfig(models.Model):
    """Singleton: everything an admin can change without touching code."""

    site_name = models.CharField(max_length=60, default="EduGo Tracker")
    signup_open = models.BooleanField(default=True)
    default_theme = models.CharField(max_length=5, choices=[("dark", "Dark"), ("light", "Light")], default="dark",
                                     help_text="Shown until a visitor picks for themselves.")
    deadline_soon_days = models.PositiveIntegerField(default=30, help_text="Deadlines this close are shown as urgent.")
    ai_enabled = models.BooleanField(default=True, help_text="Let people use their own AI key to draft statements.")
    upload_max_mb = models.PositiveIntegerField("Largest upload (MB)", default=10)
    upload_quota_mb = models.PositiveIntegerField("Storage per person (MB)", default=100)
    contact_email = models.EmailField(blank=True, help_text="Shown on the privacy page for data questions.")

    class Meta:
        verbose_name = verbose_name_plural = "Site configuration"

    def __str__(self):
        return "Site configuration"

    @classmethod
    def load(cls):
        return cls.objects.get_or_create(pk=1)[0]


class DocumentTemplate(models.Model):
    """A checklist line added to every new application that matches its level and country (blank = all)."""

    name = models.CharField(max_length=120)
    level = models.CharField(max_length=10, choices=LEVELS, blank=True)
    country = models.CharField(max_length=60, blank=True)
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["position", "id"]

    def __str__(self):
        return self.name


class Profile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    full_name = models.CharField(max_length=120, blank=True)
    home_country = models.CharField(max_length=60, blank=True)
    target_level = models.CharField(max_length=10, choices=LEVELS, blank=True)
    field = models.CharField("Subject you want to study", max_length=120, blank=True)
    target_countries = models.CharField(max_length=200, blank=True, help_text="Comma separated, e.g. Canada, Germany")
    gpa = models.DecimalField("Your GPA / CGPA", max_digits=4, decimal_places=2, null=True, blank=True,
                              validators=[MinValueValidator(0)])
    gpa_scale = models.DecimalField("Out of", max_digits=4, decimal_places=2, default=4,
                                    validators=[MinValueValidator(1), MaxValueValidator(10)])
    english_test = models.CharField(max_length=10, choices=TESTS, blank=True)
    english_score = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True,
                                        validators=[MinValueValidator(0)])
    budget_per_year = models.PositiveIntegerField("Budget per year (tuition + living)", null=True, blank=True)
    budget_currency = models.CharField(max_length=3, blank=True, help_text="e.g. USD")
    background = models.TextField("Your background", blank=True, max_length=8000,
                                  help_text="Studies, projects, work, awards. Statement drafts use only what is here.")
    ai_base_url = models.URLField("AI service address", blank=True, help_text="OpenAI-compatible, ending in /v1")
    ai_model = models.CharField("AI model", max_length=80, blank=True)
    ai_key = models.TextField(blank=True, editable=False)  # encrypted
    email_reminders = models.BooleanField("Email me before deadlines", default=False)
    confirmed_email = models.EmailField(blank=True, editable=False)

    def __str__(self):
        return self.full_name or str(self.user)


class Listing(models.Model):
    """Shared catalogue rows have no owner (admin-made); a student's own rows are private to them."""

    owner = models.ForeignKey(User, null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    country = models.CharField(max_length=60)
    url = models.URLField("Official page", max_length=600, blank=True)
    deadline = models.DateField(null=True, blank=True)
    currency = models.CharField(max_length=3, blank=True, help_text="e.g. EUR")
    min_gpa = models.DecimalField("Minimum GPA", max_digits=4, decimal_places=2, null=True, blank=True)
    gpa_scale = models.DecimalField("GPA out of", max_digits=4, decimal_places=2, default=4,
                                    validators=[MinValueValidator(1), MaxValueValidator(10)])
    notes = models.TextField(blank=True, max_length=4000)
    page_state = models.CharField(max_length=8, choices=PAGE_STATES, default="unknown", editable=False)
    checked_at = models.DateTimeField(null=True, blank=True, editable=False)

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        self.country = countries.canonical(self.country)  # the admin's country box is free text
        super().save(*args, **kwargs)

    @classmethod
    def visible_to(cls, user):
        return cls.objects.filter(models.Q(owner__isnull=True) | models.Q(owner=user))


class Programme(Listing):
    university = models.CharField(max_length=160)
    name = models.CharField("Programme", max_length=200)
    city = models.CharField(max_length=80, blank=True)
    level = models.CharField(max_length=10, choices=LEVELS)
    field = models.CharField("Subject", max_length=120, blank=True)
    intake = models.CharField(max_length=40, blank=True, help_text="e.g. September 2027")
    tuition_per_year = models.PositiveIntegerField(null=True, blank=True)
    application_fee = models.PositiveIntegerField(null=True, blank=True)
    min_ielts = models.DecimalField("Minimum IELTS", max_digits=3, decimal_places=1, null=True, blank=True)
    min_toefl = models.PositiveIntegerField("Minimum TOEFL", null=True, blank=True)
    min_pte = models.PositiveIntegerField("Minimum PTE", null=True, blank=True)
    min_duolingo = models.PositiveIntegerField("Minimum Duolingo", null=True, blank=True)

    class Meta:
        ordering = ["university", "name"]

    def __str__(self):
        return f"{self.name}, {self.university}"


class Scholarship(Listing):
    name = models.CharField(max_length=200)
    provider = models.CharField(max_length=160, blank=True)
    levels = models.CharField(max_length=60, blank=True, help_text="Comma separated: bachelor,master,phd,diploma")
    covers = models.CharField(max_length=300, blank=True)
    who = models.TextField("Who can apply", blank=True, max_length=1500)
    deadline_note = models.CharField(max_length=300, blank=True)
    round_closed = models.BooleanField("This round has closed", default=False,
                                       help_text="For a closed round with no exact date. Untick when it reopens.")
    checked_on = models.DateField("Details checked on", null=True, blank=True)
    amount = models.PositiveIntegerField("Amount per year", null=True, blank=True)
    nationalities = models.CharField(max_length=300, blank=True, help_text="Comma separated. Blank if not restricted or not known.")

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def is_closed(self):
        return self.round_closed or bool(self.deadline and self.deadline < timezone.localdate())

    @property
    def level_list(self):
        return [v.strip() for v in self.levels.split(",") if v.strip()]

    @property
    def level_names(self):
        return ", ".join(dict(LEVELS).get(v, v) for v in self.level_list)


class Destination(models.Model):
    """A public country guide: the student visa, from the official page named in source_url."""

    country = models.CharField(max_length=60, unique=True)
    slug = models.SlugField(unique=True)
    visa_name = models.CharField(max_length=160)
    summary = models.TextField(max_length=1000)
    steps = models.TextField(blank=True, help_text="One per line")
    documents = models.TextField(blank=True, help_text="One per line")
    funds = models.CharField("Money you must show", max_length=300, blank=True)
    fee = models.CharField("Visa fee", max_length=200, blank=True)
    work = models.CharField("Work while studying", max_length=300, blank=True)
    after_study = models.CharField(max_length=300, blank=True)
    source_url = models.URLField("Official page", max_length=600)
    checked_on = models.DateField()
    published = models.BooleanField(default=True)

    class Meta:
        ordering = ["country"]

    def __str__(self):
        return self.country

    @property
    def step_list(self):
        return [x.strip() for x in self.steps.splitlines() if x.strip()]

    @property
    def document_list(self):
        return [x.strip() for x in self.documents.splitlines() if x.strip()]


class SavedScholarship(models.Model):
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name="saved_scholarships")
    scholarship = models.ForeignKey(Scholarship, on_delete=models.CASCADE, related_name="saves")
    applied = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["owner", "scholarship"], name="one_save_per_scholarship")]
        ordering = ["created_at"]


class VisaItem(models.Model):
    """One line of a person's own visa checklist for a destination."""

    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name="visa_items")
    destination = models.ForeignKey(Destination, on_delete=models.CASCADE, related_name="+")
    kind = models.CharField(max_length=8)  # step | document
    name = models.CharField(max_length=300)
    done = models.BooleanField(default=False)

    class Meta:
        ordering = ["id"]


class Task(models.Model):
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name="tasks")
    title = models.CharField(max_length=200)
    due = models.DateField(null=True, blank=True)
    done = models.BooleanField(default=False)

    class Meta:
        ordering = ["done", models.F("due").asc(nulls_last=True), "id"]


class Contact(models.Model):
    ROLES = [("referee", "Referee"), ("professor", "Professor"), ("adviser", "Adviser"), ("other", "Other")]
    STATES = [("to_ask", "To contact"), ("asked", "Asked"), ("agreed", "Agreed"), ("done", "Done"),
              ("declined", "Declined")]

    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name="contacts")
    name = models.CharField(max_length=120)
    role = models.CharField(max_length=10, choices=ROLES, default="referee")
    email = models.EmailField(blank=True)
    state = models.CharField("Where it stands", max_length=10, choices=STATES, default="to_ask")
    follow_up = models.DateField("Follow up on", null=True, blank=True)
    notes = models.TextField(blank=True, max_length=2000)

    class Meta:
        ordering = ["name", "id"]


class ReminderSent(models.Model):
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name="+")
    key = models.CharField(max_length=80)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["owner", "key"], name="one_reminder_each")]


class Application(models.Model):
    class Status(models.TextChoices):
        SHORTLISTED = "shortlisted", "Shortlisted"
        PREPARING = "preparing", "Preparing"
        APPLIED = "applied", "Applied"
        OFFER = "offer", "Offer"
        ACCEPTED = "accepted", "Accepted"
        REJECTED = "rejected", "Not admitted"
        WITHDRAWN = "withdrawn", "Withdrawn"

    OPEN_STATUSES = (Status.SHORTLISTED, Status.PREPARING)

    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name="applications")
    programme = models.ForeignKey(Programme, on_delete=models.CASCADE, related_name="applications")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.SHORTLISTED)
    applied_on = models.DateField(null=True, blank=True)
    my_deadline = models.DateField("My own deadline", null=True, blank=True, help_text="Overrides the listed one.")
    notes = models.TextField(blank=True, max_length=8000)
    offer_tuition = models.PositiveIntegerField("Tuition per year in the offer", null=True, blank=True)
    offer_scholarship = models.PositiveIntegerField("Scholarship per year", null=True, blank=True)
    living_cost = models.PositiveIntegerField("Living cost per year (your estimate)", null=True, blank=True)
    reply_by = models.DateField("Reply to the offer by", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["owner", "programme"], name="one_application_per_programme")]
        ordering = ["created_at"]

    @property
    def deadline(self):
        return self.my_deadline or self.programme.deadline


def document_path(instance, filename):
    # A random name on disk: the uploader's file name never becomes a path.
    return f"documents/{instance.owner_id}/{uuid.uuid4().hex}{Path(filename).suffix.lower()}"


class Document(models.Model):
    """A file a student uploaded once and can attach to many applications."""

    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name="documents")
    kind = models.CharField(max_length=120, blank=True)  # a checklist line name, or blank
    name = models.CharField(max_length=160)
    file = models.FileField(upload_to=document_path, max_length=200)
    size = models.PositiveIntegerField()
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]

    def __str__(self):
        return self.name


@receiver(post_delete, sender=Document)
def remove_file(sender, instance, **kwargs):
    # Also covers account deletion, which cascades here.
    instance.file.delete(save=False)


class ChecklistItem(models.Model):
    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name="items")
    name = models.CharField(max_length=120)
    done = models.BooleanField(default=False)
    document = models.ForeignKey(Document, null=True, blank=True, on_delete=models.SET_NULL, related_name="items")

    class Meta:
        ordering = ["id"]


class StatementVersion(models.Model):
    """A statement of purpose. Text is never edited in place: every change is a new version."""

    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name="statements")
    body = models.TextField(max_length=20000)
    source = models.CharField(max_length=10, default="mine")  # mine | outline | ai
    flags = models.JSONField(default=list, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]

    def save(self, *args, **kwargs):
        if self.pk and StatementVersion.objects.filter(pk=self.pk).exclude(body=self.body).exists():
            raise ValueError("Statement versions cannot be edited; save a new one.")
        super().save(*args, **kwargs)

    @property
    def locked(self):
        return bool(self.flags) and not self.approved_at
