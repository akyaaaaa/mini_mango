import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'mini_mango_backend.settings')
django.setup()

from runner.models import TestCaseRun

# 查找所有 running 状态的任务
stuck_tasks = TestCaseRun.objects.filter(status='running')

print(f"找到 {stuck_tasks.count()} 个卡住的任务")

for task in stuck_tasks:
    print(f"修复任务 {task.id}...")
    task.status = 'completed'
    task.save()
    print(f"  任务 {task.id} 已标记为 completed")

print("\n所有卡住的任务已修复！")
