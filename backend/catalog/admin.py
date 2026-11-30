from django.contrib import admin

from .models import Album, Artist


@admin.register(Artist)
class ArtistAdmin(admin.ModelAdmin):
    search_fields = ['name']


@admin.register(Album)
class AlbumAdmin(admin.ModelAdmin):
    list_display = ['title', 'year', 'primary_genre']
    search_fields = ['title', 'artists__name']
    list_filter = ['primary_genre']
