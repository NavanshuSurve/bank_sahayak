from django.urls import path

from .views import approval_summary, chat

urlpatterns = [
    path("chat/", chat, name="ai-chat"),
    path("approval-summary/", approval_summary, name="ai-approval-summary"),
]