from datetime import timedelta
from django.utils import timezone
from django.contrib.auth import get_user_model
from rest_framework_simplejwt.tokens import AccessToken
from rest_framework.test import APITransactionTestCase
from channels.testing import WebsocketCommunicator

from config.asgi import application
from availability.models import FacultyAvailability
from appointments.models import Appointment

User = get_user_model()
PW = 'Str0ng-Passw0rd!'


def get_token_for_user(user):
    return str(AccessToken.for_user(user))


async def collect_events(comm, wanted, limit=10):
    """Read events until every name in ``wanted`` has arrived.

    Other events (e.g. notification_created) may be interleaved, so the test must not
    depend on an exact count or order.
    """
    seen = []
    remaining = set(wanted)
    for _ in range(limit):
        if not remaining:
            break
        event = (await comm.receive_json_from())['event']
        seen.append(event)
        remaining.discard(event)
    return seen


class RealtimeWebsocketTests(APITransactionTestCase):
    def setUp(self):
        self.student = User.objects.create_user(
            username='realtime_stu', password=PW, role=User.Role.STUDENT
        )
        self.faculty = User.objects.create_user(
            username='realtime_fac', password=PW, role=User.Role.FACULTY, department='CSE'
        )
        self.admin = User.objects.create_superuser(
            username='realtime_adm', password=PW
        )
        self.student_token = get_token_for_user(self.student)
        self.faculty_token = get_token_for_user(self.faculty)

    async def test_unauthenticated_rejected(self):
        communicator = WebsocketCommunicator(application, '/ws/events/')
        connected, close_code = await communicator.connect()
        self.assertFalse(connected)
        self.assertEqual(close_code, 4001)
        await communicator.disconnect()

    async def test_invalid_token_rejected(self):
        communicator = WebsocketCommunicator(application, '/ws/events/?token=bad.token.here')
        connected, close_code = await communicator.connect()
        self.assertFalse(connected)
        self.assertEqual(close_code, 4001)
        await communicator.disconnect()

    async def test_authenticated_handshake(self):
        communicator = WebsocketCommunicator(
            application, f'/ws/events/?token={self.student_token}'
        )
        connected, _ = await communicator.connect()
        self.assertTrue(connected)

        res = await communicator.receive_json_from()
        self.assertEqual(res['event'], 'connected')
        self.assertEqual(res['data']['username'], 'realtime_stu')
        self.assertEqual(res['data']['role'], 'STUDENT')

        await communicator.disconnect()

    async def test_ping_pong(self):
        communicator = WebsocketCommunicator(
            application, f'/ws/events/?token={self.student_token}'
        )
        await communicator.connect()
        await communicator.receive_json_from()  # Connected handshake

        await communicator.send_json_to({'action': 'ping'})
        res = await communicator.receive_json_from()
        self.assertEqual(res['event'], 'pong')

        await communicator.disconnect()

    async def test_availability_broadcast_event(self):
        communicator = WebsocketCommunicator(
            application, f'/ws/events/?token={self.student_token}'
        )
        await communicator.connect()
        await communicator.receive_json_from()  # Connected handshake

        # Faculty updates availability
        avail, _ = await FacultyAvailability.objects.aget_or_create(faculty=self.faculty)
        avail.status = 'AVAILABLE'
        avail.message = 'Free for 30 minutes'
        await avail.asave()

        res = await communicator.receive_json_from()
        self.assertEqual(res['event'], 'availability_updated')
        self.assertEqual(res['data']['faculty'], self.faculty.id)
        self.assertEqual(res['data']['status'], 'AVAILABLE')
        self.assertEqual(res['data']['message'], 'Free for 30 minutes')

        await communicator.disconnect()

    async def test_subscribe_faculty_queue(self):
        communicator = WebsocketCommunicator(
            application, f'/ws/events/?token={self.student_token}'
        )
        await communicator.connect()
        await communicator.receive_json_from()  # Connected handshake

        await communicator.send_json_to({
            'action': 'subscribe_queue',
            'faculty_id': self.faculty.id,
        })
        res = await communicator.receive_json_from()
        self.assertEqual(res['event'], 'subscribed_queue')
        self.assertEqual(res['data']['faculty_id'], self.faculty.id)

        await communicator.disconnect()

    async def test_appointment_lifecycle_events(self):
        from asgiref.sync import sync_to_async
        from django.urls import reverse

        # Connect faculty websocket
        fac_comm = WebsocketCommunicator(
            application, f'/ws/events/?token={self.faculty_token}'
        )
        await fac_comm.connect()
        await fac_comm.receive_json_from()  # Handshake

        # Connect student websocket
        stu_comm = WebsocketCommunicator(
            application, f'/ws/events/?token={self.student_token}'
        )
        await stu_comm.connect()
        await stu_comm.receive_json_from()  # Handshake

        # Student books appointment via API
        def book_appointment():
            self.client.force_authenticate(self.student)
            future_time = (timezone.now() + timedelta(hours=2)).isoformat()
            return self.client.post(
                reverse('appointment-list-create'),
                {
                    'faculty': self.faculty.id,
                    'requested_time': future_time,
                    'reason': 'Project review',
                },
                format='json',
            )

        res = await sync_to_async(book_appointment)()
        self.assertEqual(res.status_code, 201)
        appt_id = res.data['id']

        # Faculty receives appointment_created and queue_updated
        fac_events = await collect_events(fac_comm, ['appointment_created', 'queue_updated'])
        self.assertIn('appointment_created', fac_events)
        self.assertIn('queue_updated', fac_events)

        # Student receives appointment_created and my_queue_position_updated
        stu_events = await collect_events(stu_comm, ['appointment_created', 'my_queue_position_updated'])
        self.assertIn('appointment_created', stu_events)
        self.assertIn('my_queue_position_updated', stu_events)

        # Faculty approves appointment
        def approve_appointment():
            self.client.force_authenticate(self.faculty)
            return self.client.patch(
                reverse('appointment-detail', args=[appt_id]),
                {'status': 'APPROVED'},
                format='json',
            )

        res_patch = await sync_to_async(approve_appointment)()
        self.assertEqual(res_patch.status_code, 200)

        # Student receives appointment_updated and my_queue_position_updated
        stu_patch_events = await collect_events(stu_comm, ['appointment_updated', 'my_queue_position_updated'])
        self.assertIn('appointment_updated', stu_patch_events)
        self.assertIn('my_queue_position_updated', stu_patch_events)

        # Faculty also receives queue_updated and appointment_updated
        fac_patch_events = await collect_events(fac_comm, ['appointment_updated', 'queue_updated'])
        self.assertIn('appointment_updated', fac_patch_events)
        self.assertIn('queue_updated', fac_patch_events)

        # Student cancels appointment
        def cancel_appointment():
            self.client.force_authenticate(self.student)
            return self.client.delete(reverse('appointment-detail', args=[appt_id]))

        res_del = await sync_to_async(cancel_appointment)()
        self.assertEqual(res_del.status_code, 204)

        # Faculty receives appointment_deleted and queue_updated
        fac_del_events = await collect_events(fac_comm, ['appointment_deleted', 'queue_updated'])
        self.assertIn('appointment_deleted', fac_del_events)
        self.assertIn('queue_updated', fac_del_events)

        await fac_comm.disconnect()
        await stu_comm.disconnect()

