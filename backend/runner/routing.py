from django.urls import re_path,path
from . import consumers

websocket_urlpatterns = [
  # re_path(r'^ws/runner/(?P<role>\w+)/$', consumers.TestConsumer.as_asgi()),
    path('ws/runner/<str:role>/', consumers.TestConsumer.as_asgi()),
    # 为执行器新增的路由, <worker_id> 将是 "hostname-name" 格式
    re_path(r'ws/runner/executor/(?P<worker_id>[\w-]+)/$', consumers.TestConsumer.as_asgi()),
]