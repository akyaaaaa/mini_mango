import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'mini_mango_backend.settings')
django.setup()

from runner.models import TestCaseRun, Executor

print("=" * 60)
print("检查任务状态")
print("=" * 60)

# 检查所有任务
runs = TestCaseRun.objects.all().order_by('-created_at')[:10]
print(f"\n最近10个任务:")
for run in runs:
    executor_name = run.executor.worker_id if run.executor else "未分配"
    print(f"  ID: {run.id}, 状态: {run.status}, 执行器: {executor_name}, 创建时间: {run.created_at}")

# 检查 running 状态的任务
running_tasks = TestCaseRun.objects.filter(status='running')
print(f"\n正在执行的任务数: {running_tasks.count()}")
for task in running_tasks:
    executor_name = task.executor.worker_id if task.executor else "未分配"
    print(f"  ID: {task.id}, 执行器: {executor_name}, 创建时间: {task.created_at}")

# 检查执行器
print(f"\n执行器列表:")
executors = Executor.objects.all()
for executor in executors:
    running_count = executor.test_runs.filter(status='running').count()
    print(f"  {executor.worker_id}: 状态={executor.status}, 正在执行={running_count}")
