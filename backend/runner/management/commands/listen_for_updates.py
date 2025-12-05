import json
import redis
from django.core.management.base import BaseCommand
from channels.layers import get_channel_layer
from asgiref.sync import async_to_sync
from django.conf import settings
'''
执行器 在执行任务时，将状态更新发布到一个特定的 Redis 频道（命名为 task_status）。
后端 启动一个独立的监听进程（此进程。通过python manage.py listen_for_updates开启），专门 订阅 这个频道。一旦收到消息，就通过它与前端保持的 WebSocket 连接，将消息转发给前端。
'''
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
        # pubsub()创建一个 Pub/Sub（发布/订阅）客户端对象，用于订阅频道和接收发布到频道的消息。
        # 参数的意思是忽略 `type: 'subscribe'` 的消息（订阅确认消息）
        p = r.pubsub(ignore_subscribe_messages=True)
        # 订阅了task_status频道，如果频道不存在，会自动创建
        p.subscribe('task_status')

        self.stdout.write(self.style.SUCCESS('Listening for status updates...'))

        for message in p.listen():
            try:
                data = json.loads(message['data'])
                #  获取 Django Channels 层
                channel_layer = get_channel_layer()
                
                message_type = data.get('type')
                test_run_id = data.get('test_run_id')
                
                # === 处理数据库更新请求 ===
                if message_type == 'update_test_run':
                    # 执行器请求更新 TestCaseRun 状态
                    from runner.models import TestCaseRun, Executor
                    
                    try:
                        test_run = TestCaseRun.objects.get(id=test_run_id)
                        new_status = data.get('status')
                        executor_id = data.get('executor_id')
                        
                        # 更新状态
                        if new_status:
                            test_run.status = new_status
                        
                        # 关联执行器
                        if executor_id:
                            try:
                                executor = Executor.objects.get(worker_id=executor_id)
                                test_run.executor = executor
                            except Executor.DoesNotExist:
                                self.stdout.write(self.style.WARNING(f"Executor {executor_id} not found"))
                        
                        test_run.save()
                        self.stdout.write(f"Updated TestCaseRun {test_run_id}: status={new_status}, executor={executor_id}")
                    
                    except TestCaseRun.DoesNotExist:
                        self.stderr.write(self.style.ERROR(f"TestCaseRun {test_run_id} not found"))
                    except Exception as e:
                        self.stderr.write(self.style.ERROR(f"Failed to update TestCaseRun: {e}"))
                
                # === 转发状态更新到前端 ===
                elif message_type == 'status_update':
                    async_to_sync(channel_layer.group_send)(
                        'frontend_group',
                        {
                            'type': 'status_forward',
                            'test_run_id': test_run_id,
                            'message': data.get('message')
                        }
                    )
                    self.stdout.write(f"Forwarded status update for task {test_run_id}")
                
                # === 转发任务完成/失败通知到前端 ===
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
                    self.stdout.write(f"Forwarded completion notification for task {test_run_id}")

            except (json.JSONDecodeError, KeyError) as e:
                self.stderr.write(self.style.ERROR(f"Could not process message: {message['data']}. Error: {e}"))
