from decimal import Decimal

from rest_framework import serializers

from catalog.models import Album
from .models import Rating, Review


class RatingSerializer(serializers.ModelSerializer):
    albumId = serializers.CharField(source='album_id', read_only=True)
    score = serializers.DecimalField(max_digits=2, decimal_places=1, min_value=Decimal('0.5'), max_value=Decimal('5'),
                                     coerce_to_string=False)
    updatedAt = serializers.DateTimeField(source='updated_at', read_only=True)

    class Meta:
        model = Rating
        fields = ['albumId', 'score', 'updatedAt']

    def validate_score(self, value):
        if (value * 2) % 1:
            raise serializers.ValidationError('별점은 0.5 단위로만 줄 수 있어요.')
        return value

    def to_representation(self, instance):
        return {'albumId': instance.album_id, 'score': instance.score, 'updatedAt': instance.updated_at}


class ReviewSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(required=False)
    albumId = serializers.PrimaryKeyRelatedField(source='album', queryset=Album.objects.all(),
                                                 error_messages={'does_not_exist': '카탈로그에 없는 앨범이에요.'})
    text = serializers.CharField(max_length=5000, trim_whitespace=True,
                                 error_messages={'blank': '리뷰 내용을 입력해 주세요.'})
    date = serializers.DateTimeField(source='listened_at')
    createdAt = serializers.DateTimeField(source='created_at', read_only=True)
    updatedAt = serializers.DateTimeField(source='updated_at', read_only=True)

    class Meta:
        model = Review
        fields = ['id', 'albumId', 'text', 'date', 'createdAt', 'updatedAt']

    def validate_id(self, value):
        # 아이디는 처음 만들 때만 정할 수 있다
        if self.instance is not None and value != self.instance.id:
            raise serializers.ValidationError('리뷰 아이디는 바꿀 수 없어요.')
        if self.instance is None and Review.objects.filter(id=value).exists():
            raise serializers.ValidationError('이미 있는 리뷰 아이디예요.')
        return value

    def validate_albumId(self, album):
        if self.instance is not None and album != self.instance.album:
            raise serializers.ValidationError('리뷰의 앨범은 바꿀 수 없어요.')
        return album
