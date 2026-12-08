from django import forms

from api.models import ChannelResult

CHANNELS = ["Instagram", "Facebook", "LinkedIn", "Email", "Website"]


class ChannelResultForm(forms.ModelForm):
    """One channel's numbers for a campaign. Saved with source "Typed" (entered by hand)."""

    channel = forms.ChoiceField(choices=[(c, c) for c in CHANNELS])

    class Meta:
        model = ChannelResult
        fields = ["channel", "impressions", "clicks", "leads", "members"]

    def clean(self):
        data = super().clean()
        for name in ("impressions", "clicks", "leads", "members"):
            value = data.get(name)
            if value is not None and value < 0:
                self.add_error(name, "Can't be negative.")
        impressions, clicks = data.get("impressions"), data.get("clicks")
        if impressions is not None and clicks is not None and clicks > impressions >= 0:
            self.add_error("clicks", "Clicks can't be more than impressions.")
        leads, members = data.get("leads"), data.get("members")
        if leads is not None and members is not None and members > leads >= 0:
            self.add_error("members", "Members can't be more than leads; every new member starts as a lead.")
        return data
