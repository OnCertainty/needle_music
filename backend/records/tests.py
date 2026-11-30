"""개인 기록 API 테스트: 인증, 검증(범위·0.5 단위·없는 앨범), 중복 방지, 권한(남의 기록)."""
import uuid

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from rest_framework.test import APIClient

from catalog.models import Album, Artist
from .models import Rating, Review

User = get_user_model()
PASSWORD = 'needle-test-pw-2026'


class RecordsTestBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        artist = Artist.objects.create(id='ar1', name='Test Artist')
        cls.album = Album.objects.create(id='al1', title='Album One', year=2021)
        cls.album2 = Album.objects.create(id='al2', title='Album Two')
        cls.album.artists.add(artist)
        cls.alice = User.objects.create_user('alice', password=PASSWORD)
        cls.bob = User.objects.create_user('bob', password=PASSWORD)

    def client_for(self, user):
        c = APIClient()
        c.force_authenticate(user)
        return c


class AuthTests(TestCase):
    def test_signup_login_me_logout(self):
        c = APIClient(enforce_csrf_checks=True)
        token = c.get('/api/auth/csrf/').json()['csrfToken']
        r = c.post('/api/auth/signup/', {'username': 'newbie', 'password': PASSWORD}, format='json', HTTP_X_CSRFTOKEN=token)
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(c.get('/api/auth/me/').json()['username'], 'newbie')
        self.assertNotEqual(User.objects.get(username='newbie').password, PASSWORD)  # 해시로 저장
        token = c.cookies['csrftoken'].value  # 로그인하면 토큰이 바뀐다
        self.assertEqual(c.post('/api/auth/logout/', HTTP_X_CSRFTOKEN=token).status_code, 204)
        self.assertEqual(c.get('/api/auth/me/').status_code, 403)
        r = c.post('/api/auth/login/', {'username': 'newbie', 'password': PASSWORD}, format='json',
                   HTTP_X_CSRFTOKEN=c.cookies['csrftoken'].value)
        self.assertEqual(r.status_code, 200)

    def test_csrf_required_for_session_writes(self):
        c = APIClient(enforce_csrf_checks=True)
        r = c.post('/api/auth/signup/', {'username': 'nocsrf', 'password': PASSWORD}, format='json')
        self.assertEqual(r.status_code, 403)
        self.assertFalse(User.objects.filter(username='nocsrf').exists())
        User.objects.create_user('victim', password=PASSWORD)
        r = c.post('/api/auth/login/', {'username': 'victim', 'password': PASSWORD}, format='json')
        self.assertEqual(r.status_code, 403)

    def test_signup_rejects_weak_password_and_duplicate_username(self):
        User.objects.create_user('taken', password=PASSWORD)
        c = APIClient()
        self.assertIn('password', c.post('/api/auth/signup/', {'username': 'weak', 'password': '12345678'}, format='json').json())
        self.assertIn('username', c.post('/api/auth/signup/', {'username': 'TAKEN', 'password': PASSWORD}, format='json').json())
        self.assertIn('username', c.post('/api/auth/signup/', {'username': 'a b', 'password': PASSWORD}, format='json').json())

    def test_wrong_password_gives_same_message_as_unknown_user(self):
        User.objects.create_user('real', password=PASSWORD)
        c = APIClient()
        wrong = c.post('/api/auth/login/', {'username': 'real', 'password': 'nope-nope-1'}, format='json')
        unknown = c.post('/api/auth/login/', {'username': 'ghost', 'password': 'nope-nope-1'}, format='json')
        self.assertEqual(wrong.status_code, 400)
        self.assertEqual(wrong.json(), unknown.json())

    def test_records_need_login(self):
        c = APIClient()
        for method, url in [('get', '/api/me/ratings/'), ('put', '/api/albums/al1/rating/'), ('get', '/api/me/reviews/'),
                            ('post', '/api/me/reviews/')]:
            self.assertEqual(getattr(c, method)(url, {}, format='json').status_code, 403, url)


class RatingTests(RecordsTestBase):
    def test_put_creates_then_updates_single_row(self):
        c = self.client_for(self.alice)
        r = c.put('/api/albums/al1/rating/', {'score': 4.5}, format='json')
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()['score'], 4.5)
        r = c.put('/api/albums/al1/rating/', {'score': 3}, format='json')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Rating.objects.filter(user=self.alice, album=self.album).count(), 1)
        self.assertEqual(c.get('/api/me/ratings/').json(), [{'albumId': 'al1', 'score': 3.0, 'updatedAt': r.json()['updatedAt']}])

    def test_score_validation(self):
        c = self.client_for(self.alice)
        for bad in [0, 0.25, 5.5, 999, -1, 3.3, 'abc', None]:
            r = c.put('/api/albums/al1/rating/', {'score': bad}, format='json')
            self.assertEqual(r.status_code, 400, f'{bad!r} → {r.status_code}')
        for good in [0.5, 1, 2.5, 5]:
            self.assertIn(c.put('/api/albums/al1/rating/', {'score': good}, format='json').status_code, (200, 201))

    def test_unknown_album_is_404(self):
        r = self.client_for(self.alice).put('/api/albums/no-such-album/rating/', {'score': 4}, format='json')
        self.assertEqual(r.status_code, 404)
        self.assertFalse(Rating.objects.exists())

    def test_db_blocks_duplicates_and_out_of_range(self):
        """화면과 API 검사를 건너뛰어도 DB 제약이 막는다"""
        Rating.objects.create(user=self.alice, album=self.album, half_stars=8)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Rating.objects.create(user=self.alice, album=self.album, half_stars=6)
        for bad in (0, 11):
            with self.assertRaises(IntegrityError), transaction.atomic():
                Rating.objects.create(user=self.bob, album=self.album2, half_stars=bad)

    def test_users_only_see_and_change_their_own(self):
        Rating.objects.create(user=self.bob, album=self.album, half_stars=2)
        c = self.client_for(self.alice)
        self.assertEqual(c.get('/api/me/ratings/').json(), [])
        self.assertEqual(c.get('/api/albums/al1/rating/').status_code, 404)
        self.assertEqual(c.delete('/api/albums/al1/rating/').status_code, 404)
        c.put('/api/albums/al1/rating/', {'score': 5}, format='json')  # 앨리스 자기 별점이 새로 생길 뿐
        self.assertEqual(Rating.objects.get(user=self.bob, album=self.album).half_stars, 2)
        self.assertEqual(Rating.objects.get(user=self.alice, album=self.album).half_stars, 10)

    def test_user_id_in_body_is_ignored(self):
        c = self.client_for(self.alice)
        c.put('/api/albums/al1/rating/', {'score': 1, 'user': self.bob.id, 'userId': self.bob.id}, format='json')
        self.assertFalse(Rating.objects.filter(user=self.bob).exists())

    def test_delete(self):
        c = self.client_for(self.alice)
        c.put('/api/albums/al1/rating/', {'score': 4}, format='json')
        self.assertEqual(c.delete('/api/albums/al1/rating/').status_code, 204)
        self.assertFalse(Rating.objects.exists())


class ReviewTests(RecordsTestBase):
    def post(self, c, **kw):
        body = {'albumId': 'al1', 'text': '좋았다', 'date': '2026-11-25T21:30:00+09:00', **kw}
        return c.post('/api/me/reviews/', body, format='json')

    def test_create_list_and_filter_by_date(self):
        c = self.client_for(self.alice)
        self.assertEqual(self.post(c).status_code, 201)
        self.assertEqual(self.post(c, date='2026-11-20T10:00:00+09:00').status_code, 201)
        self.assertEqual(self.post(c, albumId='al2').status_code, 201)  # 같은 날 다른 앨범
        self.assertEqual(len(c.get('/api/me/reviews/').json()), 3)
        self.assertEqual(len(c.get('/api/me/reviews/?date=2026-11-25').json()), 2)
        self.assertEqual(len(c.get('/api/me/reviews/?album=al1').json()), 2)
        self.assertEqual(c.get('/api/me/reviews/?date=11/25').status_code, 400)

    def test_date_filter_uses_seoul_time(self):
        """서울 시간 11월 26일 오전 1시는 UTC로 25일이지만, 26일 기록으로 잡혀야 한다"""
        c = self.client_for(self.alice)
        self.post(c, date='2026-11-25T16:00:00Z')
        self.assertEqual(len(c.get('/api/me/reviews/?date=2026-11-26').json()), 1)
        self.assertEqual(len(c.get('/api/me/reviews/?date=2026-11-25').json()), 0)

    def test_client_uuid_is_kept(self):
        rid = uuid.uuid4()
        r = self.post(self.client_for(self.alice), id=str(rid))
        self.assertEqual(r.json()['id'], str(rid))
        self.assertTrue(Review.objects.filter(id=rid, user=self.alice).exists())

    def test_validation(self):
        c = self.client_for(self.alice)
        self.assertEqual(self.post(c, text='   ').status_code, 400)
        self.assertEqual(self.post(c, text='x' * 5001).status_code, 400)
        self.assertEqual(self.post(c, albumId='no-such-album').status_code, 400)
        self.assertEqual(self.post(c, date='어제').status_code, 400)
        self.assertEqual(self.post(c, id='not-a-uuid').status_code, 400)
        self.assertFalse(Review.objects.exists())

    def test_cannot_overwrite_someone_elses_review_by_reusing_its_id(self):
        theirs = Review.objects.create(user=self.bob, album=self.album, text='밥의 기록', listened_at='2026-11-01T00:00Z')
        r = self.post(self.client_for(self.alice), id=str(theirs.id), text='덮어쓰기')
        self.assertEqual(r.status_code, 400)
        theirs.refresh_from_db()
        self.assertEqual((theirs.user, theirs.text), (self.bob, '밥의 기록'))

    def test_users_only_see_and_change_their_own(self):
        theirs = Review.objects.create(user=self.bob, album=self.album, text='밥의 기록', listened_at='2026-11-01T00:00Z')
        c = self.client_for(self.alice)
        url = f'/api/me/reviews/{theirs.id}/'
        self.assertEqual(c.get('/api/me/reviews/').json(), [])
        self.assertEqual(c.get(url).status_code, 404)
        self.assertEqual(c.patch(url, {'text': '해킹'}, format='json').status_code, 404)
        self.assertEqual(c.delete(url).status_code, 404)
        theirs.refresh_from_db()
        self.assertEqual(theirs.text, '밥의 기록')

    def test_patch_and_delete_own(self):
        c = self.client_for(self.alice)
        rid = self.post(c).json()['id']
        r = c.patch(f'/api/me/reviews/{rid}/', {'text': '다시 들으니 더 좋다'}, format='json')
        self.assertEqual((r.status_code, r.json()['text']), (200, '다시 들으니 더 좋다'))
        self.assertEqual(c.patch(f'/api/me/reviews/{rid}/', {'albumId': 'al2'}, format='json').status_code, 400)
        self.assertEqual(c.patch(f'/api/me/reviews/{rid}/', {'id': str(uuid.uuid4())}, format='json').status_code, 400)
        self.assertEqual(c.put(f'/api/me/reviews/{rid}/', {}, format='json').status_code, 405)
        self.assertEqual(c.delete(f'/api/me/reviews/{rid}/').status_code, 204)
        self.assertFalse(Review.objects.exists())

    def test_deleting_user_deletes_records_but_albums_are_protected(self):
        self.post(self.client_for(self.alice))
        Rating.objects.create(user=self.alice, album=self.album, half_stars=9)
        with self.assertRaises(Exception), transaction.atomic():
            self.album.delete()  # 기록이 가리키는 앨범은 지울 수 없다
        self.alice.delete()
        self.assertFalse(Review.objects.exists() or Rating.objects.exists())


class LoadCatalogTests(TestCase):
    def test_load_is_idempotent(self):
        from io import StringIO
        from django.core.management import call_command
        call_command('load_catalog', stdout=StringIO())
        n = Album.objects.count()
        call_command('load_catalog', stdout=StringIO())
        self.assertEqual(Album.objects.count(), n)
        self.assertGreater(n, 900)
        self.assertTrue(Album.objects.filter(artists__isnull=False).exists())
