"""Server-rendered pages: public landing page, campaign reports and a results form.
These use Django's session login; the React app uses API tokens. Every query is scoped to the logged-in owner."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Sum
from django.shortcuts import get_object_or_404, redirect, render

from api.models import Business, Campaign, ChannelResult, ScheduledPost

from .forms import ChannelResultForm


def landing(request):
    return render(request, "web/landing.html")


@login_required
def reports(request):
    campaigns = list(
        Campaign.objects.filter(business__user=request.user)
        .annotate(post_count=Count("content", distinct=True))
        .order_by("-is_current", "-id")
    )
    # Totals per campaign in a second query; annotating two reverse joins at once would multiply the sums.
    totals = {
        row["id"]: row
        for row in Campaign.objects.filter(business__user=request.user)
        .annotate(total_leads=Sum("results__leads"), total_members=Sum("results__members"))
        .values("id", "total_leads", "total_members")
    }
    for campaign in campaigns:
        campaign.total_leads = totals[campaign.id]["total_leads"]
        campaign.total_members = totals[campaign.id]["total_members"]
    business = Business.objects.filter(user=request.user).first()
    return render(request, "web/reports.html", {"campaigns": campaigns, "business": business})


@login_required
def campaign_report(request, pk):
    # Another owner's campaign is a 404, never a 403, so its existence isn't revealed.
    campaign = get_object_or_404(Campaign.objects.select_related("goal", "business"), pk=pk, business__user=request.user)

    if request.method == "POST":
        form = ChannelResultForm(request.POST)
        if form.is_valid():
            data = form.cleaned_data
            ChannelResult.objects.update_or_create(
                campaign=campaign,
                channel=data["channel"],
                defaults={
                    "impressions": data["impressions"],
                    "clicks": data["clicks"],
                    "leads": data["leads"],
                    "members": data["members"],
                    "source": "Typed",
                },
            )
            messages.success(request, f"Saved {data['channel']} results.")
            return redirect(campaign.get_absolute_url())
    else:
        form = ChannelResultForm()

    goal = campaign.goal
    posts = campaign.content.order_by("week", "id")
    results = campaign.results.order_by("channel")
    totals_raw = results.aggregate(Sum("impressions"), Sum("clicks"), Sum("leads"), Sum("members"))
    context = {
        "campaign": campaign,
        "goal": goal,
        "strategy": getattr(goal, "strategy", None) if goal else None,
        "posts": posts,
        "post_total": posts.count(),
        "status_counts": posts.values("status").annotate(n=Count("id")).order_by("status"),
        "scheduled": ScheduledPost.objects.filter(business=campaign.business).order_by("scheduled_on", "id"),
        "results": results,
        "totals": {k.removesuffix("__sum"): v or 0 for k, v in totals_raw.items()},
        "form": form,
    }
    # An invalid form re-renders here with its errors (status 200).
    return render(request, "web/campaign_report.html", context)
