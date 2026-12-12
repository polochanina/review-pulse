"""Agent endpoints: chat agent, reports, reply drafts, and read APIs for the dashboard."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from reviewpulse import analytics, generated, prompt_settings, review_edits
from reviewpulse.db import Location, ReplyDraft, Report, session_scope
from reviewpulse.models import (
    ApprovePostRequest,
    ApproveReplyRequest,
    ChatRequest,
    ChatResponse,
    DisputeStatusRequest,
    PostRequest,
    PromptUpdate,
    ReplyDraftOut,
    ReportOut,
    ReportRequest,
    ReviewUpdate,
)
from reviewpulse.pdf import report_to_pdf
from reviewpulse.services.agent import disputes, graph, posts, replies, report
from reviewpulse.services.deps import not_in_public_demo

router = APIRouter(tags=["agent"])


def _bad_input(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except (analytics.ToolInputError, KeyError) as e:
        raise HTTPException(400, str(e)) from e


# ------------------------------------------------------------ agent


@router.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest) -> ChatResponse:
    return graph.chat(req.message, req.thread_id, location_key=req.location_key)


# ------------------------------------------------------------ analytics (dashboard)


@router.get("/locations")
def locations() -> list[dict]:
    with session_scope() as s:
        return analytics.list_locations(s)


@router.get("/locations/{key}/stats")
def stats(key: str, days: int = 90) -> dict:
    with session_scope() as s:
        return _bad_input(analytics.location_stats, s, key, days)


@router.get("/locations/{key}/brief")
def brief(key: str, days: int = 30) -> dict:
    with session_scope() as s:
        return _bad_input(analytics.location_brief, s, key, days)


@router.get("/locations/{key}/trend")
def trend(key: str, months: int = 12, aspect: str | None = None) -> list[dict]:
    with session_scope() as s:
        return _bad_input(analytics.rating_trend, s, key, months, aspect)


@router.get("/compare")
def compare(days: int = 90, aspect: str | None = None) -> list[dict]:
    with session_scope() as s:
        return _bad_input(analytics.compare_locations, s, days, aspect)


@router.get("/reviews")
def reviews(
    location_key: str | None = None,
    aspect: str | None = None,
    sentiment: str | None = None,
    days: int | None = None,
    needs_reply: bool | None = None,
    limit: int = 25,
) -> list[dict]:
    with session_scope() as s:
        return _bad_input(
            analytics.search_reviews, s, location_key, aspect, sentiment, days, None, None, None, needs_reply, limit
        )


@router.get("/reviews/table")
def review_table() -> list[dict]:
    with session_scope() as s:
        return analytics.review_table(s)


@router.patch("/reviews/{review_id}", dependencies=[Depends(not_in_public_demo)])
def update_review(review_id: str, req: ReviewUpdate) -> dict:
    try:
        with session_scope() as s:
            review_edits.update_review(s, review_id, req)
    except KeyError as e:
        raise HTTPException(404, str(e)) from e
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    return {"status": "ok"}


# ------------------------------------------------------------ suspicious reviews


@router.get("/locations/{key}/inbox")
def inbox(key: str, limit: int = 25) -> list[dict]:
    with session_scope() as s:
        return _bad_input(analytics.inbox, s, key, limit)


@router.get("/locations/{key}/suspects")
def suspects(key: str, include: str | None = None) -> list[dict]:
    with session_scope() as s:
        return _bad_input(analytics.suspects, s, key, include)


@router.post("/reviews/{review_id}/dispute")
def assess_dispute(review_id: str) -> dict:
    _bad_input(disputes.assess_review, review_id)
    return {"status": "ok"}


@router.post("/reviews/{review_id}/dispute/status")
def dispute_status(review_id: str, req: DisputeStatusRequest) -> dict:
    _bad_input(disputes.set_status, review_id, req.status, req.request_text)
    return {"status": "ok"}


@router.get("/locations/{key}/generated-reviews")
def generated_reviews(key: str) -> list[dict]:
    with session_scope() as s:
        return _bad_input(analytics.generated_reviews, s, key)


@router.post("/generated-reviews/{review_id}/status")
def generated_status(review_id: str, req: DisputeStatusRequest) -> dict:
    _bad_input(generated.set_generated_status, review_id, req.status)
    return {"status": "ok"}


# ------------------------------------------------------------ editable prompts


@router.get("/locations/{key}/prompts/{kind}")
def get_prompt(key: str, kind: prompt_settings.Kind) -> dict:
    with session_scope() as s:
        text, custom = _bad_input(prompt_settings.get_instructions, s, key, kind)
    return {"instructions": text, "is_custom": custom, "locked_rules": prompt_settings.locked_rules(key, kind)}


@router.put("/locations/{key}/prompts/{kind}")
def save_prompt(key: str, kind: prompt_settings.Kind, req: PromptUpdate) -> dict:
    with session_scope() as s:
        _bad_input(prompt_settings.save_instructions, s, key, kind, req.instructions)
    return {"status": "ok"}


@router.delete("/locations/{key}/prompts/{kind}")
def reset_prompt(key: str, kind: prompt_settings.Kind) -> dict:
    with session_scope() as s:
        _bad_input(prompt_settings.reset_instructions, s, key, kind)
    return {"status": "ok"}


# ------------------------------------------------------------ social posts


@router.post("/posts")
def create_post(req: PostRequest) -> dict:
    return _bad_input(posts.create_post, req.location_key)


@router.get("/posts")
def list_posts(location_key: str) -> list[dict]:
    return posts.list_posts(location_key)


@router.post("/posts/{post_id}/approve")
def approve_post(post_id: int, req: ApprovePostRequest) -> dict:
    return _bad_input(posts.approve_post, post_id, req.text, req.scheduled_for)


# ------------------------------------------------------------ reports


def _report_out(r: Report) -> ReportOut:
    return ReportOut(
        id=r.id,
        location_key=r.location.key,
        period_start=r.period_start,
        period_end=r.period_end,
        content_md=r.content_md,
        check_passed=r.check_passed,
        unsupported_numbers=r.unsupported_numbers or [],
        created_at=r.created_at,
    )


@router.post("/reports", response_model=ReportOut)
def create_report(req: ReportRequest) -> ReportOut:
    result = _bad_input(report.generate_report, req.location_key, req.days)
    with session_scope() as s:
        r = s.get(Report, result["report_id"], options=[selectinload(Report.location)])
        return _report_out(r)


@router.get("/reports", response_model=list[ReportOut])
def list_reports(location_key: str | None = None) -> list[ReportOut]:
    with session_scope() as s:
        q = select(Report).options(selectinload(Report.location)).order_by(Report.created_at.desc())
        if location_key:
            q = q.join(Location).where(Location.key == location_key)
        return [_report_out(r) for r in s.scalars(q.limit(20))]


def _report_or_404(s, report_id: int) -> Report:
    r = s.get(Report, report_id, options=[selectinload(Report.location)])
    if r is None:
        raise HTTPException(404, f"report {report_id} not found")
    return r


@router.get("/reports/{report_id}/pdf")
def report_pdf(report_id: int) -> Response:
    with session_scope() as s:
        r = _report_or_404(s, report_id)
        start, end = r.period_start.date(), r.period_end.date()
        warning = None
        if not r.check_passed:
            warning = f"Check before sending: these numbers were not found in the data: {r.unsupported_numbers}"
        pdf = report_to_pdf(r.content_md, f"{r.location.name}: {start} to {end}", warning)
        filename = f"report-{r.location.key}-{end}.pdf"
    return Response(
        pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )


# ------------------------------------------------------------ replies (human in the loop)


def _draft_out(d: ReplyDraft) -> ReplyDraftOut:
    return ReplyDraftOut(id=d.id, review_id=d.review_id, draft=d.draft, status=d.status, final_text=d.final_text)


@router.post("/reviews/{review_id}/draft", response_model=ReplyDraftOut)
def create_draft(review_id: str) -> ReplyDraftOut:
    return _draft_out(_bad_input(replies.draft_reply, review_id))


@router.get("/drafts", response_model=list[ReplyDraftOut])
def list_drafts(status: str | None = None) -> list[ReplyDraftOut]:
    with session_scope() as s:
        q = select(ReplyDraft).order_by(ReplyDraft.id.desc())
        if status:
            q = q.where(ReplyDraft.status == status)
        return [_draft_out(d) for d in s.scalars(q.limit(100))]


@router.post("/drafts/{draft_id}/approve", response_model=ReplyDraftOut)
def approve_draft(draft_id: int, req: ApproveReplyRequest) -> ReplyDraftOut:
    return _draft_out(_bad_input(replies.approve, draft_id, req.final_text))
