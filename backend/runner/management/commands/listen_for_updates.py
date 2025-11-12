import json
import redis
from django.core.management.base import BaseCommand
from channels.layers import get_channel_layer
from asgiref.sync import async_to_sync
from django.conf import settings

class Command(BaseCommand):
    help = 'Listens for Redis Pub/Sub messages and forwards them to Channels.'

    def handle(self, *args, **options):
        redis_conf = settings.RQ_QUEUES['default']
        r = redis.Redis(
            host=redis_conf['HOST'],
            port=redis_conf['PORT'],
            db=redis_conf.get('DB', 0),
            password=redis_conf.get('PASSWORD')
        )
        p = r.pubsub(ignore_subscribe_messages=True)
        p.subscribe('task_status')

        self.stdout.write(self.style.SUCCESS('Listening for status updates...'))

        for message in p.listen():
            try:
                data = json.loads(message['data'])
                channel_layer = get_channel_layer()
                
                message_type = data.get('type')
                test_run_id = data.get('test_run_id')
                
                if message_type == 'status_update':
                    async_to_sync(channel_layer.group_send)(
                        'frontend_group',
                        {
                            'type': 'status.forward',
                            'test_run_id': test_run_id,
                            'message': data.get('message')
                        }
                    )
                elif message_type in ['task_completed', 'task_failed']:
                    status = 'completed' if message_type == 'task_completed' else 'failed'
                    async_to_sync(channel_layer.group_send)(
                        'frontend_group',
                        {
                            'type': 'task_finished_notification',
                            'test_run_id': test_run_id,
                            'status': status,
                            'message': data.get('message', f"任务 {test_run_id} {status}.")
                        }
                    )
                
                self.stdout.write(f"Forwarded message for task {test_run_id}")

            except (json.JSONDecodeError, KeyError) as e:
                self.stderr.write(self.style.ERROR(f"Could not process message: {message['data']}. Error: {e}"))
