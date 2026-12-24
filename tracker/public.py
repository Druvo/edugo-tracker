"""Pages anyone can read without an account. Only shared rows are ever shown here; nothing is saved."""
from __future__ import annotations

from types import SimpleNamespace

from django import forms
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils import timezone

from .models import LEVELS, Destination, Profile, Programme, SavedScholarship, Scholarship
from .services import fit


def shared_scholarships():
    return Scholarship.objects.filter(owner__isnull=True)


def by_deadline(rows):
    """Upcoming dates first, then those with no fixed date, then the ones already past."""
    today = timezone.localdate()
    return sorted(rows, key=lambda s: (0, s.deadline) if s.deadline and s.deadline >= today
                  else (1, today) if not s.deadline else (2, s.deadline))


def privacy(request):
    return render(request, "public/privacy.html")


def countries(request):
    return render(request, "public/countries.html", {"destinations": Destination.objects.filter(published=True)})


def country(request, slug):
    destination = get_object_or_404(Destination, slug=slug, published=True)
    name = destination.country
    return render(request, "public/country.html", {
        "d": destination,
        "scholarships": by_deadline(shared_scholarships().filter(country__iexact=name)),
        "programmes": Programme.objects.filter(owner__isnull=True, country__iexact=name)[:12],
    })


def scholarships(request):
    q, where, level = (request.GET.get(k, "").strip() for k in ("q", "country", "level"))
    signed_in = request.user.is_authenticated
    visible = Scholarship.visible_to(request.user) if signed_in else shared_scholarships()
    rows = visible
    if q:
        rows = rows.filter(Q(name__icontains=q) | Q(provider__icontains=q) | Q(who__icontains=q))
    if where:
        rows = rows.filter(country__iexact=where)
    if level:
        rows = rows.filter(levels__contains=level)
    student = Profile.objects.filter(user=request.user).first() if signed_in else None
    items = [{"s": s, "verdict": fit.scholarship_verdict(s, fit.check_scholarship(student, s)) if student else None}
             for s in by_deadline(rows)]
    return render(request, "public/scholarships.html", {
        "items": items, "levels": LEVELS, "chosen": {"q": q, "country": where, "level": level},
        "countries": sorted(set(visible.values_list("country", flat=True))),
        "today": timezone.localdate(),
    })


def scholarship(request, pk):
    visible = Scholarship.visible_to(request.user) if request.user.is_authenticated else shared_scholarships()
    s = get_object_or_404(visible, pk=pk)
    saved = (request.user.is_authenticated
             and SavedScholarship.objects.filter(owner=request.user, scholarship=s).first())
    student = Profile.objects.filter(user=request.user).first() if request.user.is_authenticated else None
    reasons = fit.check_scholarship(student, s) if student else []
    return render(request, "public/scholarship.html", {
        "s": s, "saved": saved, "today": timezone.localdate(), "reasons": reasons,
        "verdict": fit.scholarship_verdict(s, reasons) if student else None})


def programmes(request):
    q, where = (request.GET.get(k, "").strip() for k in ("q", "country"))
    base = Programme.objects.filter(owner__isnull=True)
    rows = base
    if q:
        rows = rows.filter(Q(university__icontains=q) | Q(name__icontains=q) | Q(field__icontains=q))
    if where:
        rows = rows.filter(country__iexact=where)
    return render(request, "public/programmes.html", {
        "rows": rows[:200], "chosen": {"q": q, "country": where},
        "countries": sorted(set(base.values_list("country", flat=True))),
    })


class CheckForm(forms.Form):
    level = forms.ChoiceField(label="What do you want to study?", choices=LEVELS)
    nationality = forms.CharField(label="Your country", max_length=60, required=False)
    country = forms.CharField(label="Where you want to go (optional)", max_length=60, required=False)
    gpa = forms.DecimalField(label="Your GPA", required=False, min_value=0, max_value=10, decimal_places=2)
    gpa_scale = forms.DecimalField(label="Out of", initial=4, min_value=1, max_value=10, decimal_places=2,
                                   required=False)


def matches(profile, rows):
    """(scholarship, verdict, reasons) for everything not clearly ruled out."""
    today = timezone.localdate()
    found = []
    for s in by_deadline(rows):
        if s.deadline and s.deadline < today:
            continue
        reasons = fit.check_scholarship(profile, s)
        verdict = fit.scholarship_verdict(s, reasons)
        if verdict[0] != "gap":
            found.append({"s": s, "verdict": verdict, "reasons": reasons})
    return found


def check(request):
    """Which scholarships are not ruled out for me? Answered from the query, stored nowhere."""
    form = CheckForm(request.GET or None)
    results = None
    if request.GET and form.is_valid():
        data = form.cleaned_data
        student = SimpleNamespace(target_level=data["level"], home_country=data["nationality"], gpa=data["gpa"],
                                  gpa_scale=data["gpa_scale"] or 4)
        rows = shared_scholarships()
        if data["country"]:
            rows = rows.filter(country__iexact=data["country"].strip())
        results = matches(student, rows)
    return render(request, "public/check.html", {"form": form, "results": results})


class CostForm(forms.Form):
    currency = forms.CharField(max_length=3, initial="USD")
    tuition = forms.IntegerField(label="Tuition a year", min_value=0, max_value=10**8)
    living = forms.IntegerField(label="Living costs a month", min_value=0, max_value=10**8)
    years = forms.DecimalField(label="Years", min_value=0.5, max_value=8, decimal_places=1, initial=1)
    one_off = forms.IntegerField(label="One-off costs (visa, flights, tests, fees)", required=False, min_value=0,
                                 max_value=10**8)
    scholarship = forms.IntegerField(label="Scholarship a year", required=False, min_value=0, max_value=10**8)


def cost(request):
    form = CostForm(request.GET or None)
    result = None
    if request.GET and form.is_valid():
        d = form.cleaned_data
        yearly = max(d["tuition"] - (d["scholarship"] or 0), 0) + d["living"] * 12
        result = {"currency": d["currency"].upper(), "yearly": yearly,
                  "total": round(yearly * d["years"]) + (d["one_off"] or 0)}
    return render(request, "public/cost.html", {"form": form, "result": result})


def robots(request):
    lines = ["User-agent: *", "Disallow: /app/", "Disallow: /admin/",
             f"Sitemap: {request.build_absolute_uri(reverse('sitemap'))}", ""]
    return HttpResponse("\n".join(lines), content_type="text/plain")


def sitemap(request):
    paths = [reverse(n) for n in ("home", "countries", "public_scholarships", "public_programmes", "check", "cost", "privacy")]
    paths += [reverse("country", args=[d.slug]) for d in Destination.objects.filter(published=True)]
    paths += [reverse("public_scholarship", args=[s.pk]) for s in shared_scholarships()]
    body = "".join(f"<url><loc>{request.build_absolute_uri(p)}</loc></url>" for p in paths)
    return HttpResponse('<?xml version="1.0" encoding="UTF-8"?>'
                        f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{body}</urlset>',
                        content_type="application/xml")
