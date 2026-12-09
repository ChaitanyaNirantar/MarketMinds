"""CSV exports of the signed-in business's posts and channel results.

Every query is scoped to the caller's own business, so one owner's data never
appears in another owner's file. Session authentication is accepted alongside
tokens so the server-rendered report pages can link straight to these files.
"""
import csv

from django.http import HttpResponse
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.decorators import api_view, authentication_classes

from .models import ChannelResult, ContentItem
from .views import business_of

FORMULA_PREFIXES = ("=", "+", "-", "@")

POST_COLUMNS = ["campaign", "week", "platform", "topic", "format", "phase", "status", "caption", "cta", "hashtags"]
RESULT_COLUMNS = ["campaign", "channel", "impressions", "clicks", "leads", "members", "source"]


def safe_cell(value):
    """Stop spreadsheet apps from running a cell as a formula (CSV injection)."""
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        return "'" + value
    return value


def csv_response(filename, header, rows):
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    writer = csv.writer(response)
    writer.writerow(header)
    for row in rows:
        writer.writerow([safe_cell(value) for value in row])
    return response


@api_view(["GET"])
@authentication_classes([TokenAuthentication, SessionAuthentication])
def posts_csv(request):
    posts = (ContentItem.objects.filter(campaign__business=business_of(request))
             .select_related("campaign").order_by("campaign__name", "week", "id"))
    rows = ([p.campaign.name, p.week, p.platform, p.topic, p.format, p.phase, p.status,
             p.caption, p.cta, " ".join(p.hashtags or [])] for p in posts)
    return csv_response("posts.csv", POST_COLUMNS, rows)


@api_view(["GET"])
@authentication_classes([TokenAuthentication, SessionAuthentication])
def results_csv(request):
    results = (ChannelResult.objects.filter(campaign__business=business_of(request))
               .select_related("campaign").order_by("campaign__name", "channel"))
    rows = ([r.campaign.name, r.channel, r.impressions, r.clicks, r.leads, r.members, r.source]
            for r in results)
    return csv_response("results.csv", RESULT_COLUMNS, rows)
