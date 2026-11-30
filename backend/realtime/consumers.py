from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer


class EventsConsumer(AsyncJsonWebsocketConsumer):
    """
    WebSocket consumer for real-time notifications in FacultyConnect.

    Provides real-time event delivery for:
    - Faculty availability updates
    - Appointment creation, status changes, cancellations
    - Queue recomputation and position updates

    Channel groups joined upon connection:
    - `broadcast_availability`: all faculty availability changes
    - `user_{user.id}`: personal notifications (appointment updates, queue position)
    - `faculty_{user.id}`: faculty-specific desk notifications (if user is FACULTY)
    - `role_admin`: all appointment & overview activity (if user is ADMIN)
    - `faculty_queue_{faculty_id}`: dynamic subscriptions when viewing a faculty queue
    """

    async def connect(self):
        self.user = self.scope.get('user')
        if not self.user or self.user.is_anonymous:
            # 4001: Unauthorized connection
            await self.close(code=4001)
            return

        self.subscribed_queues = set()

        # Join common and user-specific groups
        await self.channel_layer.group_add('broadcast_availability', self.channel_name)
        await self.channel_layer.group_add('broadcast_timetable', self.channel_name)
        await self.channel_layer.group_add(f'user_{self.user.id}', self.channel_name)

        user_role = getattr(self.user, 'role', None)
        if user_role == 'FACULTY':
            await self.channel_layer.group_add(f'faculty_{self.user.id}', self.channel_name)

        if user_role == 'ADMIN' or getattr(self.user, 'is_superuser', False):
            await self.channel_layer.group_add('role_admin', self.channel_name)

        await self.accept()

        # Send initial handshake message confirming connection
        await self.send_json({
            'event': 'connected',
            'data': {
                'user_id': self.user.id,
                'username': self.user.username,
                'role': user_role,
            },
        })

    async def disconnect(self, close_code):
        if hasattr(self, 'user') and self.user and not self.user.is_anonymous:
            await self.channel_layer.group_discard('broadcast_availability', self.channel_name)
            await self.channel_layer.group_discard('broadcast_timetable', self.channel_name)
            await self.channel_layer.group_discard(f'user_{self.user.id}', self.channel_name)

            user_role = getattr(self.user, 'role', None)
            if user_role == 'FACULTY':
                await self.channel_layer.group_discard(f'faculty_{self.user.id}', self.channel_name)

            if user_role == 'ADMIN' or getattr(self.user, 'is_superuser', False):
                await self.channel_layer.group_discard('role_admin', self.channel_name)

            for faculty_id in getattr(self, 'subscribed_queues', set()):
                await self.channel_layer.group_discard(f'faculty_queue_{faculty_id}', self.channel_name)

    async def receive_json(self, content):
        """Handle incoming messages from the client."""
        action = content.get('action') or content.get('type')

        if action == 'ping':
            await self.send_json({'event': 'pong'})

        elif action == 'subscribe_queue':
            faculty_id = content.get('faculty_id')
            if isinstance(faculty_id, str) and faculty_id.isdigit():
                faculty_id = int(faculty_id)
            if isinstance(faculty_id, int) and await self._faculty_exists(faculty_id):
                group_name = f'faculty_queue_{faculty_id}'
                await self.channel_layer.group_add(group_name, self.channel_name)
                self.subscribed_queues.add(faculty_id)
                await self.send_json({
                    'event': 'subscribed_queue',
                    'data': {'faculty_id': faculty_id},
                })

        elif action == 'unsubscribe_queue':
            faculty_id = content.get('faculty_id')
            if faculty_id:
                group_name = f'faculty_queue_{faculty_id}'
                await self.channel_layer.group_discard(group_name, self.channel_name)
                self.subscribed_queues.discard(faculty_id)
                await self.send_json({
                    'event': 'unsubscribed_queue',
                    'data': {'faculty_id': faculty_id},
                })

    @database_sync_to_async
    def _faculty_exists(self, faculty_id):
        from django.contrib.auth import get_user_model
        User = get_user_model()
        try:
            return User.objects.filter(pk=int(faculty_id), role=User.Role.FACULTY).exists()
        except (TypeError, ValueError):
            return False

    async def broadcast_event(self, event):
        """Handler for messages dispatched from channel layer group_send."""
        await self.send_json(event['data'])

