from django.urls import path
from . import views

urlpatterns = [
    path('test-cases/', views.test_case_list, name='test-case-list'),
    path('test-cases/<int:pk>/', views.test_case_detail, name='test-case-detail'),
    path('test-runs/', views.test_case_run_list, name='test-case-run-list'),
    path('executors/', views.executor_list, name='executor-list'),
]
