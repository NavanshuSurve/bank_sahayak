
from django.urls import path
from . import views

urlpatterns = [
    path("transcribe/", views.voice_transcribe, name="voice-transcribe"),
    path("chat/", views.voice_chat, name="voice-chat"),
    path("speak/", views.voice_speak, name="voice-speak"),
]
