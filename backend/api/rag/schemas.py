from typing import Annotated, Literal
import re
from pydantic import BaseModel, ConfigDict, Field

Text = Annotated[str, Field(min_length=1, max_length=600)]


LOOKALIKES = str.maketrans({"\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2014": "-", "\u2212": "-",
                            "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u00a0": " ", "\u202f": " "})


def _plain(text):
    return " ".join(text.translate(LOOKALIKES).split()).casefold()


def quoted_in(quote, passage):
    """True when the quote is copied from the passage. Models print look-alike hyphens and quotes, and
    join two excerpts with "..."; each excerpt must still be verbatim."""
    parts = [p.strip(" .") for p in re.split(r"\.\.\.|\u2026", _plain(quote))]
    parts = [p for p in parts if p]
    return bool(parts) and all(p in _plain(passage) for p in parts)


def numbers(text):
    """Numbers by value, so "$7" matches "$7.00" and "1000" matches "1,000"."""
    found = set()
    for n in re.findall(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?", text):
        n = n.replace(",", "")
        found.add(n.rstrip("0").rstrip(".") if "." in n else n)
    return found


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Fact(StrictModel):
    claim: Text
    citation_id: str
    quote: Annotated[str, Field(min_length=10, max_length=600)]


class Idea(StrictModel):
    title: Annotated[str, Field(min_length=1, max_length=160)]
    rationale: Text
    audience: Text
    supporting_facts: Annotated[list[Fact], Field(min_length=1, max_length=4)]
    proposed_actions: Annotated[list[Text], Field(min_length=1, max_length=5)]
    assumptions: Annotated[list[Text], Field(max_length=5)]
    success_metrics: Annotated[list[Text], Field(min_length=1, max_length=4)]
    risks: Annotated[list[Text], Field(max_length=4)]


class Answer(StrictModel):
    status: Literal["ready", "needs_information"]
    conflicts: Annotated[list[Text], Field(max_length=4)]
    ideas: Annotated[list[Idea], Field(max_length=3)]
    missing_information: Annotated[list[Text], Field(max_length=6)]


class Observation(StrictModel):
    channel: Annotated[str, Field(min_length=1, max_length=40)]
    metric: Literal["impressions", "clicks", "leads", "members"]
    value: Annotated[int, Field(ge=0)]
    source: Annotated[str, Field(min_length=1, max_length=20)]


class RecommendationAnswer(Answer):
    observations: Annotated[list[Observation], Field(min_length=1, max_length=6)]


def validate_answer(raw, evidence, context=None, recommendation=False):
    answer = (RecommendationAnswer if recommendation else Answer).model_validate_json(raw)
    if recommendation:
        rows = {(row["channel"], row["source"]): row for row in (context or {}).get("results", [])}
        for observation in answer.observations:
            row = rows.get((observation.channel, observation.source))
            if not row or row.get(observation.metric) != observation.value:
                raise ValueError("Performance observations must exactly match a supplied channel, source, metric and value.")
    if answer.status == "ready" and not answer.ideas:
        raise ValueError("A ready response needs at least one idea.")
    if answer.status == "needs_information" and (answer.ideas or not answer.missing_information):
        raise ValueError("An insufficient-evidence response needs questions and no ideas.")
    if answer.conflicts:
        # A model may identify a conflict yet still mark its proposal ready. Fail closed.
        answer.status = "needs_information"
        answer.ideas = []
        if not answer.missing_information:
            answer.missing_information = ["Please resolve this conflict before generating: " + item for item in answer.conflicts]
    sources = {item["citation_id"]: item["text"] for item in evidence}
    public_numbers = numbers(" ".join(sources.values()))
    if context:
        public_numbers |= numbers(str(context.get("business", {})) + str(context.get("products", [])))
    allowed = numbers(str((context or {}).get("goal", {})) + str((context or {}).get("results", [])))
    kept, problem = [], None
    for idea in answer.ideas:
        for action in idea.proposed_actions:
            for quoted in re.findall(r'"([^"\n]+)"|\'([^\'\n]+)\'|“([^”\n]+)”', action):
                if numbers(" ".join(quoted)) - public_numbers:
                    raise ValueError("Quoted public copy contains unsupported numbers or offer terms; remove them.")
        # Drop unverifiable lines rather than the whole answer; an idea needs one verified fact and one metric left.
        metrics = [m for m in idea.success_metrics if context is None or not numbers(m) - allowed]
        if len(metrics) < len(idea.success_metrics):
            problem = problem or "Do not invent numeric success thresholds; use the supplied goal and result values."
        facts = []
        for fact in idea.supporting_facts:
            if fact.citation_id not in sources or not quoted_in(fact.quote, sources[fact.citation_id]):
                problem = problem or "Each fact must cite a supplied passage and quote it exactly."
            elif numbers(fact.claim) - numbers(fact.quote):
                problem = problem or "Numbers in factual claims must occur in the quoted evidence."
            else:
                facts.append(fact)
        if facts and metrics:
            idea.supporting_facts, idea.success_metrics = facts, metrics
            kept.append(idea)
    if answer.ideas and not kept:
        raise ValueError(problem)
    answer.ideas = kept
    return answer.model_dump()


# ---------------------------------------------------------------------------
# AI post drafting (kind="content")
# ---------------------------------------------------------------------------
Platform = Literal["Instagram", "Facebook", "LinkedIn"]

PLATFORM_LIMITS = {
    # chars, max hashtags. Instagram allows 30 tags; we cap lower to keep copy readable.
    "Instagram": (2200, 8),
    "Facebook": (2000, 3),
    "LinkedIn": (3000, 3),
}

# Claims small businesses must not make in organic posts without substantiation.
RISKY = [
    (r"\bguarantee(?:d|s)?\b", "a guarantee"),
    (r"\b(?:lose|losing|lost)\s+(?:weight|\d+\s*(?:lb|lbs|pounds|kg|kilos))\b", "a weight-loss promise"),
    (r"\b(?:cure|cures|cured|heal|heals|treat|treats)\b", "a medical claim"),
    (r"(?:#\s?1\b|\bnumber one\b|\bbest\s+in\s+(?:town|the city|the area|the state|the country)\b)", "an unverifiable superlative"),
    (r"\b100\s?%", "an absolute claim"),
    (r"\brisk[- ]free\b|\bno risk\b", "a risk-free claim"),
    (r"\bclinically\s+(?:proven|tested)\b", "a clinical claim"),
]


class Post(StrictModel):
    platform: Platform
    topic: Annotated[str, Field(min_length=1, max_length=120)]
    caption: Annotated[str, Field(min_length=20, max_length=3000)]
    # Three alternative opening lines; the caption starts with the first. Owners pick the one they like.
    hooks: Annotated[list[Annotated[str, Field(min_length=3, max_length=125)]], Field(min_length=3, max_length=3)]
    call_to_action: Annotated[str, Field(min_length=1, max_length=120)]
    hashtags: Annotated[list[Annotated[str, Field(pattern=r"^#[A-Za-z0-9_]{1,50}$")]], Field(max_length=8)]
    image_idea: Annotated[str, Field(min_length=1, max_length=300)]
    supporting_facts: Annotated[list[Fact], Field(min_length=1, max_length=3)]


class ContentAnswer(StrictModel):
    status: Literal["ready", "needs_information"]
    conflicts: Annotated[list[Text], Field(max_length=4)]
    posts: Annotated[list[Post], Field(max_length=6)]
    missing_information: Annotated[list[Text], Field(max_length=6)]


def validate_posts(raw, evidence, context):
    """Fail closed: a draft is rejected unless every fact is quoted from a supplied passage,
    every number/price/link in public copy exists in the owner's documents or profile, the
    platform is one the goal allows, and no risky claim appears."""
    answer = ContentAnswer.model_validate_json(raw)
    if answer.status == "ready" and not answer.posts:
        raise ValueError("A ready response needs at least one post.")
    if answer.status == "needs_information" and (answer.posts or not answer.missing_information):
        raise ValueError("An insufficient-evidence response needs questions and no posts.")
    if answer.conflicts:
        answer.status = "needs_information"
        answer.posts = []
        if not answer.missing_information:
            answer.missing_information = ["Please resolve this conflict before drafting posts: " + c for c in answer.conflicts]
    sources = {item["citation_id"]: item["text"] for item in evidence}
    links = lambda text: set(re.findall(r"(?:https?://|www\.)\S+|\b[a-z0-9-]+\.(?:com|org|net|io|co|us)(?:/\S*)?", text, re.I))
    allowed_text = " ".join(sources.values()) + str(context.get("business", {})) + str(context.get("products", []))
    allowed_numbers, allowed_links = numbers(allowed_text), {l.lower().rstrip(".,)") for l in links(allowed_text)}
    channels = set(context.get("goal", {}).get("channels") or [])
    for post in answer.posts:
        if channels and post.platform not in channels:
            raise ValueError(f"{post.platform} is not one of the goal's channels.")
        max_chars, max_tags = PLATFORM_LIMITS[post.platform]
        if len(post.caption) > max_chars:
            raise ValueError(f"The {post.platform} caption is too long.")
        if len(post.hashtags) > max_tags:
            raise ValueError(f"Use at most {max_tags} hashtags on {post.platform}.")
        public = " ".join([post.caption, post.call_to_action, " ".join(post.hashtags), " ".join(post.hooks)])
        if numbers(public) - allowed_numbers:
            raise ValueError("Public copy contains numbers, prices or dates that are not in your documents; remove them.")
        if {l.lower().rstrip(".,)") for l in links(public)} - allowed_links:
            raise ValueError("Public copy contains a link that is not in your documents; remove it.")
        for pattern, label in RISKY:
            if re.search(pattern, public, re.I):
                raise ValueError(f"Public copy contains {label}; remove it.")
        for fact in post.supporting_facts:
            if fact.citation_id not in sources or not quoted_in(fact.quote, sources[fact.citation_id]):
                raise ValueError("Each fact must cite a supplied passage and quote it exactly.")
            if numbers(fact.claim) - numbers(fact.quote):
                raise ValueError("Numbers in factual claims must occur in the quoted evidence.")
    return answer.model_dump()
