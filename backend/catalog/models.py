"""카탈로그: 앱의 catalog.json 과 같은 아이디를 쓴다.

화면은 지금처럼 catalog.json 을 직접 읽는다. 서버에 앨범을 넣어 두는 이유는
없는 앨범에 별점을 남기지 못하게 외래 키로 막기 위해서다.
"""
from django.db import models


class Artist(models.Model):
    id = models.CharField(primary_key=True, max_length=64)
    name = models.CharField(max_length=300)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class Album(models.Model):
    id = models.CharField(primary_key=True, max_length=64)
    title = models.CharField(max_length=500)
    year = models.PositiveSmallIntegerField(null=True, blank=True)
    primary_genre = models.CharField(max_length=100, blank=True)
    artists = models.ManyToManyField(Artist, related_name='albums')

    class Meta:
        ordering = ['title']

    def __str__(self):
        return self.title
