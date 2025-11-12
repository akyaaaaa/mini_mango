from rest_framework import serializers
from .models import TestCase, TestCaseRun, Executor

class TestCaseSerializer(serializers.ModelSerializer):
    class Meta:
        model = TestCase
        fields = ['id', 'name', 'description', 'steps_data', 'created_at', 'updated_at', 'is_active']
        read_only_fields = ['created_at', 'updated_at']

class ExecutorSerializer(serializers.ModelSerializer):
    class Meta:
        model = Executor
        fields = ['worker_id', 'name', 'status', 'last_seen', 'created_at', 'capabilities']

class TestCaseRunSerializer(serializers.ModelSerializer):
    test_case_name = serializers.CharField(source='test_case.name', read_only=True)
    executor_name = serializers.CharField(source='executor.name', read_only=True)
    
    class Meta:
        model = TestCaseRun
        fields = ['id', 'test_case', 'test_case_name', 'steps_data', 'status', 'executor', 'executor_name', 'created_at', 'updated_at']
        read_only_fields = ['created_at', 'updated_at']
