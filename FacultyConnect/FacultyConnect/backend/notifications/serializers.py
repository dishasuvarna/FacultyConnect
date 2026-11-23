from rest_framework import serializers

from .models import Notification, NotificationPreference


class NotificationSerializer(serializers.ModelSerializer):
    actor_name = serializers.SerializerMethodField()

    class Meta:
        model = Notification
        fields = [
            'id',
            'recipient',
            'actor',
            'actor_name',
            'category',
            'title',
            'message',
            'appointment',
            'is_read',
            'read_at',
            'created_at',
        ]
        read_only_fields = [
            'id',
            'recipient',
            'actor',
            'actor_name',
            'category',
            'title',
            'message',
            'appointment',
            'read_at',
            'created_at',
        ]

    def get_actor_name(self, obj):
        if obj.actor:
            return obj.actor.get_full_name() or obj.actor.username
        return None


class NotificationPreferenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = NotificationPreference
        fields = [
            'email_on_approved',
            'email_on_rejected',
            'email_on_turn_approaching',
            'email_on_turn_called',
            'email_on_cancelled',
            'in_app_enabled',
        ]
