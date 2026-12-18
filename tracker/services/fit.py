"""Do I meet the listed requirements? Plain comparison only: anything not known stays unknown, never guessed."""
from __future__ import annotations

MET, GAP, UNKNOWN = "met", "gap", "unknown"


def _row(state, label, detail):
    return {"state": state, "label": label, "detail": detail}


def _names(text):
    return {part.strip().lower() for part in (text or "").split(",") if part.strip()}


def _gpa(profile, listing):
    if listing.min_gpa is None:
        return None
    if profile.gpa is None:
        return _row(UNKNOWN, "GPA", f"Asks {listing.min_gpa}/{listing.gpa_scale}. Add your GPA to your profile.")
    if profile.gpa_scale != listing.gpa_scale:
        # Converting between scales differs by university, so it is left to the student.
        return _row(UNKNOWN, "GPA", f"Asks {listing.min_gpa}/{listing.gpa_scale}; yours is {profile.gpa}/{profile.gpa_scale}. "
                                    "Check how the university converts scales.")
    state = MET if profile.gpa >= listing.min_gpa else GAP
    return _row(state, "GPA", f"Asks {listing.min_gpa}, you have {profile.gpa}.")


def _english(profile, programme):
    asked = {"ielts": programme.min_ielts, "toefl": programme.min_toefl,
             "pte": programme.min_pte, "duolingo": programme.min_duolingo}
    asked = {k: v for k, v in asked.items() if v is not None}
    if not asked:
        return _row(UNKNOWN, "English test", "No score is listed. Check the official page.")
    wanted = ", ".join(f"{k.upper()} {v}" for k, v in asked.items())
    mine = asked.get(profile.english_test)
    if mine is None or profile.english_score is None:
        return _row(UNKNOWN, "English test", f"Asks {wanted}. You have no matching score in your profile.")
    state = MET if profile.english_score >= mine else GAP
    return _row(state, "English test", f"Asks {profile.english_test.upper()} {mine}, you have {profile.english_score}.")


def _budget(profile, programme):
    if programme.tuition_per_year is None:
        return _row(UNKNOWN, "Tuition", "No fee is listed.")
    cost = f"{programme.currency} {programme.tuition_per_year:,} a year".strip()
    if not profile.budget_per_year or not programme.currency or profile.budget_currency.upper() != programme.currency.upper():
        return _row(UNKNOWN, "Tuition", f"{cost}. Not compared: no budget in the same currency.")
    if programme.tuition_per_year > profile.budget_per_year:
        return _row(GAP, "Tuition", f"{cost} is more than your whole yearly budget.")
    return _row(MET, "Tuition", f"{cost} is within your budget (living costs come on top).")


def check_programme(profile, programme):
    rows = [_gpa(profile, programme), _english(profile, programme), _budget(profile, programme)]
    return [r for r in rows if r]


def check_scholarship(profile, scholarship):
    rows = []
    if scholarship.level_list and profile.target_level:
        state = MET if profile.target_level in scholarship.level_list else GAP
        rows.append(_row(state, "Level", f"For {scholarship.level_names} study."))
    allowed = _names(scholarship.nationalities)
    if allowed:
        if not profile.home_country:
            rows.append(_row(UNKNOWN, "Nationality", f"Limited to: {scholarship.nationalities}. Add your home country."))
        else:
            state = MET if profile.home_country.strip().lower() in allowed else GAP
            rows.append(_row(state, "Nationality", f"Limited to: {scholarship.nationalities}."))
    gpa = _gpa(profile, scholarship)
    if gpa:
        rows.append(gpa)
    return rows


def verdict(rows):
    states = {r["state"] for r in rows}
    if GAP in states:
        return "gap", "Something is missing"
    if UNKNOWN in states or not rows:
        return "unknown", "Check the details"
    return "met", "You meet what is listed"


def scholarship_verdict(scholarship, rows):
    """A scholarship with conditions written in words can never be called a match: only the person can read them."""
    result = verdict(rows)
    if result[0] != "gap" and scholarship.who:
        return "unknown", "Read who can apply"
    return result
