"""개인 기록: 앨범 별점과 감상 리뷰. 모든 행은 한 사용자의 것이다."""
import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q

from catalog.models import Album


class Rating(models.Model):
    """앨범 별점. 0.5~5.0, 0.5 단위.

    실수(4.5) 대신 반 별 개수(9)를 정수로 저장해, 범위와 0.5 단위를 DB 제약 하나로 지킨다.
    한 사람은 앨범마다 별점이 하나뿐이다(동시에 두 번 저장해도 DB가 막는다).
    """
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='ratings')
    album = models.ForeignKey(Album, on_delete=models.PROTECT, related_name='ratings')
    half_stars = models.PositiveSmallIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['user', 'album'], name='one_rating_per_user_album'),
            models.CheckConstraint(condition=Q(half_stars__gte=1, half_stars__lte=10), name='rating_half_stars_1_to_10'),
        ]
        ordering = ['-updated_at']

    @property
    def score(self):
        return self.half_stars / 2

    def __str__(self):
        return f'{self.user} · {self.album_id} · {self.score}'


class Review(models.Model):
    """감상 리뷰. 같은 앨범에 여러 번 남길 수 있다.

    아이디는 화면이 만든 UUID를 그대로 쓸 수 있다(오프라인에서 쓴 기록을 나중에 올릴 때 같은 기록임을 알기 위해).
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='reviews')
    album = models.ForeignKey(Album, on_delete=models.PROTECT, related_name='reviews')
    text = models.TextField(max_length=5000)
    listened_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=~Q(text=''), name='review_text_not_empty')]
        indexes = [models.Index(fields=['user', 'listened_at'])]
        ordering = ['-listened_at']

    def __str__(self):
        return f'{self.user} · {self.album_id} · {self.listened_at:%Y-%m-%d}'
