"""TD-921 [H] (closes TD-780): "Allow more uploads" on a document slot, one route (GET the slots, POST a grant).

Kept apart from `urls.py`, which sits near the 600-line standard. Like `urls_notes.py`, NOT an `include()`:
`urls.py` ADDS this list to its own `urlpatterns`, so the route is a top-level route of the scholarship
urlconf, spelt in full, exactly as the route walks read it.
"""
from django.urls import path

from .views_admin import AdminAllowMoreUploadsView

urlpatterns = [
    path('admin/scholarship/applications/<int:pk>/documents/allow-more/', AdminAllowMoreUploadsView.as_view()),
]
