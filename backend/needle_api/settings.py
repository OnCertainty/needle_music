"""NEEDLE 개인 기록 API 설정.

비밀 값(SECRET_KEY)은 코드에 두지 않는다. 환경 변수 DJANGO_SECRET_KEY 로 넣고,
개발 모드(DJANGO_DEBUG=1, 기본값)에서만 처음 실행할 때 로컬 키 파일(.dev_secret_key, 커밋 안 함)을 만들어 쓴다.
"""
import os
import secrets
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BASE_DIR.parent

DEBUG = os.environ.get('DJANGO_DEBUG', '1') == '1'


def _dev_secret_key():
    key_file = BASE_DIR / '.dev_secret_key'
    if not key_file.exists():
        key_file.write_text(secrets.token_urlsafe(50), encoding='utf8')
    return key_file.read_text(encoding='utf8').strip()


SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY') or (_dev_secret_key() if DEBUG else '')
if not SECRET_KEY:
    raise ImproperlyConfigured('DJANGO_SECRET_KEY 환경 변수가 필요합니다 (DEBUG가 아닐 때).')

ALLOWED_HOSTS = os.environ.get('DJANGO_ALLOWED_HOSTS', '127.0.0.1,localhost').split(',')
# Vite 개발 서버가 /api 를 Host 헤더를 바꾸지 않고(changeOrigin:false) 넘겨 준다.
# 그래서 화면 주소(Origin)와 Host가 같아 CSRF 출처 검사가 포트(5173, 5174…)에 상관없이 통과하고, CORS 설정도 필요 없다.

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'rest_framework',
    'drf_spectacular',
    'catalog',
    'records',
    'accounts',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'needle_api.urls'
TEMPLATES = [{
    'BACKEND': 'django.template.backends.django.DjangoTemplates',
    'DIRS': [],
    'APP_DIRS': True,
    'OPTIONS': {'context_processors': [
        'django.template.context_processors.request',
        'django.contrib.auth.context_processors.auth',
        'django.contrib.messages.context_processors.messages',
    ]},
}]
WSGI_APPLICATION = 'needle_api.wsgi.application'

DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': BASE_DIR / 'db.sqlite3'}}

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator', 'OPTIONS': {'min_length': 8}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'ko-kr'
TIME_ZONE = 'Asia/Seoul'
USE_I18N = True
USE_TZ = True
STATIC_URL = 'static/'
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# 세션 쿠키 로그인. 쿠키는 JS에서 읽을 수 없고(HttpOnly), CSRF 토큰은 화면이 헤더로 보낸다.
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_SAMESITE = 'Lax'

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': ['rest_framework.authentication.SessionAuthentication'],
    'DEFAULT_PERMISSION_CLASSES': ['rest_framework.permissions.IsAuthenticated'],
    'DEFAULT_SCHEMA_CLASS': 'drf_spectacular.openapi.AutoSchema',
    'DEFAULT_THROTTLE_CLASSES': ['rest_framework.throttling.ScopedRateThrottle'],
    'DEFAULT_THROTTLE_RATES': {'auth': '20/min'},
}
SPECTACULAR_SETTINGS = {
    'TITLE': 'NEEDLE 개인 기록 API',
    'DESCRIPTION': '회원가입·로그인과 앨범 별점·감상 리뷰를 저장하는 API',
    'VERSION': '1.0.0',
}

# 카탈로그 적재 명령이 읽는 파일 (앱이 쓰는 것과 같은 파일)
CATALOG_JSON = REPO_DIR / 'public' / 'data' / 'catalog.json'
