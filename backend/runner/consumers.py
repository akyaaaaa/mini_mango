import json
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from django.db import transaction

from .models import Executor, TestCaseRun

class TestConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.role = self.scope['url_route']['kwargs'].get('role')
        self.worker_id = None # 初始化 worker_id

        if self.role == 'frontend':
            self.group_name = 'frontend_group'
        elif self.role == 'executor':
            self.group_name = 'executor_group'
        else:
            await self.close()
            return

        await self.channel_layer.group_add(
            self.group_name,
            self.channel_name
        )
        await self.accept()
        print(f"'{self.role}' client connected and joined '{self.group_name}'.")

    async def disconnect(self, close_code):
        if hasattr(self, 'group_name'):
            print(f"'{self.role}' client disconnected from '{self.group_name}'.")
            await self.channel_layer.group_discard(
                self.group_name,
                self.channel_name
            )
        
        # 如果是执行器断开连接，更新其状态为 offline
        if self.role == 'executor' and self.worker_id:
            await self._update_executor_status(self.worker_id, 'offline')

    async def receive(self, text_data=None, bytes_data=None):
        data = json.loads(text_data)
        message_type = data.get('type')

        if self.role == 'frontend':
            if message_type == 'run_test': # 前端发送运行测试的请求
                # 检查是否是用例执行
                test_case_id = data.get('test_case_id')
                
                # 创建新的待处理任务
                new_run = await database_sync_to_async(TestCaseRun.objects.create)(
                    steps_data=data['steps'],
                    status='pending',
                    test_case_id=test_case_id if test_case_id else None
                )
                # 通知执行器组有新任务
                await self.channel_layer.group_send(
                    'executor_group',
                    {
                        'type': 'new.task.notification',
                        'test_run_id': new_run.id
                    }
                )
                # 同时通知前端任务已创建
                await self.send(text_data=json.dumps({
                    'type': 'task_created',
                    'test_run_id': new_run.id,
                    'message': f"任务 {new_run.id} 已创建，等待执行器认领。"
                }))
            # else: handle other frontend messages if any

        elif self.role == 'executor':
            if message_type == 'register':
                self.worker_id = data.get('worker_id')
                if self.worker_id:
                    # 注册或更新执行器状态为 online
                    await self._get_or_create_executor(
                        self.worker_id,
                        'online',
                        name=data.get('name'),
                        capabilities=data.get('capabilities', [])
                        )
                    print(f"Executor {self.worker_id} registered/updated to online.")
                else:
                    print("Executor registration failed: worker_id missing.")
                    await self.close() # 关闭连接如果注册信息不完整
            elif message_type == 'status': # 执行器发送状态更新
                # 转发状态给前端组
                if data.get('test_run_id'):
                    await self.channel_layer.group_send(
                        'frontend_group',
                        {
                            'type': 'status.forward',
                            'message': data.get('message'),
                            'test_run_id': data.get('test_run_id') # 假设执行器会带上任务ID
                        }
                    )
                    # 可以在这里更新 TestCaseRun 的状态，如果执行器发送了更详细的状态
                    # 例如：await self._update_test_run_status(data.get('test_run_id'), 'running', message=data.get('message'))
                else:
                    await self.channel_layer.group_send(
                        'frontend_group',
                        {
                            'type': 'status.forward',
                            'message': data.get('message'),
                            # 发的普通消息没有任务id
                        }
                    )
            elif message_type == 'task_completed' or message_type == 'task_failed':
                # 执行器报告任务完成或失败
                status = 'completed' if message_type == 'task_completed' else 'failed'
                test_run_id = data.get('test_run_id')
                if test_run_id:
                    await self._update_test_run_status(test_run_id, status)
                    await self.channel_layer.group_send(
                        'frontend_group',
                        {
                            'type': 'task_finished_notification',
                            'test_run_id': test_run_id,
                            'status': status,
                            'message': data.get('message', f"任务 {test_run_id} {status}.")
                        }
                    )
                await self._update_executor_status(self.worker_id, 'online') # 任务完成后设为在线
            # else: handle other executor messages if any

    # --- Group Message Handlers ---

    async def new_task_notification(self, event):
        """
        处理来自前端的新任务通知。
        执行器收到通知后尝试抢单。
        """
        if self.role == 'executor' and self.worker_id: # 确保是已注册的执行器
            claimed_task = await self._claim_task(event['test_run_id'])
            if claimed_task:
                # 抢单成功，将任务数据发送给自己的执行器客户端
                await self.send(text_data=json.dumps({
                    'type': 'execute_task',
                    'test_run_id': claimed_task.id,
                    'steps': claimed_task.steps_data
                }))
                print(f"Executor {self.worker_id} claimed task {claimed_task.id}.")
            # else: 抢单失败，说明任务已被其他执行器认领，无需操作

    async def status_forward(self, event):
        """
        处理来自执行器的状态转发请求。
        将消息发送给本消费者实例对应的浏览器客户端。
        """
        if self.role == 'frontend': # 确保是前端消费者
            await self.send(text_data=json.dumps({
                'type': 'status_update',
                'test_run_id': event.get('test_run_id'),
                'message': event.get('message')
            }))

    async def task_created(self, event):
        """
        前端收到任务创建成功的通知
        """
        if self.role == 'frontend':
            await self.send(text_data=json.dumps(event))

    async def task_finished_notification(self, event):
        """
        前端收到任务完成/失败的通知
        """
        if self.role == 'frontend':
            await self.send(text_data=json.dumps(event))

    # --- Database Helper Methods ---

    @database_sync_to_async
    def _get_or_create_executor(self, worker_id, status='online',**kwargs):
        executor, created = Executor.objects.get_or_create(
            worker_id=worker_id,
            defaults={
                'status': status,
                'name': kwargs.get('name', f'执行器-{worker_id[:8]}'),
                'capabilities': kwargs.get('capabilities', [])
                }
        )
        if not created:
            executor.status = status
            # 更新其他信息
            if kwargs.get('name'):
                executor.name = kwargs.get('name')
            if kwargs.get('capabilities'):
                executor.capabilities = kwargs.get('capabilities')
            executor.save()
        return executor
    
    @database_sync_to_async
    def _update_executor_status(self, worker_id, status):
        try:
            executor = Executor.objects.get(worker_id=worker_id)
            executor.status = status
            executor.save()
            print(f"Executor {worker_id} status updated to {status}.")
        except Executor.DoesNotExist:
            print(f"Executor {worker_id} not found for status update.")

    @database_sync_to_async
    def _claim_task(self, test_run_id):
        with transaction.atomic():
            """
            select_for_update(),行级排他锁
            transaction.atomic() —— 数据库事务,意思是只有所包含事务全部成功执行完了，才会生效，要是其中一行代码错误，那么其它所有代码产生的效果都将回滚
            """
            # 尝试获取指定ID的待处理任务，并锁定
            task = TestCaseRun.objects.select_for_update().filter(
                id=test_run_id,
                status='pending'
            ).first()
            if task:
                # 确保执行器已注册并有 worker_id
                executor_instance = Executor.objects.get(worker_id=self.worker_id)
                task.status = 'running'
                task.executor = executor_instance # 关联到 Executor 实例
                task.save()
                # 更新执行器状态为 busy
                executor_instance.status = 'busy'
                executor_instance.save()
                return task
        # 没有抢到的直接返回空
        return None

    @database_sync_to_async
    def _update_test_run_status(self, test_run_id, status, message=None):
        try:
            test_run = TestCaseRun.objects.get(id=test_run_id)
            test_run.status = status
            # 可以添加一个字段来存储消息
            # if message:
            #     test_run.log_message = message
            test_run.save()
            print(f"Test run {test_run_id} status updated to {status}.")
        except TestCaseRun.DoesNotExist:
            print(f"Test run {test_run_id} not found for status update.")
