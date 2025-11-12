from django.shortcuts import render
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status
from .models import TestCase, TestCaseRun, Executor
from .serializers import TestCaseSerializer, TestCaseRunSerializer, ExecutorSerializer

@api_view(['GET', 'POST'])
def test_case_list(request):
    """获取所有测试用例或创建新的测试用例"""
    if request.method == 'GET':
        test_cases = TestCase.objects.filter(is_active=True).order_by('-created_at')
        serializer = TestCaseSerializer(test_cases, many=True)
        return Response(serializer.data)
    
    elif request.method == 'POST':
        serializer = TestCaseSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

@api_view(['GET', 'PUT', 'DELETE'])
def test_case_detail(request, pk):
    """获取、更新或删除单个测试用例"""
    try:
        test_case = TestCase.objects.get(pk=pk)
    except TestCase.DoesNotExist:
        return Response({'error': '测试用例不存在'}, status=status.HTTP_404_NOT_FOUND)
    
    if request.method == 'GET':
        serializer = TestCaseSerializer(test_case)
        return Response(serializer.data)
    
    elif request.method == 'PUT':
        serializer = TestCaseSerializer(test_case, data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
    elif request.method == 'DELETE':
        test_case.delete()
        return Response({'message': '测试用例删除成功'}, status=status.HTTP_204_NO_CONTENT)

@api_view(['GET'])
def test_case_run_list(request):
    """获取测试执行记录"""
    test_runs = TestCaseRun.objects.select_related('test_case', 'executor').order_by('-created_at')
    serializer = TestCaseRunSerializer(test_runs, many=True)
    return Response(serializer.data)

@api_view(['GET'])
def executor_list(request):
    """获取所有执行器"""
    executors = Executor.objects.all().order_by('-last_seen')
    serializer = ExecutorSerializer(executors, many=True)
    return Response(serializer.data)
