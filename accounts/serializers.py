from django.contrib.auth import get_user_model
from rest_framework import serializers

User = get_user_model()


class UserSerializer(serializers.ModelSerializer):
  password = serializers.CharField(write_only=True)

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
    )

  def create(self, validated_data):
    user = User.objects.create_user(
        username=validated_data['username'],
        email=validated_data.get('email', ''),
        password=validated_data['password'],
        first_name=validated_data.get('first_name', ''),
        last_name=validated_data.get('last_name', ''),
        role=validated_data.get('role', User.Role.STUDENT),
        department=validated_data.get('department', ''),
        cabin_number=validated_data.get('cabin_number', ''),
    )
    return user