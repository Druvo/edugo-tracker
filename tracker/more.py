"""Signed-in extras: personal matches, saved scholarships, visa checklists, tasks, contacts, email."""
from __future__ import annotations

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.core.mail import send_mail
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import ContactForm, TaskForm
from .models import Contact, Destination, Programme, SavedScholarship, Scholarship, Task, VisaItem
from .public import matches
from .services import countries, fit
from .views import limited, profile_of, stop

CONFIRM_SALT = "email-confirm"


@login_required
def for_you(request):
    profile = profile_of(request.user)
    wanted = [c.lower() for c in countries.names(profile.target_countries)]
    found = matches(profile, Scholarship.visible_to(request.user))
    if wanted:  # chosen countries first; multi-country awards count for everyone
        found.sort(key=lambda m: m["s"].country.lower() not in [*wanted, "europe"])
    programmes = []
    for p in Programme.visible_to(request.user):
        if profile.target_level and p.level != profile.target_level:
            continue
        if wanted and p.country.lower() not in wanted:
            continue
        verdict = fit.verdict(fit.check_programme(profile, p))
        if verdict[0] != "gap":
            programmes.append({"p": p, "verdict": verdict})
    missing = [label for label, value in [
        ("your level", profile.target_level), ("your subject", profile.field), ("your country", profile.home_country),
        ("your GPA", profile.gpa), ("an English score", profile.english_score),
        ("countries you want", profile.target_countries)] if value in (None, "")]
    return render(request, "tracker/for_you.html", {
        "matches": found[:12], "programmes": programmes[:9], "missing": missing,
        "destinations": [d for d in Destination.objects.filter(published=True) if d.country.lower() in wanted],
        "saved": set(SavedScholarship.objects.filter(owner=request.user).values_list("scholarship_id", flat=True)),
    })


@login_required
def saved_scholarships(request):
    return render(request, "tracker/saved.html", {
        "rows": SavedScholarship.objects.filter(owner=request.user).select_related("scholarship")})


@login_required
@require_POST
def save_scholarship(request, pk):
    s = get_object_or_404(Scholarship.visible_to(request.user), pk=pk)
    action = request.POST.get("action", "save")
    if action == "remove":
        SavedScholarship.objects.filter(owner=request.user, scholarship=s).delete()
    else:
        saved, _ = SavedScholarship.objects.get_or_create(owner=request.user, scholarship=s)
        if action == "applied":
            saved.applied = not saved.applied
            saved.save(update_fields=["applied"])
    return redirect("saved_scholarships")


@login_required
def visa(request, slug):
    destination = get_object_or_404(Destination, slug=slug, published=True)
    items = VisaItem.objects.filter(owner=request.user, destination=destination)
    if request.method == "POST":
        if request.POST.get("start") and not items.exists():
            VisaItem.objects.bulk_create(
                [VisaItem(owner=request.user, destination=destination, kind=kind, name=name[:300])
                 for kind, names in (("document", destination.document_list), ("step", destination.step_list))
                 for name in names])
        elif request.POST.get("item", "").isdigit():
            item = get_object_or_404(items, pk=request.POST["item"])
            item.done = not item.done
            item.save(update_fields=["done"])
        return redirect("visa", slug)
    rows = list(items)
    return render(request, "tracker/visa.html", {
        "d": destination, "items": rows, "done": sum(i.done for i in rows),
        "groups": [("Documents", [i for i in rows if i.kind == "document"]),
                   ("Steps", [i for i in rows if i.kind == "step"])],
    })


@login_required
def visas(request):
    started = set(VisaItem.objects.filter(owner=request.user).values_list("destination_id", flat=True))
    return render(request, "tracker/visas.html", {
        "destinations": Destination.objects.filter(published=True), "started": started})


@login_required
def tasks(request):
    form = TaskForm()
    if request.method == "POST":
        if request.POST.get("toggle", "").isdigit():
            task = get_object_or_404(Task, pk=request.POST["toggle"], owner=request.user)
            task.done = not task.done
            task.save(update_fields=["done"])
            return redirect("tasks")
        if request.POST.get("delete", "").isdigit():
            get_object_or_404(Task, pk=request.POST["delete"], owner=request.user).delete()
            return redirect("tasks")
        form = TaskForm(request.POST)
        if form.is_valid():
            task = form.save(commit=False)
            task.owner = request.user
            task.save()
            return redirect("tasks")
    return render(request, "tracker/tasks.html", {"form": form, "tasks": Task.objects.filter(owner=request.user)})


@login_required
def contacts(request, pk=None):
    contact = get_object_or_404(Contact, pk=pk, owner=request.user) if pk else None
    if request.method == "POST" and request.POST.get("delete") and contact:
        contact.delete()
        return redirect("contacts")
    form = ContactForm(request.POST or None, instance=contact)
    if request.method == "POST" and form.is_valid():
        saved = form.save(commit=False)
        saved.owner = request.user
        saved.save()
        return redirect("contacts")
    return render(request, "tracker/contacts.html", {
        "form": form, "editing": contact, "contacts": Contact.objects.filter(owner=request.user)})


@login_required
@require_POST
def send_confirmation(request):
    user = request.user
    if not settings.EMAIL_ENABLED or not user.email:
        messages.error(request, "Email is not set up, or you have not added an address.")
    elif limited(f"confirm:{user.pk}", 5):
        messages.error(request, "Please wait a while before asking again.")
    else:
        token = signing.dumps({"u": user.pk, "e": user.email}, salt=CONFIRM_SALT)
        base = settings.SITE_URL or request.build_absolute_uri("/").rstrip("/")
        send_mail("Confirm your email", f"Open this link to confirm your address:\n{base}/confirm/{token}/\n",
                  None, [user.email])
        messages.success(request, "Check your inbox for the confirmation link.")
    return redirect("profile")


def confirm_email(request, token):
    try:
        data = signing.loads(token, salt=CONFIRM_SALT, max_age=3 * 24 * 3600)
    except signing.BadSignature:
        return stop(request, 400, "Link expired", "That link is not valid any more. Ask for a new one from your profile.")
    if not request.user.is_authenticated or request.user.pk != data["u"]:
        return stop(request, 403, "Sign in first", "Sign in to the account that asked for this, then open the link again.")
    if request.user.email != data["e"]:
        return stop(request, 400, "Address changed", "Your email address has changed since this link was sent.")
    profile = profile_of(request.user)
    profile.confirmed_email = data["e"]
    profile.save(update_fields=["confirmed_email"])
    messages.success(request, "Your email is confirmed.")
    return redirect("profile")
