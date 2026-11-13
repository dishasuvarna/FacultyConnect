from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

User = get_user_model()

# ADMIN accounts can only be created via `createsuperuser` or the Django admin.
SELF_REGISTER_ROLES = [User.Role.STUDENT, User.Role.FACULTY]


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, style={'input_type': 'password'})
    role = serializers.ChoiceField(
        choices=[(r.value, r.label) for r in SELF_REGISTER_ROLES],
        default=User.Role.STUDENT,
    )

    class Meta:
        model = User
        fields = (
            'id',
            'username',
            'email',
            'password',
            'first_name',
            'last_name',
            'role',
            'department',
            'cabin_number',
            'designation',
        )

    def validate_password(self, value):
        validate_password(value)
        return value

    def validate(self, attrs):
        if attrs.get('role') == User.Role.FACULTY and not attrs.get('department'):
            raise serializers.ValidationError(
                {'department': 'Faculty members must be assigned to a department.'}
            )
        return attrs

    def create(self, validated_data):
        password = validated_data.pop('password')
        return User.objects.create_user(password=password, **validated_data)


class ProfileSerializer(serializers.ModelSerializer):
    """Own-profile view. Role and username cannot be changed here and the
    password is never exposed or written (use the change-password endpoint)."""

    class Meta:
        model = User
        fields = (
            'id',
            'username',
            'email',
            'first_name',
            'last_name',
            'role',
            'department',
            'cabin_number',
            'designation',
        )
        read_only_fields = ('id', 'username', 'role', 'designation')

    def validate(self, attrs):
        user = self.instance
        if user.role == User.Role.FACULTY:
            department = attrs.get('department', user.department)
            if not department:
                raise serializers.ValidationError(
                    {'department': 'Faculty members must be assigned to a department.'}
                )
        return attrs


class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True)

    def validate_old_password(self, value):
        user = self.context['request'].user
        if not user.check_password(value):
            raise serializers.ValidationError('Old password is incorrect.')
        return value

    def validate_new_password(self, value):
        validate_password(value, user=self.context['request'].user)
        return value

    def save(self, **kwargs):
        user = self.context['request'].user
        user.set_password(self.validated_data['new_password'])
        user.save()
        return user


class FacultyPublicSerializer(serializers.ModelSerializer):
    """What students see when browsing faculty (no sensitive fields)."""

    full_name = serializers.CharField(source='get_full_name', read_only=True)
    availability_status = serializers.SerializerMethodField()
    availability_message = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = (
            'id',
            'username',
            'first_name',
            'last_name',
            'full_name',
            'department',
            'cabin_number',
            'designation',
            'availability_status',
            'availability_message',
        )

    def _availability(self, obj):
        # Missing reverse one-to-one -> AttributeError subclass -> default None
        return getattr(obj, 'availability', None)

    def get_availability_status(self, obj):
        availability = self._availability(obj)
        return availability.status if availability else 'OFFLINE'

    def get_availability_message(self, obj):
        availability = self._availability(obj)
        return availability.message if availability else None


class LoginSerializer(TokenObtainPairSerializer):
    """Normal JWT login, plus the signed-in user's profile so the frontend
    knows the role without a second request."""

    def validate(self, attrs):
        data = super().validate(attrs)
        data['user'] = ProfileSerializer(self.user).data
        return data
