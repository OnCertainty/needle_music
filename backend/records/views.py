"""별점·리뷰 API. 모든 조회와 수정은 로그인한 사용자 본인의 기록으로만 범위를 좁힌다.

남의 기록 아이디를 넣어도 '없는 것'(404)으로 답한다: 그 기록이 있는지조차 알려 주지 않는다.
"""
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from django.utils.dateparse import parse_date
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from catalog.models import Album
from .models import Rating, Review
from .serializers import RatingSerializer, ReviewSerializer


class MyRatingsView(generics.ListAPIView):
    """내 별점 전체"""
    serializer_class = RatingSerializer
    pagination_class = None

    def get_queryset(self):
        return Rating.objects.filter(user=self.request.user)


class AlbumRatingView(APIView):
    """앨범 하나에 대한 내 별점: 조회(GET), 저장·수정(PUT), 삭제(DELETE)"""

    def get_object(self, album_id):
        return get_object_or_404(Rating, user=self.request.user, album_id=album_id)

    @extend_schema(responses={200: RatingSerializer})
    def get(self, request, album_id):
        return Response(RatingSerializer(self.get_object(album_id)).data)

    @extend_schema(request=RatingSerializer, responses={200: RatingSerializer, 201: RatingSerializer})
    def put(self, request, album_id):
        album = get_object_or_404(Album, id=album_id)
        s = RatingSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        half_stars = int(s.validated_data['score'] * 2)
        try:
            # 같은 사람이 같은 앨범에 동시에 두 번 저장해도 UniqueConstraint 덕분에 행은 하나뿐이다
            with transaction.atomic():
                rating, created = Rating.objects.update_or_create(user=request.user, album=album,
                                                                  defaults={'half_stars': half_stars})
        except IntegrityError:
            rating, created = Rating.objects.get(user=request.user, album=album), False
            rating.half_stars = half_stars
            rating.save(update_fields=['half_stars', 'updated_at'])
        return Response(RatingSerializer(rating).data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

    @extend_schema(responses={204: None})
    def delete(self, request, album_id):
        self.get_object(album_id).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(parameters=[
    OpenApiParameter('date', str, description='이 날짜(YYYY-MM-DD, 서울 시간)에 들은 기록만'),
    OpenApiParameter('album', str, description='이 앨범의 기록만'),
])
class MyReviewsView(generics.ListCreateAPIView):
    """내 리뷰 목록(최근 감상 순)과 새 리뷰 쓰기"""
    serializer_class = ReviewSerializer
    pagination_class = None

    def get_queryset(self):
        qs = Review.objects.filter(user=self.request.user)
        if (date := self.request.query_params.get('date')) is not None:
            day = parse_date(date)
            if day is None:
                raise ValidationError({'date': '날짜는 YYYY-MM-DD 형식이어야 해요.'})
            qs = qs.filter(listened_at__date=day)
        if album := self.request.query_params.get('album'):
            qs = qs.filter(album_id=album)
        return qs

    def perform_create(self, serializer):
        try:
            with transaction.atomic():
                serializer.save(user=self.request.user)
        except IntegrityError:
            raise ValidationError({'id': ['이미 있는 리뷰 아이디예요.']})


class ReviewDetailView(generics.RetrieveUpdateDestroyAPIView):
    """내 리뷰 하나: 조회, 내용·날짜 수정(PATCH), 삭제"""
    serializer_class = ReviewSerializer
    http_method_names = ['get', 'patch', 'delete', 'head', 'options']

    def get_queryset(self):
        return Review.objects.filter(user=self.request.user)
