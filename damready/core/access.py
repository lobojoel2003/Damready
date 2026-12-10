"""Organization-scoped access control.

Every view that touches a dam or plan goes through these helpers, so a user
can only ever see the dams that belong to organizations they are a member of.
Objects outside the user's organizations raise 404 (not 403), so their
existence is never revealed.
"""

from __future__ import annotations

from django.core.exceptions import PermissionDenied
from django.http import Http404

from damready.core.models import Membership, Organization


def user_organizations(user):
    if not user.is_authenticated:
        return Organization.objects.none()
    return Organization.objects.filter(memberships__user=user)


def membership_for(user, organization) -> Membership | None:
    if not user.is_authenticated:
        return None
    return Membership.objects.filter(user=user, organization=organization).first()


def primary_organization(user) -> Organization | None:
    membership = Membership.objects.filter(user=user).select_related("organization").order_by("created_at").first()
    return membership.organization if membership else None


def require_member(user, organization, *, edit: bool = False) -> Membership:
    membership = membership_for(user, organization)
    if membership is None:
        raise Http404("Not found")
    if edit and not membership.can_edit:
        raise PermissionDenied("Your role in this organization is read-only.")
    return membership


def get_plan_for_user(user, pk: int, *, edit: bool = False):
    from damready.plans.models import EmergencyActionPlan

    try:
        plan = EmergencyActionPlan.objects.select_related("dam", "dam__organization").get(pk=pk)
    except EmergencyActionPlan.DoesNotExist as exc:
        raise Http404("Plan not found") from exc
    require_member(user, plan.dam.organization, edit=edit)
    return plan


def get_dam_for_user(user, pk: int, *, edit: bool = False):
    from damready.dams.models import Dam

    try:
        dam = Dam.objects.select_related("organization").get(pk=pk)
    except Dam.DoesNotExist as exc:
        raise Http404("Dam not found") from exc
    require_member(user, dam.organization, edit=edit)
    return dam
