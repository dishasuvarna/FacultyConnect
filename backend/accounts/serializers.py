import re
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.db.models import Q
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from availability.models import FacultyAvailability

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
            'vtu_id',
            'sem',
            'aadhaar_number',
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
        user = User.objects.create_user(password=password, **validated_data)
        if user.role == User.Role.FACULTY:
            FacultyAvailability.objects.get_or_create(faculty=user)
        return user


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
            'vtu_id',
            'sem',
            'section',
            'aadhaar_number',
        )
        read_only_fields = ('id', 'username', 'role', 'designation', 'vtu_id', 'section')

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
            'vtu_id',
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
        raw_username = str(attrs.get('username', '')).strip()
        raw_password = str(attrs.get('password', '')).strip()

        # Case-insensitive lookup matching username or vtu_id
        user = User.objects.filter(
            Q(username__iexact=raw_username) | Q(vtu_id__iexact=raw_username)
        ).first()

        if user:
            attrs['username'] = user.username
            clean_pw = re.sub(r'\s+', '', raw_password)
            if clean_pw != raw_password and user.check_password(clean_pw):
                attrs['password'] = clean_pw

        data = super().validate(attrs)
        data['user'] = ProfileSerializer(self.user).data
        return data


class AdminUserSerializer(serializers.ModelSerializer):
    """Serializer used by Administrator to list, add, edit, and remove students and faculty."""

    username = serializers.CharField(required=False, allow_blank=True)
    name = serializers.CharField(required=False, allow_blank=True)
    usn = serializers.CharField(required=False, allow_blank=True)
    aadhaar_number = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    vtu_id = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    availability_status = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = User
        fields = (
            'id',
            'username',
            'name',
            'first_name',
            'last_name',
            'role',
            'department',
            'cabin_number',
            'designation',
            'vtu_id',
            'usn',
            'sem',
            'section',
            'aadhaar_number',
            'availability_status',
            'date_joined',
        )
        read_only_fields = ('id', 'date_joined')

    def to_internal_value(self, data):
        data = data.copy() if hasattr(data, 'copy') else dict(data)
        if 'name' in data and not data.get('first_name'):
            data['first_name'] = data.get('name')
        if 'vtu_id' in data and not data.get('username') and data.get('vtu_id'):
            data['username'] = data.get('vtu_id')
        if 'usn' in data and not data.get('username') and data.get('usn'):
            data['username'] = data.get('usn')

        ret = super().to_internal_value(data)
        ret.pop('name', None)
        ret.pop('usn', None)
        return ret

    def to_representation(self, instance):
        ret = super().to_representation(instance)
        ret['name'] = instance.first_name or instance.username
        if instance.role == User.Role.STUDENT:
            ret['usn'] = instance.username
        elif instance.role == User.Role.FACULTY:
            ret['vtu_id'] = instance.vtu_id or instance.username
        return ret

    def get_availability_status(self, obj):
        if obj.role == User.Role.FACULTY:
            avail = getattr(obj, 'availability', None)
            return avail.status if avail else 'OFFLINE'
        return None

    def validate(self, attrs):
        role = attrs.get('role', getattr(self.instance, 'role', None))

        # Aadhaar number validation and normalization
        if 'aadhaar_number' in attrs and attrs['aadhaar_number']:
            clean_aadhaar = re.sub(r'\D', '', str(attrs['aadhaar_number']))
            if len(clean_aadhaar) != 12:
                raise serializers.ValidationError(
                    {'aadhaar_number': 'Aadhaar number must be exactly 12 digits (spaces allowed).'}
                )
            attrs['aadhaar_number'] = clean_aadhaar

        if role == User.Role.FACULTY:
            vtu_id = attrs.get('vtu_id') or attrs.get('username')
            if not vtu_id and not self.instance:
                raise serializers.ValidationError({'vtu_id': 'VTU ID is required for faculty.'})
            if vtu_id:
                attrs['vtu_id'] = vtu_id.strip().upper()
                attrs['username'] = attrs['vtu_id']
            if not attrs.get('department') and (not self.instance or not self.instance.department):
                attrs['department'] = 'Computer Science & Engineering'

        elif role == User.Role.STUDENT:
            usn = attrs.get('username') or attrs.get('usn')
            if not usn and not self.instance:
                raise serializers.ValidationError({'usn': 'USN is required for student.'})
            if usn:
                attrs['username'] = usn.strip().upper()

            sem = attrs.get('sem')
            if sem is not None:
                try:
                    sem = int(sem)
                    if not (1 <= sem <= 8):
                        raise ValueError()
                    attrs['sem'] = sem
                except (ValueError, TypeError):
                    raise serializers.ValidationError(
                        {'sem': 'Semester must be an integer between 1 and 8.'}
                    )

        # Check unique username
        username = attrs.get('username')
        if username:
            qs = User.objects.filter(Q(username__iexact=username) | Q(vtu_id__iexact=username))
            if self.instance:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                id_label = 'VTU ID' if role == User.Role.FACULTY else 'USN'
                raise serializers.ValidationError(
                    {'username': f'An account with this {id_label} already exists.'}
                )

        return attrs

    def create(self, validated_data):
        aadhaar = validated_data.get('aadhaar_number')
        if not aadhaar:
            raise serializers.ValidationError(
                {'aadhaar_number': 'Aadhaar number is required to set login password.'}
            )
        user = User(**validated_data)
        user.set_password(aadhaar)
        user.save()

        if user.role == User.Role.FACULTY:
            FacultyAvailability.objects.get_or_create(faculty=user)
            try:
                from realtime.events import broadcast_availability_updated
                broadcast_availability_updated(user.availability)
            except Exception:
                pass
        return user

    def update(self, instance, validated_data):
        aadhaar = validated_data.get('aadhaar_number')
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        if aadhaar:
            instance.set_password(aadhaar)
        instance.save()

        if instance.role == User.Role.FACULTY and hasattr(instance, 'availability'):
            try:
                from realtime.events import broadcast_availability_updated
                broadcast_availability_updated(instance.availability)
            except Exception:
                pass
        return instance
