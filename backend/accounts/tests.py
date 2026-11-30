"""계정 수정 테스트: 아이디 바꾸기, 비밀번호 바꾸기(현재 비밀번호 + 새 비밀번호 확인)"""
from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

User = get_user_model()
PW, NEW = 'needle-test-pw-2026', 'brand-new-pw-2027'


class AccountEditTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('alice', password=PW)
        User.objects.create_user('bob', password=PW)
        self.c = APIClient(enforce_csrf_checks=True)
        self.c.get('/api/auth/csrf/')
        r = self.c.post('/api/auth/login/', {'username': 'alice', 'password': PW}, format='json', HTTP_X_CSRFTOKEN=self.token())
        self.assertEqual(r.status_code, 200)

    def token(self):
        return self.c.cookies['csrftoken'].value

    def change(self, cur, new, confirm):
        return self.c.post('/api/auth/password/', {'currentPassword': cur, 'newPassword': new, 'newPasswordConfirm': confirm},
                           format='json', HTTP_X_CSRFTOKEN=self.token())

    def test_change_username(self):
        r = self.c.patch('/api/auth/me/', {'username': 'alice_new'}, format='json', HTTP_X_CSRFTOKEN=self.token())
        self.assertEqual((r.status_code, r.json()['username']), (200, 'alice_new'))
        self.assertEqual(self.c.get('/api/auth/me/').json()['username'], 'alice_new')

    def test_username_rules(self):
        patch = lambda u: self.c.patch('/api/auth/me/', {'username': u}, format='json', HTTP_X_CSRFTOKEN=self.token())
        self.assertEqual(patch('BOB').status_code, 400)  # 대소문자만 다른 중복
        self.assertEqual(patch('a b').status_code, 400)
        self.assertEqual(patch('ab').status_code, 400)
        self.assertEqual(patch('alice').status_code, 200)  # 내 아이디 그대로는 허용

    def test_username_change_needs_csrf_and_login(self):
        self.assertEqual(self.c.patch('/api/auth/me/', {'username': 'x_hacked'}, format='json').status_code, 403)
        self.assertEqual(APIClient().patch('/api/auth/me/', {'username': 'x_hacked'}, format='json').status_code, 403)
        self.assertFalse(User.objects.filter(username='x_hacked').exists())

    def test_change_password_keeps_this_session(self):
        self.assertEqual(self.change(PW, NEW, NEW).status_code, 204)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(NEW))
        self.assertEqual(self.c.get('/api/auth/me/').status_code, 200)  # 바꾼 브라우저는 로그인 유지
        fresh = APIClient()
        self.assertEqual(fresh.post('/api/auth/login/', {'username': 'alice', 'password': PW}, format='json').status_code, 400)
        self.assertEqual(fresh.post('/api/auth/login/', {'username': 'alice', 'password': NEW}, format='json').status_code, 200)

    def test_password_change_logs_out_other_sessions(self):
        other = APIClient()
        other.post('/api/auth/login/', {'username': 'alice', 'password': PW}, format='json')
        self.assertEqual(other.get('/api/auth/me/').status_code, 200)
        self.change(PW, NEW, NEW)
        self.assertEqual(other.get('/api/auth/me/').status_code, 403)

    def test_password_change_rules(self):
        self.assertIn('currentPassword', self.change('wrong-pw-123', NEW, NEW).json())
        self.assertIn('newPasswordConfirm', self.change(PW, NEW, NEW + 'x').json())
        self.assertIn('newPassword', self.change(PW, PW, PW).json())
        self.assertIn('newPassword', self.change(PW, '12345678', '12345678').json())
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(PW))
