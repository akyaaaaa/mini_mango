from django.db import models
from django.utils import timezone

class TestCase(models.Model):
    """测试用例模型"""
    name = models.CharField(max_length=200, verbose_name="用例名称")
    description = models.TextField(blank=True, verbose_name="用例描述")
    steps_data = models.JSONField(verbose_name="步骤数据")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="创建时间")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="更新时间")
    is_active = models.BooleanField(default=True, verbose_name="是否启用")
    
    def __str__(self):
        return self.name

class Executor(models.Model):
    """
    执行器模型，用于记录和管理所有可用的执行器。
    """
    STATUS_CHOICES = [
        ('online', '在线'),
        ('offline', '离线'),
        ('busy', '忙碌'),
    ]
    # 使用客户端生成的唯一ID作为主键，确保稳定性
    worker_id = models.CharField(max_length=100, unique=True, primary_key=True)
    name = models.CharField(max_length=100, blank=True, verbose_name="执行器名称")
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='offline')
    last_seen = models.DateTimeField(auto_now=True, verbose_name="最后心跳时间")
    created_at = models.DateTimeField(default=timezone.now, verbose_name="创建时间")
    capabilities = models.JSONField(default=list, blank=True, verbose_name="执行能力")
    
    def __str__(self):
        name_display = self.name if self.name else self.worker_id
        return f"执行器 {name_display} ({self.status})"

class TestCaseRun(models.Model):
    """
    测试用例执行记录模型。
    """
    STATUS_CHOICES = [
        ('pending', '待处理'),
        ('running', '执行中'),
        ('completed', '已完成'),
        ('failed', '失败'),
    ]
    # 存储前端发来的完整步骤
    steps_data = models.JSONField()
    # 任务状态
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='pending')
    # 使用外键关联到具体的执行器实例
    executor = models.ForeignKey(
        Executor,
        on_delete=models.SET_NULL, # 如果执行器被删除，任务记录中的关联字段设为NULL
        null=True,
        blank=True,
        related_name='test_runs',
        verbose_name="执行器"
    )
    # 关联到测试用例（可选）
    test_case = models.ForeignKey(
        TestCase,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='test_runs',
        verbose_name="关联用例"
    )
    # 创建时间
    created_at = models.DateTimeField(auto_now_add=True)
    # 更新时间
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        if self.test_case:
            return f"Run {self.id} - {self.test_case.name} - {self.status}"
        return f"Run {self.id} - {self.status}"
