"""Mentors' routes (student maintenance S7a, 2026-10-31): the Mentors page and its staff actions. The
invite itself is `POST admin/invitations/` with `audience='mentor'` (`views_admin/mentors.py`).
S7b (2026-11-01): the scholar file's Mentoring tab and the student's own (`scholarship/bursary/mentoring/`).
S7d (2026-11-01): a staff member added as a mentor (`admin/mentors/staff/`).
Team tables T2 (2026-11-03): Team -> Admins / Reviewers -> Add and Remove from (`admin/team/<table>/`,
`admin/team/<table>/candidates/`) — the Team page's routes live beside the mentors' (Mentors joins Team in T3).
Team tables T4 (2026-11-03): Team -> Emails -> Admin emails (`admin/admin-emails/`, read-only).
Invitations I4 (2026-11-08): a mentor's gifts (`admin/mentors/<id>/gifts/`), routed BEFORE `<action>/`.
S6d (2026-12-09): a mentor-only login's switches (`admin/mentors/<id>/switches/`), routed BEFORE `<action>/` too.
TD-965 A2 follow-up (owner, 12 Dec 2026): the Invitations page's Mentor Resend and Cancel get their own routes
(`admin/mentors/<id>/resend/`, `/revoke/`, Invitations Change), routed BEFORE `<action>/`, which keeps the Team
page's actions (Team Change). The URLs the web calls are unchanged.

Kept apart from `urls.py`, which sits at the 600-line standard. Like `urls_letters.py`, NOT an
`include()`: `urls.py` ADDS this list to its own `urlpatterns`, so every route is a top-level route
of the scholarship urlconf, spelt in full — exactly as the route walks read them.
"""
from django.urls import path

from .views_admin import (
    AdminMentorActionView, AdminMentorGiftsView, AdminMentorInvitationActionView, AdminMentorView, AdminMentorsView,
    AdminMentorSwitchesView,
    AdminScholarMentoringActionView, AdminScholarMentoringSessionsView, AdminScholarMentoringView,
    AdminStaffMentorsView, AdminTeamCandidatesView, AdminTeamAdminEmailsView, AdminTeamTableView,
)
from .views_bursary import BursaryMentoringView

urlpatterns = [
    path('admin/mentors/', AdminMentorsView.as_view()),
    path('admin/mentors/staff/', AdminStaffMentorsView.as_view()),
    path('admin/mentors/<int:pk>/', AdminMentorView.as_view()),
    path('admin/mentors/<int:pk>/gifts/', AdminMentorGiftsView.as_view()),
    path('admin/mentors/<int:pk>/switches/', AdminMentorSwitchesView.as_view()),
    # TD-965 A2 follow-up: the Invitations page's Mentor Resend / Cancel (Invitations Change), before `<action>/`.
    path('admin/mentors/<int:pk>/resend/', AdminMentorInvitationActionView.as_view(), {'action': 'resend'}),
    path('admin/mentors/<int:pk>/revoke/', AdminMentorInvitationActionView.as_view(), {'action': 'revoke'}),
    path('admin/mentors/<int:pk>/<str:action>/', AdminMentorActionView.as_view()),
    path('admin/scholarship/scholars/<int:pk>/mentoring/', AdminScholarMentoringView.as_view()),
    path('admin/scholarship/scholars/<int:pk>/mentoring/sessions/', AdminScholarMentoringSessionsView.as_view()),
    path('admin/scholarship/scholars/<int:pk>/mentoring/<str:action>/', AdminScholarMentoringActionView.as_view()),
    path('scholarship/bursary/mentoring/', BursaryMentoringView.as_view()),
    path('admin/admin-emails/', AdminTeamAdminEmailsView.as_view()),   # T4: Team -> Emails -> Admin emails
    path('admin/team/<str:table>/', AdminTeamTableView.as_view()),
    path('admin/team/<str:table>/candidates/', AdminTeamCandidatesView.as_view()),
]
