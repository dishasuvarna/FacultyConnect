import json
from channels.generic.websocket import AsyncWebsocketConsumer


class AvailabilityConsumer(AsyncWebsocketConsumer):

  async def connect(self):
    self.room_group_name = 'faculty_updates'
    await self.channel_layer.group_add(self.room_group_name, self.channel_name)
    await self.accept()

  async def disconnect(self, close_code):
    await self.channel_layer.group_discard(
        self.room_group_name, self.channel_name
    )

  async def availability_update(self, event):
    await self.send(
        text_data=json.dumps({
            'type': 'AVAILABILITY_CHANGE',
            'data': event['data'],
        })
    )