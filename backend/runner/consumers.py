from django.utils import timezone
import json
import django_rq
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from django.db import transaction

from .models import Executor, TestCaseRun,TestCase

class TestConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.role = self.scope['url_route']['kwargs'].get('role')
        self.worker_id = self.scope['url_route']['kwargs'].get('worker_id')
        if self.role == 'frontend':
            self.group_name = 'frontend_group'
            await self.channel_layer.group_add(
                self.group_name,
                self.channel_name
            )
            await self.accept()
            print(f"'{self.role}' client connected and joined '{self.group_name}'.")
        # 如果执行器连接
        elif self.worker_id:
            self.role = 'executor'
            # 在数据库中将此执行器标记为 'online'
            await self.update_executor_status('online')
            await self.accept()
            print(f"Executor '{self.worker_id}' connected and set to online.")
        else:
            await self.close()
            return

    async def disconnect(self, close_code):
        if hasattr(self, 'group_name'):
            print(f"'{self.role}' client disconnected from '{self.group_name}'.")
            await self.channel_layer.group_discard(
                self.group_name,
                self.channel_name
            )
        elif hasattr(self, 'role') and self.role == 'executor':
            # 执行器断开连接，将其标记为 'offline'
            await self.update_executor_status('offline')
            print(f"Executor '{self.worker_id}' disconnected and set to offline.")

    async def receive(self, text_data=None, bytes_data=None):
        data = json.loads(text_data)
        message_type = data.get('type')

        if self.role == 'frontend':
            if message_type == 'run_test': # 前端发送运行测试的请求
                test_case_id = data.get('test_case_id')
                
                new_run = await database_sync_to_async(TestCaseRun.objects.create)(
                    steps_data=data['steps'],
                    status='pending',
                    test_case_id=test_case_id if test_case_id else None
                )

                test_case_name = 'unknown'
                if test_case_id:
                    try:
                        test_case = await database_sync_to_async(TestCase.objects.get)(pk=test_case_id)
                        test_case_name = test_case.name
                    except Exception as e:
                        print(f"Error getting test case name: {e}")
                # 使用 django_rq 将任务加入队列,这个default是写在settings.py中的
                queue = django_rq.get_queue('default')
                # enqueue(my_task_function),非阻塞。将一个 Python 函数（my_task_function）作为后台任务，异步提交到 Redis 队列中，由独立的 RQ Worker 进程稍后执行
                # 创建“作业” (Job)：它将这个“函数路径字符串”和“打包好的参数”组合成一个“作业”对象。
                queue.enqueue('tasks.run_test_from_redis', new_run.id, data['steps'],test_case_name)
                
                await self.send(text_data=json.dumps({
                    'type': 'task_created',
                    'test_run_id': new_run.id,
                    'message': f"任务 {new_run.id} 已创建并加入队列。"
                }))

    async def status_forward(self, event):
        """
        处理来自Redis Pub/Sub的状态转发请求。
        """
        if self.role == 'frontend':
            await self.send(text_data=json.dumps({
                'type': 'status_update',
                'test_run_id': event.get('test_run_id'),
                'message': event.get('message')
            }))

    async def task_finished_notification(self, event):
        """
        前端收到任务完成/失败的通知
        """
        if self.role == 'frontend':
            await self.send(text_data=json.dumps(event))
    
     # --- 新增的数据库操作方法 ---
    @database_sync_to_async
    def update_executor_status(self, status):
         # 使用 update_or_create 来创建或更新执行器记录
         executor, created = Executor.objects.update_or_create(
             worker_id=self.worker_id,
             defaults={
                 'status': status,
                 'last_seen': timezone.now() # last_seen 会自动更新，这里是显式更新
             }
         )
         if created:
             print(f"New executor '{self.worker_id}' registered in the database.")

