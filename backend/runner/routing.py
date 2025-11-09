from django.urls import re_path,path
from . import consumers

websocket_urlpatterns = [
  # re_path(r'^ws/runner/(?P<role>\w+)/$', consumers.TestConsumer.as_asgi()),
    path('ws/runner/<str:role>/', consumers.TestConsumer.as_asgi()),
]