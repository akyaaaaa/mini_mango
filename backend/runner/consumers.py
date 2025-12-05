from django.utils import timezone
import json
import django_rq
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from django.db import transaction

from .models import Executor, TestCaseRun, TestCase

class TestConsumer(AsyncWebsocketConsumer):
    """
    WebSocket 消费者类，处理前端和执行器的 WebSocket 连接
    
    连接类型：
    1. 前端连接：ws://host/ws/runner/frontend/
    2. 执行器连接：ws://host/ws/runner/executor/{worker_id}/
    """
    
    async def connect(self):
        """
        处理 WebSocket 连接建立
        根据 URL 路由参数判断连接类型（前端 or 执行器）
        """
        # 从 URL 路由中获取参数
        self.role = self.scope['url_route']['kwargs'].get('role')
        self.worker_id = self.scope['url_route']['kwargs'].get('worker_id')
        
        # === 前端连接处理 ===
        if self.role == 'frontend':
            # 将前端连接加入到 'frontend_group' 组
            # 组的作用：可以向组内所有连接广播消息
            self.group_name = 'frontend_group'
            await self.channel_layer.group_add(
                self.group_name,
                self.channel_name  # channel_name 是当前连接的唯一标识
            )
            await self.accept()  # 接受 WebSocket 连接
            print(f"'{self.role}' client connected and joined '{self.group_name}'.")
        
        # === 执行器连接处理 ===
        elif self.worker_id:
            self.role = 'executor'
            # 在数据库中将此执行器标记为 'online'
            # 这样前端就能看到哪些执行器在线
            await self.update_executor_status('online')
            await self.accept()
            print(f"Executor '{self.worker_id}' connected and set to online.")
        
        # === 无效连接 ===
        else:
            # 如果既不是前端也不是执行器，拒绝连接
            await self.close()
            return

    async def disconnect(self, close_code):
        """
        处理 WebSocket 连接断开
        清理资源，更新状态
        """
        # 前端断开连接
        if hasattr(self, 'group_name'):
            print(f"'{self.role}' client disconnected from '{self.group_name}'.")
            # 从组中移除
            await self.channel_layer.group_discard(
                self.group_name,
                self.channel_name
            )
        
        # 执行器断开连接
        elif hasattr(self, 'role') and self.role == 'executor':
            # 将执行器标记为 'offline'
            # 这样前端就能看到执行器已离线
            await self.update_executor_status('offline')
            print(f"Executor '{self.worker_id}' disconnected and set to offline.")

    async def receive(self, text_data=None, bytes_data=None):
        """
        处理接收到的 WebSocket 消息
        根据消息类型和发送者角色进行不同处理
        """
        data = json.loads(text_data)
        message_type = data.get('type')

        # === 前端消息处理 ===
        if self.role == 'frontend':
            # 前端请求执行测试
            if message_type == 'run_test':
                test_case_id = data.get('test_case_id')
                
                # 1. 创建测试执行记录，初始状态为 pending
                # database_sync_to_async 装饰器：将同步的数据库操作转为异步
                new_run = await database_sync_to_async(TestCaseRun.objects.create)(
                    steps_data=data['steps'],
                    status='pending',
                    test_case_id=test_case_id if test_case_id else None
                )

                # 2. 获取测试用例名称，用于日志显示
                test_case_name = 'unknown'
                if test_case_id:
                    try:
                        test_case = await database_sync_to_async(TestCase.objects.get)(pk=test_case_id)
                        test_case_name = test_case.name
                    except Exception as e:
                        print(f"Error getting test case name: {e}")
                
                # 3. 将任务加入 Redis 队列
                # django_rq.get_queue('default') 获取名为 'default' 的队列
                # 队列配置在 settings.py 的 RQ_QUEUES 中
                queue = django_rq.get_queue('default')
                
                # enqueue() 方法：
                # - 第一个参数：要执行的函数路径（字符串）
                # - 后续参数：传递给函数的参数
                # - 返回值：Job 对象（包含任务ID等信息）
                # - 特点：非阻塞，立即返回
                queue.enqueue('tasks.run_test_from_redis', new_run.id, data['steps'], test_case_name)
                
                # 4. 立即向前端返回任务创建成功的消息
                await self.send(text_data=json.dumps({
                    'type': 'task_created',
                    'test_run_id': new_run.id,
                    'test_case_name': test_case_name,
                    'message': f"任务 {new_run.id} ({test_case_name}) 已创建并加入队列。"
                }))
            
            # 前端请求获取在线执行器列表
            elif message_type == 'get_executors':
                executors = await self.get_online_executors()
                await self.send(text_data=json.dumps({
                    'type': 'executors_list',
                    'executors': executors
                }))
        
        # === 执行器消息处理 ===
        elif self.role == 'executor':
            # 执行器发送心跳消息
            # 心跳的作用：让后端知道执行器还活着
            # 如果长时间没有心跳，后端会认为执行器已离线
            if message_type == 'heartbeat':
                await self.update_executor_heartbeat()
                # 可选：回复心跳确认
                await self.send(text_data=json.dumps({
                    'type': 'heartbeat_ack',
                    'message': 'Heartbeat received'
                }))

    async def status_forward(self, event):
        """
        处理来自 Redis Pub/Sub 的状态转发请求
        
        调用流程：
        1. 执行器执行任务时，发布状态到 Redis Pub/Sub
        2. listen_for_updates.py 监听到消息
        3. 通过 channel_layer.group_send() 调用此方法
        4. 此方法将消息转发给前端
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
        
        调用流程同 status_forward
        """
        if self.role == 'frontend':
            await self.send(text_data=json.dumps(event))
    
    # ========== 数据库操作方法（使用装饰器转为异步） ==========
    
    @database_sync_to_async
    def update_executor_status(self, status):
        """
        更新执行器状态（online/offline/busy）
        
        使用 update_or_create 的好处：
        - 如果执行器记录不存在，自动创建
        - 如果已存在，更新状态和心跳时间
        - 避免了先查询再创建/更新的两步操作
        """
        executor, created = Executor.objects.update_or_create(
            worker_id=self.worker_id,  # 查询条件
            defaults={  # 要更新/创建的字段
                'status': status,
                'last_seen': timezone.now()
            }
        )
        if created:
            print(f"New executor '{self.worker_id}' registered in the database.")
        return executor
    
    @database_sync_to_async
    def update_executor_heartbeat(self):
        """
        更新执行器心跳时间
        
        执行器定期（如每10秒）发送心跳，保持 last_seen 时间最新
        前端可以根据 last_seen 判断执行器是否真正在线
        """
        try:
            executor = Executor.objects.get(worker_id=self.worker_id)
            executor.last_seen = timezone.now()
            # update_fields 参数：只更新指定字段，提高性能
            executor.save(update_fields=['last_seen'])
            print(f"Executor '{self.worker_id}' heartbeat updated.")
        except Executor.DoesNotExist:
            print(f"Executor '{self.worker_id}' not found for heartbeat update.")
    
    @database_sync_to_async
    def get_online_executors(self):
        """
        获取所有在线的执行器列表
        
        返回格式化的执行器信息供前端显示
        包括：worker_id, 名称, 状态, 最后心跳时间, 正在执行的任务数
        """
        from datetime import timedelta
        
        print(f"[DEBUG] get_online_executors called")
        
        # 获取所有执行器
        executors = Executor.objects.all()
        print(f"[DEBUG] Found {executors.count()} executors in database")
        result = []
        
        for executor in executors:
            print(f"[DEBUG] Processing executor: {executor.worker_id}")
            # 判断执行器是否真正在线
            # 策略：如果超过 30 秒没有心跳，认为已离线
            # 即使数据库中 status='online'，也要检查心跳时间
            time_diff = timezone.now() - executor.last_seen
            is_online = time_diff < timedelta(seconds=30) and executor.status == 'online'
            
            # 统计该执行器正在执行的任务数
            # test_runs 是反向关联（related_name）
            running_tasks = executor.test_runs.filter(status='running').count()
            
            result.append({
                'worker_id': executor.worker_id,
                'name': executor.name or executor.worker_id,  # 如果没有名称，使用 worker_id
                'status': 'online' if is_online else 'offline',
                'last_seen': executor.last_seen.isoformat(),  # 转为 ISO 格式字符串
                'running_tasks': running_tasks,
                'capabilities': executor.capabilities  # 执行器能力（如浏览器类型）
            })
        
        return result
