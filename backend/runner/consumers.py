import json
from channels.generic.websocket import AsyncWebsocketConsumer
# 继承AsyncWebsocketConsumer 表示异步
class TestConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        """
        客户端连接时调用。
        根据URL中的角色，将客户端加入不同的组。
        """
        # self.role = self.scope['url_route']['kwargs'].get('role')
        # role在routing.py中被捕获
        self.role = self.scope['url_route']['kwargs']['role']

        if self.role == 'frontend':
            self.group_name = 'frontend_group'
        elif self.role == 'executor':
            self.group_name = 'executor_group'
        else:
            # 如果角色未知，则拒绝连接
            await self.close()
            return

        # 加入对应的组
        await self.channel_layer.group_add(
            self.group_name,
            self.channel_name
        )
        await self.accept()
        print(f"'{self.role}' client connected and joined '{self.group_name}'.")

    async def disconnect(self, close_code):
        """
        客户端断开连接时调用。
        """
        if hasattr(self, 'group_name'):
            print(f"'{self.role}' client disconnected from '{self.group_name}'.")
            await self.channel_layer.group_discard(
                self.group_name,
                self.channel_name
            )
    # 字符串就是text_data，二进制消息就是bytes_data
    async def receive(self,text_data=None, bytes_data=None):
        """
        从客户端接收消息时调用。
        根据角色，将消息转发到另一个角色的组。
        group_send(group, message_dict),message_dict（字典）：要发送的消息内容，必须包含一个特殊的键 'type',
        'type' 的值是一个 点分字符串（如 'task.forward'）,
        Channels 会自动将其转换为 下划线命名的方法名：
        'task.forward' → 查找名为 task_forward 的异步方法
        'status.update' → 查找 status_update 方法
        如果找不到对应方法，会抛出异常（通常你会看到 AttributeError）,找到方法后，会把group_send的第二个参数也就是整个字典作为方法的参数执行
        """
        if self.role == 'frontend':
            # 前端发送的是任务，转发给执行器组内的所有执行器执行，注意这里是执行器组
            await self.channel_layer.group_send(
                'executor_group',
                {
                    'type': 'task.forward',  # 消息类型，用于调用处理函数
                    'message': text_data
                }
            )
        elif self.role == 'executor':
            # 执行器发送的消息，转发给客户端显示出来
            await self.channel_layer.group_send(
                'frontend_group',
                {
                    'type': 'status.forward', # 消息类型
                    'message': text_data
                }
            )

    # --- Group Message Handlers ---
    # 这些方法用于处理从 Channel Layer 的组中收到的消息

    async def task_forward(self, event):
        """
        处理来自前端的任务转发请求。
        将消息发送给本消费者实例对应的执行器客户端。
        """
        message = event['message']
        
        await self.send(text_data=message)

    async def status_forward(self, event):
        """
        处理来自执行器的状态转发请求。
        将消息发送给本消费者实例对应的浏览器客户端。
        """
        message = event['message']
        # 发送消息到客户端
        await self.send(text_data=message)
