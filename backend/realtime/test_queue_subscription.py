from asgiref.sync import sync_to_async
from channels.testing import WebsocketCommunicator
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from datetime import timedelta
from rest_framework.test import APITransactionTestCase
from rest_framework_simplejwt.tokens import AccessToken

from config.asgi import application

User = get_user_model()
PW = 'Str0ng-Passw0rd!'


def token_for(user):
    return str(AccessToken.for_user(user))


class QueueSubscriptionTests(APITransactionTestCase):
    def setUp(self):
        self.faculty = User.objects.create_user('qfac', password=PW, role='FACULTY', department='CSE')
        self.booker = User.objects.create_user('qbook', password=PW, role='STUDENT')
        self.watcher = User.objects.create_user('qwatch', password=PW, role='STUDENT')

    async def connect(self, user):
        comm = WebsocketCommunicator(application, f'/ws/events/?token={token_for(user)}')
        connected, _ = await comm.connect()
        self.assertTrue(connected)
        await comm.receive_json_from()  # handshake
        return comm

    async def test_subscribing_to_a_real_faculty_queue_works(self):
        comm = await self.connect(self.watcher)
        await comm.send_json_to({'action': 'subscribe_queue', 'faculty_id': self.faculty.id})
        res = await comm.receive_json_from()
        self.assertEqual(res['event'], 'subscribed_queue')
        await comm.disconnect()

    async def test_subscribing_to_a_non_faculty_id_is_ignored(self):
        comm = await self.connect(self.watcher)
        await comm.send_json_to({'action': 'subscribe_queue', 'faculty_id': self.booker.id})
        await comm.send_json_to({'action': 'ping'})
        res = await comm.receive_json_from()
        self.assertEqual(res['event'], 'pong')  # no 'subscribed_queue' came first
        await comm.disconnect()

    async def test_queue_watchers_never_see_other_students_appointments(self):
        comm = await self.connect(self.watcher)
        await comm.send_json_to({'action': 'subscribe_queue', 'faculty_id': self.faculty.id})
        await comm.receive_json_from()

        def book():
            self.client.force_authenticate(self.booker)
            return self.client.post(reverse('appointment-list-create'), {
                'faculty': self.faculty.id,
                'requested_time': (timezone.now() + timedelta(days=1)).isoformat(),
                'reason': 'Private doubt about marks',
            }, format='json')

        res = await sync_to_async(book)()
        self.assertEqual(res.status_code, 201)

        events = []
        while not await comm.receive_nothing(timeout=0.5):
            events.append((await comm.receive_json_from())['event'])
        self.assertIn('queue_updated', events)          # queue length is public
        self.assertNotIn('appointment_created', events)  # appointment details are not
        await comm.disconnect()
