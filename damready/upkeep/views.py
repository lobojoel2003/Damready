from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from damready.core.access import get_plan_for_user, membership_for
from damready.plans.models import Contact
from damready.upkeep import services
from damready.upkeep.forms import AnnualReviewForm, ConfirmContactForm, ExerciseLogForm, ExerciseScheduleForm
from damready.upkeep.models import ContactConfirmation, Exercise


@login_required
def overview(request, pk: int):
    plan = get_plan_for_user(request.user, pk)
    membership = membership_for(request.user, plan.organization)
    can_edit = bool(membership and membership.can_edit)
    contacts = []
    for contact in plan.contacts_in_plan():
        latest = contact.confirmations.first()
        contacts.append({"contact": contact, "latest": latest})
    exercises = plan.exercises.all()
    today = timezone.localdate()
    return render(
        request,
        "upkeep/overview.html",
        {
            "plan": plan,
            "can_edit": can_edit,
            "contacts": contacts,
            "upcoming": exercises.filter(status=Exercise.Status.SCHEDULED).order_by("scheduled_for"),
            "history": exercises.filter(status=Exercise.Status.COMPLETED).order_by("-conducted_on"),
            "reviews": plan.annual_reviews.all(),
            "schedule_form": ExerciseScheduleForm(initial={"scheduled_for": today}) if can_edit else None,
            "review_form": AnnualReviewForm(initial={"reviewed_by": request.user.get_full_name() or request.user})
            if can_edit
            else None,
            "requirements": plan.template.exercises,
            "today": today,
        },
    )


@login_required
@require_POST
def contact_request(request, pk: int, contact_pk: int):
    plan = get_plan_for_user(request.user, pk, edit=True)
    contact = get_object_or_404(Contact, pk=contact_pk, organization=plan.organization)
    confirmation = services.request_confirmation(contact)
    if confirmation.status == ContactConfirmation.Status.MANUAL:
        messages.warning(request, f"{contact} has no email address. Call them, then press 'Confirmed by phone'.")
    else:
        messages.success(request, f"Sent a confirmation request to {contact.email}.")
    return redirect("upkeep:overview", pk=plan.pk)


@login_required
@require_POST
def contact_confirmed_by_phone(request, pk: int, contact_pk: int):
    plan = get_plan_for_user(request.user, pk, edit=True)
    contact = get_object_or_404(Contact, pk=contact_pk, organization=plan.organization)
    services.confirm_by_owner(contact, request.user)
    messages.success(request, f"Recorded that {contact}'s details were confirmed today.")
    return redirect("upkeep:overview", pk=plan.pk)


@login_required
@require_POST
def contact_request_all(request, pk: int):
    plan = get_plan_for_user(request.user, pk, edit=True)
    sent = manual = 0
    for contact in plan.contacts_in_plan():
        if not contact.is_confirmation_due:
            continue
        confirmation = services.request_confirmation(contact)
        if confirmation.status == ContactConfirmation.Status.MANUAL:
            manual += 1
        else:
            sent += 1
    messages.success(request, f"Sent {sent} confirmation request(s). {manual} contact(s) without email need a call.")
    return redirect("upkeep:overview", pk=plan.pk)


@login_required
@require_POST
def exercise_schedule(request, pk: int):
    plan = get_plan_for_user(request.user, pk, edit=True)
    form = ExerciseScheduleForm(request.POST)
    if form.is_valid():
        exercise = form.save(commit=False)
        exercise.plan = plan
        exercise.save()
        messages.success(request, f"Scheduled a {exercise.get_kind_display().lower()} on {exercise.scheduled_for}.")
    else:
        messages.error(request, "Check the exercise date and type.")
    return redirect("upkeep:overview", pk=plan.pk)


@login_required
def exercise_log(request, pk: int, exercise_pk: int):
    plan = get_plan_for_user(request.user, pk, edit=True)
    exercise = get_object_or_404(Exercise, pk=exercise_pk, plan=plan)
    if request.method == "POST" and "cancel" in request.POST:
        exercise.status = Exercise.Status.CANCELLED
        exercise.save(update_fields=["status", "updated_at"])
        messages.success(request, "Cancelled the exercise.")
        return redirect("upkeep:overview", pk=plan.pk)
    initial = {"conducted_on": exercise.conducted_on or timezone.localdate()}
    form = ExerciseLogForm(request.POST or None, instance=exercise, initial=initial)
    if request.method == "POST" and form.is_valid():
        exercise = form.save(commit=False)
        exercise.status = Exercise.Status.COMPLETED
        exercise.logged_by = request.user
        exercise.save()
        if plan.status == plan.Status.ACTIVE:
            services.schedule_exercises(plan)
        messages.success(request, "Logged the exercise. The next one has been scheduled.")
        return redirect("upkeep:overview", pk=plan.pk)
    return render(request, "upkeep/exercise_form.html", {"plan": plan, "exercise": exercise, "form": form})


@login_required
@require_POST
def review_new(request, pk: int):
    plan = get_plan_for_user(request.user, pk, edit=True)
    form = AnnualReviewForm(request.POST)
    if form.is_valid():
        review = form.save(commit=False)
        review.plan = plan
        review.save()
        messages.success(request, f"Recorded the annual review of {review.reviewed_on}.")
    else:
        messages.error(request, "Check the review date and reviewer.")
    return redirect("upkeep:overview", pk=plan.pk)


def confirm_contact(request, token):
    """Public page a contact reaches from the yearly email. No login needed."""
    confirmation = get_object_or_404(ContactConfirmation.objects.select_related("contact__organization"), token=token)
    contact = confirmation.contact
    if not contact.is_active:
        raise Http404
    context = {
        "confirmation": confirmation,
        "contact": contact,
        "organization": contact.organization,
        "dams": services.dams_for_contact(contact),
    }
    if not confirmation.is_open:
        return render(request, "upkeep/confirm_closed.html", context)
    form = ConfirmContactForm(
        request.POST or None,
        initial={"phone_primary": contact.phone_primary, "phone_secondary": contact.phone_secondary,
                 "email": contact.email},
    )  # fmt: skip
    if request.method == "POST":
        if "confirm" in request.POST:
            services.apply_response(
                confirmation,
                phone_primary=contact.phone_primary,
                phone_secondary=contact.phone_secondary,
                email=contact.email,
            )
            return render(request, "upkeep/confirm_thanks.html", context)
        if form.is_valid():
            services.apply_response(
                confirmation,
                phone_primary=form.cleaned_data["phone_primary"],
                phone_secondary=form.cleaned_data["phone_secondary"],
                email=form.cleaned_data["email"],
                note=form.cleaned_data["note"],
            )
            return render(request, "upkeep/confirm_thanks.html", context)
    context["form"] = form
    return render(request, "upkeep/confirm.html", context)
