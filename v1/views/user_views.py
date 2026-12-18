from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny

from django.contrib.auth import get_user_model
from django.contrib.auth import authenticate
from django.conf import settings
from django.core.mail import send_mail
from django.contrib.auth.tokens import default_token_generator
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from django.utils.encoding import force_bytes, force_str

from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.exceptions import TokenError

from v1.serializers.user_serializer import RegisterSerializer, LoginSerializer, UserSerializer
# from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView


User = get_user_model()


def get_tokens_for_user(user):
    refresh = RefreshToken.for_user(user)
    return {
        'refresh': str(refresh),
        'access': str(refresh.access_token),
    }


def auth_data(user):
    tokens = get_tokens_for_user(user)
    return {
        'accessToken': tokens['access'],
        'refreshToken': tokens['refresh'],
        'user': UserSerializer(user).data,
    }
    


class RegisterView(APIView):

    def post(self, request):
        data = request.data

        # UI registration payload: name, email, password, company, gstNumber
        if 'user_role' not in data:
            email = data.get('email')
            password = data.get('password')
            if not email or not password:
                return Response({'error': 'Email and password are required.'}, status=status.HTTP_400_BAD_REQUEST)
            if User.objects.filter(email=email).exists():
                return Response({'error': 'User already registered.'}, status=status.HTTP_400_BAD_REQUEST)
            user = User.objects.create_user(
                email=email,
                password=password,
                company_name=data.get('company') or None,
                user_role=User.REGISTERED,
            )
            name = (data.get('name') or '').strip()
            if name:
                parts = name.split(' ', 1)
                user.first_name = parts[0]
                user.last_name = parts[1] if len(parts) > 1 else ''
                user.save(update_fields=['first_name', 'last_name'])
            response_data = auth_data(user)
            response_data['message'] = 'Account created successfully.'
            return Response({'message': response_data['message'], 'data': response_data}, status=status.HTTP_201_CREATED)

        if data['user_role'] == 'REGISTERED':
            
            email = data.get('email')
            try:
                user = User.objects.get(email=email)
                
                if user.user_role == 'GUEST':
                    user.user_role = 'REGISTERED'
                    user.set_password(data.get('password'))
                    user.save()
                    # tokens = get_tokens_for_user(user)
                    return Response(
                    {'message': 'Guest upgraded to registered user.','user': UserSerializer(user).data},status=status.HTTP_200_OK,)
                else:
                    return Response({'message': 'User already registered.'},status=status.HTTP_400_BAD_REQUEST,)
                
            except User.DoesNotExist:
                serializer = RegisterSerializer(data=data)
                if serializer.is_valid(raise_exception=True):
                    user = serializer.save()
                    # tokens = get_tokens_for_user(user)
                    return Response(
                        {
                            'message': 'Account created successfully.',
                            'user': UserSerializer(user).data,
                        },
                        status=status.HTTP_201_CREATED,
                    )
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
            
        elif data['user_role'] == 'GUEST':
            
            if data['password'] and data['confirm_password']:
                data.pop("password")
                data.pop("confirm_password")
            
            users = User.objects.create(**data)
            
            if users:
            
                return Response("Guest user updated",status=status.HTTP_200_OK)
        
            return Response("Guest user not updated",status=status.HTTP_400_BAD_REQUEST)
    
    
class LoginView(APIView):

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        user = authenticate(
            request,
            username=serializer.validated_data['email'],
            password=serializer.validated_data['password'],
        )

        if not user:
            return Response(
                {'error': 'Invalid email or password.'},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        if not user.is_active:
            return Response(
                {'error': 'This account has been deactivated.'},
                status=status.HTTP_403_FORBIDDEN,
            )

        return Response(
            {
                'message': 'Login successful.',
                'data': auth_data(user),
            },
            status=status.HTTP_200_OK,
        )
        
        
class ForgotPasswordView(APIView):

    def post(self, request):
        email = (request.data.get('email') or '').strip()
        if not email:
            return Response({'error': 'Email is required.'}, status=status.HTTP_400_BAD_REQUEST)

        user = User.objects.filter(email__iexact=email, is_active=True).first()
        payload = {'message': 'If this email is registered, a password reset link has been sent.'}
        if user:
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = default_token_generator.make_token(user)
            origin = request.headers.get('Origin') or 'http://localhost:4301'
            reset_url = f'{origin}/reset-password?uid={uid}&token={token}'
            send_mail(
                'Reset your ZO-Industrial password',
                f'Use this link to reset your password: {reset_url}',
                getattr(settings, 'DEFAULT_FROM_EMAIL', 'no-reply@zoieng.com'),
                [user.email],
                fail_silently=True,
            )
            # Local development has no SMTP server, so return the link when DEBUG is on.
            if getattr(settings, 'DEBUG', False):
                payload['resetUrl'] = reset_url

        return Response({'message': payload['message'], 'data': payload}, status=status.HTTP_200_OK)


class ResetPasswordView(APIView):

    def post(self, request):
        uid = request.data.get('uid') or ''
        token = request.data.get('token') or ''
        password = request.data.get('password') or ''
        if not uid or not token or not password:
            return Response({'error': 'Reset link and new password are required.'}, status=status.HTTP_400_BAD_REQUEST)
        if len(password) < 8:
            return Response({'error': 'Password must be at least 8 characters.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            user = User.objects.get(pk=force_str(urlsafe_base64_decode(uid)))
        except (TypeError, ValueError, OverflowError, User.DoesNotExist):
            return Response({'error': 'Invalid or expired reset link.'}, status=status.HTTP_400_BAD_REQUEST)

        if not default_token_generator.check_token(user, token):
            return Response({'error': 'Invalid or expired reset link.'}, status=status.HTTP_400_BAD_REQUEST)

        user.set_password(password)
        user.save()
        return Response({'message': 'Password reset successful.', 'data': {'message': 'Password reset successful.'}}, status=status.HTTP_200_OK)


class LogoutView(APIView):

    def post(self, request):
        try:
            refresh_token = request.data.get('refresh')
            if not refresh_token:
                return Response(
                    {'error': 'Refresh token is required.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            token = RefreshToken(refresh_token)
            token.blacklist()
            return Response({'message': 'Logout successful.'}, status=status.HTTP_200_OK)
        except TokenError:
            return Response({'error': 'Invalid or expired token.'}, status=status.HTTP_400_BAD_REQUEST)
        
        
class MeView(APIView):

    def get(self, request):
        return Response(UserSerializer(request.user).data)

    def patch(self, request):
        serializer = UserSerializer(request.user, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
    
    
# class CustomTokenObtainPairView(TokenObtainPairView):
#     def post(self, request, *args, **kwargs):
#         data = request.data
#         serializer = self.get_serializer(data=data)
#         serializer.is_valid(raise_exception=True)

#         application_name = request.query_params.get("application", None)

#         user = User.objects.get(email=data["email"])

#         if user :
#             token_response = serializer.validated_data

#             response = Response(token_response, status=status.HTTP_200_OK)

#             return response


#         return Response({'error': "Invalid"},status=status.HTTP_401_UNAUTHORIZED)
