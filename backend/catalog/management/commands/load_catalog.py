"""catalog.json 의 아티스트·앨범을 DB에 넣는다. 여러 번 실행해도 같은 결과(멱등).

python manage.py load_catalog [--path 다른/catalog.json]

카탈로그에서 빠진 앨범은 지우지 않는다: 사용자의 별점·리뷰가 그 앨범을 가리키고 있을 수 있다.
"""
import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from catalog.models import Album, Artist


class Command(BaseCommand):
    help = 'catalog.json 의 아티스트와 앨범을 DB에 적재한다'

    def add_arguments(self, parser):
        parser.add_argument('--path', type=Path, default=settings.CATALOG_JSON)

    @transaction.atomic
    def handle(self, *args, path, **options):
        if not path.exists():
            raise CommandError(f'카탈로그 파일이 없습니다: {path}')
        data = json.loads(path.read_text(encoding='utf8'))
        artists = [Artist(id=a['id'], name=a['name']) for a in data['artists']]
        Artist.objects.bulk_create(artists, update_conflicts=True, unique_fields=['id'], update_fields=['name'])
        albums = [Album(id=a['id'], title=a['title'], year=a.get('year'), primary_genre=a.get('primaryGenre') or '')
                  for a in data['albums']]
        Album.objects.bulk_create(albums, update_conflicts=True, unique_fields=['id'],
                                  update_fields=['title', 'year', 'primary_genre'])
        known = {a.id for a in artists}
        links = Album.artists.through
        links.objects.filter(album_id__in=[a.id for a in albums]).delete()
        links.objects.bulk_create([links(album_id=a['id'], artist_id=artist_id)
                                   for a in data['albums'] for artist_id in a['artistIds'] if artist_id in known])
        self.stdout.write(self.style.SUCCESS(f'아티스트 {len(artists)}명, 앨범 {len(albums)}장 적재'))
