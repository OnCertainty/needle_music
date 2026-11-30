from django.contrib import admin

from .models import Rating, Review


@admin.register(Rating)
class RatingAdmin(admin.ModelAdmin):
    list_display = ['user', 'album', 'score', 'updated_at']
    list_filter = ['half_stars']
    raw_id_fields = ['album']


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ['user', 'album', 'listened_at']
    raw_id_fields = ['album']
