from django.core.exceptions import ObjectDoesNotExist

from .models import Club, Membership, User


def transfer_or_delete_owned_clubs(owner, form):
    for item in form.owned_clubs:
        club = Club.objects.select_for_update().get(pk=item["club"].pk, leader=owner)
        if item["field_name"]:
            selected = form.cleaned_data[item["field_name"]]
            try:
                membership = Membership.objects.select_for_update().get(
                    pk=selected.pk, club=club, status=Membership.APPROVED
                )
                new_leader = User.objects.select_for_update().get(pk=membership.user_id, is_active=True)
            except ObjectDoesNotExist as error:
                raise ValueError(f"No active member can take over {club.name}. Refresh and try again.") from error
            club.leader = new_leader
            club.save(update_fields=["leader"])
            if new_leader.role != User.LEADER:
                new_leader.role = User.LEADER
                new_leader.save(update_fields=["role"])
        else:
            club.delete()
