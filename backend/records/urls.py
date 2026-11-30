from django.urls import path

from . import views

urlpatterns = [
    path('me/ratings/', views.MyRatingsView.as_view()),
    path('albums/<str:album_id>/rating/', views.AlbumRatingView.as_view()),
    path('me/reviews/', views.MyReviewsView.as_view()),
    path('me/reviews/<uuid:pk>/', views.ReviewDetailView.as_view()),
]
