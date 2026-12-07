from django.urls import path

from . import views

urlpatterns = [
    path("cards/me/", views.card_list, name="card-list"),
    path("cards/<str:card_id>/", views.card_detail, name="card-detail"),
    path("cards/<str:card_id>/block/", views.card_block, name="card-block"),
    path("cards/<str:card_id>/unblock/", views.card_unblock, name="card-unblock"),
]
