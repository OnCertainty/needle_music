"""회원가입·로그인·로그아웃. Django 기본 인증(비밀번호 해시 저장)과 세션 쿠키를 쓴다."""
from django.contrib.auth import authenticate, get_user_model, login, logout, update_session_auth_hash
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.middleware.csrf import get_token
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from django.utils.decorators import method_decorator
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

User = get_user_model()


class CredentialsSerializer(serializers.Serializer):
    username = serializers.RegexField(r'^[\w.@+-]{3,30}$', error_messages={
        'invalid': '아이디는 3~30자의 영문·숫자·_.@+- 만 쓸 수 있어요.'})
    password = serializers.CharField(write_only=True, max_length=128, style={'input_type': 'password'})


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'username', 'date_joined']


@method_decorator(ensure_csrf_cookie, name='get')
class CsrfView(APIView):
    """CSRF 쿠키를 내려 준다. 화면은 이 값을 X-CSRFToken 헤더로 돌려보낸다."""
    permission_classes = [AllowAny]

    @extend_schema(responses={200: dict})
    def get(self, request):
        return Response({'csrfToken': get_token(request)})


# DRF는 로그인 전 요청에 CSRF 검사를 하지 않는다. 로그인 CSRF(남의 계정으로 로그인시키기)를 막기 위해 직접 건다
@method_decorator(csrf_protect, name='dispatch')
class SignupView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = 'auth'

    @extend_schema(request=CredentialsSerializer, responses={201: UserSerializer})
    def post(self, request):
        s = CredentialsSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        username, password = s.validated_data['username'], s.validated_data['password']
        if User.objects.filter(username__iexact=username).exists():
            return Response({'username': ['이미 쓰이는 아이디예요.']}, status=status.HTTP_400_BAD_REQUEST)
        try:
            validate_password(password, User(username=username))
        except DjangoValidationError as e:
            return Response({'password': list(e.messages)}, status=status.HTTP_400_BAD_REQUEST)
        user = User.objects.create_user(username=username, password=password)
        login(request, user)
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


@method_decorator(csrf_protect, name='dispatch')
class LoginView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = 'auth'

    @extend_schema(request=CredentialsSerializer, responses={200: UserSerializer})
    def post(self, request):
        s = CredentialsSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        user = authenticate(request, **s.validated_data)
        if user is None:
            # 아이디가 없는지 비밀번호가 틀렸는지 구분하지 않는다(가입 여부 노출 방지)
            return Response({'detail': '아이디 또는 비밀번호가 맞지 않아요.'}, status=status.HTTP_400_BAD_REQUEST)
        login(request, user)
        return Response(UserSerializer(user).data)


@method_decorator(csrf_protect, name='dispatch')
class LogoutView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(request=None, responses={204: None})
    def post(self, request):
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class UsernameSerializer(serializers.Serializer):
    username = serializers.RegexField(r'^[\w.@+-]{3,30}$', error_messages={
        'invalid': '아이디는 3~30자의 영문·숫자·_.@+- 만 쓸 수 있어요.'})


class PasswordChangeSerializer(serializers.Serializer):
    currentPassword = serializers.CharField(write_only=True, max_length=128)
    newPassword = serializers.CharField(write_only=True, max_length=128)
    newPasswordConfirm = serializers.CharField(write_only=True, max_length=128)


class MeView(APIView):
    """내 계정: 조회(GET), 아이디 바꾸기(PATCH)"""
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: UserSerializer})
    def get(self, request):
        return Response(UserSerializer(request.user).data)

    @extend_schema(request=UsernameSerializer, responses={200: UserSerializer})
    def patch(self, request):
        s = UsernameSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        username = s.validated_data['username']
        if User.objects.filter(username__iexact=username).exclude(pk=request.user.pk).exists():
            return Response({'username': ['이미 쓰이는 아이디예요.']}, status=status.HTTP_400_BAD_REQUEST)
        request.user.username = username
        request.user.save(update_fields=['username'])
        return Response(UserSerializer(request.user).data)


@method_decorator(csrf_protect, name='dispatch')
class PasswordChangeView(APIView):
    """비밀번호 바꾸기: 현재 비밀번호 + 새 비밀번호를 두 번(확인) 입력해야 한다"""
    permission_classes = [IsAuthenticated]
    throttle_scope = 'auth'

    @extend_schema(request=PasswordChangeSerializer, responses={204: None})
    def post(self, request):
        s = PasswordChangeSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        if not request.user.check_password(d['currentPassword']):
            return Response({'currentPassword': ['현재 비밀번호가 맞지 않아요.']}, status=status.HTTP_400_BAD_REQUEST)
        if d['newPassword'] != d['newPasswordConfirm']:
            return Response({'newPasswordConfirm': ['새 비밀번호 확인이 일치하지 않아요.']}, status=status.HTTP_400_BAD_REQUEST)
        if d['newPassword'] == d['currentPassword']:
            return Response({'newPassword': ['지금과 다른 비밀번호를 입력해 주세요.']}, status=status.HTTP_400_BAD_REQUEST)
        try:
            validate_password(d['newPassword'], request.user)
        except DjangoValidationError as e:
            return Response({'newPassword': list(e.messages)}, status=status.HTTP_400_BAD_REQUEST)
        request.user.set_password(d['newPassword'])
        request.user.save(update_fields=['password'])
        update_session_auth_hash(request, request.user)  # 바꾼 이 브라우저는 로그인 유지, 다른 세션은 로그아웃
        return Response(status=status.HTTP_204_NO_CONTENT)
