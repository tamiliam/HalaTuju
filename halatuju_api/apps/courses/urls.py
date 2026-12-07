"""
URL patterns for the courses app.
"""
from django.urls import path
from . import health, views, views_offerings, views_stpm_quiz
from .views_admin import (
    AdminRoleView, AdminOrgsView, AdminSetPasswordView,
    PartnerDashboardView, PartnerStudentListView,
    PartnerStudentDetailView, PartnerStudentExportView,
    AdminCourseDataView, AdminCourseDataCheckView,
)
from .views_profile import AdminProfileView
from .views_staff import (AdminDeleteView, AdminInviteView, AdminListView, AdminResendView,
                          AdminRevokeView)
from .views_staff_list import StaffListView
from .views_waiting import WaitingToReplyView
from .views_referral_partners import AdminReferralPartnerDetailView, AdminReferralPartnerListView

urlpatterns = [
    # TD-047: unauthenticated, no data, no query — is the course data loaded?
    path('health/', health.health, name='health'),

    # Partner admin
    path('admin/role/', AdminRoleView.as_view(), name='admin-role'),
    path('admin/dashboard/', PartnerDashboardView.as_view(), name='partner-dashboard'),
    path('admin/students/', PartnerStudentListView.as_view(), name='partner-students'),
    path('admin/students/export/', PartnerStudentExportView.as_view(), name='partner-export'),
    path('admin/students/<str:user_id>/', PartnerStudentDetailView.as_view(), name='partner-student-detail'),
    path('admin/invite/', AdminInviteView.as_view(), name='admin-invite'),
    path('admin/set-password/', AdminSetPasswordView.as_view(), name='admin-set-password'),
    path('admin/orgs/', AdminOrgsView.as_view(), name='admin-orgs'),
    path('admin/referral-partners/', AdminReferralPartnerListView.as_view(),
         name='admin-referral-partners'),
    path('admin/referral-partners/<int:org_id>/', AdminReferralPartnerDetailView.as_view(),
         name='admin-referral-partner-detail'),
    path('admin/admins/', AdminListView.as_view(), name='admin-list'),
    path('admin/waiting-to-reply/', WaitingToReplyView.as_view(), name='admin-waiting-to-reply'),   # S6b-2c Q4
    path('admin/staff/', StaffListView.as_view(), name='admin-staff-list'),   # M1a: the Staff list
    path('admin/admins/<int:admin_id>/', AdminDeleteView.as_view(), name='admin-delete'),
    path('admin/admins/<int:admin_id>/revoke/', AdminRevokeView.as_view(), name='admin-revoke'),
    path('admin/admins/<int:admin_id>/resend/', AdminResendView.as_view(), name='admin-resend'),
    path('admin/profile/', AdminProfileView.as_view(), name='admin-profile'),
    path('admin/course-data/', AdminCourseDataView.as_view(), name='admin-course-data'),
    path('admin/course-data/check/', AdminCourseDataCheckView.as_view(), name='admin-course-data-check'),

    # Eligibility check (main engine endpoint)
    path('eligibility/check/', views.EligibilityCheckView.as_view(), name='eligibility-check'),

    # Ranking
    path('ranking/', views.RankingView.as_view(), name='ranking'),

    # Quiz
    path('quiz/questions/', views.QuizQuestionsView.as_view(), name='quiz-questions'),
    path('quiz/submit/', views.QuizSubmitView.as_view(), name='quiz-submit'),

    # Field taxonomy
    path('fields/', views.FieldListView.as_view(), name='field-list'),

    # Course catalog
    path('courses/search/', views.CourseSearchView.as_view(), name='course-search'),
    # Scholarship My Plans (2026-10-30): one pathway's institutions + their courses, unfiltered.
    path('courses/offerings/', views_offerings.PathwayOfferingsView.as_view(), name='course-offerings'),
    path('courses/', views.CourseListView.as_view(), name='course-list'),
    path('courses/<str:course_id>/', views.CourseDetailView.as_view(), name='course-detail'),

    # Institutions
    path('institutions/', views.InstitutionListView.as_view(), name='institution-list'),
    path('institutions/<str:institution_id>/', views.InstitutionDetailView.as_view(), name='institution-detail'),

    # User saved courses
    path('saved-courses/', views.SavedCoursesView.as_view(), name='saved-courses'),
    path('saved-courses/<str:course_id>/', views.SavedCourseDetailView.as_view(), name='saved-course-detail'),

    # User profile
    path('profile/', views.ProfileView.as_view(), name='profile'),
    path('profile/sync/', views.ProfileSyncView.as_view(), name='profile-sync'),
    path('profile/claim-nric/', views.NricClaimView.as_view(), name='profile-claim-nric'),
    # TD-254 — the two challenge doors that replaced `confirm: true`.
    path('profile/claim-nric/send-code/', views.NricClaimSendCodeView.as_view(),
         name='profile-claim-send-code'),
    path('profile/claim-nric/confirm-code/', views.NricClaimConfirmCodeView.as_view(),
         name='profile-claim-confirm-code'),
    path('profile/verify-email/send/', views.SendVerificationView.as_view(), name='verify-email-send'),
    path('profile/verify-email/<uuid:token>/', views.VerifyEmailView.as_view(), name='verify-email'),
    path('profile/verify-phone/send/', views.PhoneVerifyStartView.as_view(), name='verify-phone-send'),
    path('profile/verify-phone/check/', views.PhoneVerifyCheckView.as_view(), name='verify-phone-check'),

    # Admission outcomes
    path('outcomes/', views.OutcomeListView.as_view(), name='outcome-list'),
    path('outcomes/<int:outcome_id>/', views.OutcomeDetailView.as_view(), name='outcome-detail'),

    # Calculate endpoints (TD-002: server-side calculations)
    path('calculate/merit/', views.CalculateMeritView.as_view(), name='calculate-merit'),
    path('calculate/cgpa/', views.CalculateCgpaView.as_view(), name='calculate-cgpa'),
    path('calculate/pathways/', views.CalculatePathwaysView.as_view(), name='calculate-pathways'),

    # STPM quiz
    path('stpm/quiz/questions/', views_stpm_quiz.StpmQuizQuestionsView.as_view(), name='stpm-quiz-questions'),
    path('stpm/quiz/resolve/', views_stpm_quiz.StpmQuizResolveView.as_view(), name='stpm-quiz-resolve'),
    path('stpm/quiz/submit/', views_stpm_quiz.StpmQuizSubmitView.as_view(), name='stpm-quiz-submit'),

    # STPM eligibility
    path('stpm/eligibility/check/', views.StpmEligibilityCheckView.as_view(), name='stpm-eligibility-check'),
    path('stpm/ranking/', views.StpmRankingView.as_view(), name='stpm-ranking'),
    path('stpm/search/', views.StpmSearchView.as_view(), name='stpm-search'),
    path('stpm/courses/<str:course_id>/', views.StpmCourseDetailView.as_view(), name='stpm-course-detail'),
]
