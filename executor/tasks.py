import json
import asyncio
from redis.asyncio import Redis
from playwright.async_api import async_playwright

# Redis 连接详细信息
REDIS_HOST = 'redis-14866.crce178.ap-east-1-1.ec2.cloud.redislabs.com'
REDIS_PORT = 14866
REDIS_PASSWORD = 'EhYaj5toT2CGKHiIFwgDQ7SPt9FLC2oU'
REDIS_DB = 0

async def publish_status(redis_client, test_run_id, message_type, message):
    """异步将状态更新发布到 Redis 'task_status' 通道."""
    payload = {
        'type': message_type,
        'test_run_id': test_run_id,
        'message': message
    }
    # 创建了一个'task_status' 频道。因为这个'task_status' 频道在listen_for_updates.py中已经创建。所以直接用
    await redis_client.publish('task_status', json.dumps(payload))

async def update_test_run_status(redis_client, test_run_id, status, executor_id=None):
    """
    通过 Redis Pub/Sub 发送数据库更新请求
    
    执行器不直接访问数据库，而是发送消息给后端
    后端的 listen_for_updates.py 会监听并更新数据库
    
    参数：
    - redis_client: Redis 客户端
    - test_run_id: TestCaseRun 记录ID
    - status: 新状态 (running/completed/failed)
    - executor_id: 执行器ID（可选）
    """
    payload = {
        'type': 'update_test_run',
        'test_run_id': test_run_id,
        'status': status,
        'executor_id': executor_id
    }
    # 发布到 task_status 频道，后端会监听并处理
    await redis_client.publish('task_status', json.dumps(payload))
    print(f"Sent update request: TestCaseRun {test_run_id} -> status={status}, executor={executor_id}")


async def run_test_from_redis(job_id, test_run_id, steps, test_case_name='unknown', worker_id=None):
    """
    主要的异步任务函数 - 执行浏览器自动化测试
    
    参数：
    - job_id: RQ 任务ID
    - test_run_id: 数据库中的 TestCaseRun 记录ID
    - steps: 测试步骤列表
    - test_case_name: 测试用例名称（用于日志显示）
    - worker_id: 执行器ID（可选，如果不提供则自动生成）
    
    工作流程：
    1. 连接 Redis（用于发布状态更新）
    2. 获取当前执行器的 worker_id
    3. 更新数据库：记录任务被哪个执行器执行，状态改为 running
    4. 启动 Playwright 浏览器
    5. 逐步执行测试步骤
    6. 发布状态更新到 Redis Pub/Sub
    7. 完成后更新数据库状态为 completed 或 failed
    """
    # 连接 Redis（用于发布状态更新）
    redis_client = Redis(host=REDIS_HOST, port=REDIS_PORT, password=REDIS_PASSWORD, db=REDIS_DB, decode_responses=True)
    
    # 获取当前执行器的 worker_id
    # 如果没有传入，则根据主机名生成
    if not worker_id:
        import socket
        hostname = socket.gethostname()
        worker_id = f"{hostname}-worker"
    
    # 通过 Redis 发送数据库更新请求：任务状态改为 running，关联执行器
    await update_test_run_status(redis_client, test_run_id, 'running', worker_id)
    
    # 发布任务开始消息
    await publish_status(redis_client, test_run_id, 'status_update', f"任务({test_case_name})已被执行器 {worker_id} 接收，正在启动浏览器...")

    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=False)
            page = await browser.new_page()

            for step in steps:
                action = step.get("action")
                selector = step.get("selector")
                value = step.get("value")

                await publish_status(redis_client, test_run_id, 'status_update', f"任务({test_case_name}):正在执行: {action}")

                if action == "GOTO":
                    await page.goto(value)
                elif action == "CLICK":
                    await page.click(selector)
                elif action == "INPUT":
                    await page.fill(selector, value)
                elif action == "ASSERT_TEXT":
                    content = await page.text_content(selector)
                    if value in content:
                        await publish_status(redis_client, test_run_id, 'status_update', f"任务({test_case_name}): 断言成功: 元素 '{selector}' 包含文本 '{value}'")
                    else:
                        await publish_status(redis_client, test_run_id, 'status_update', f"任务({test_case_name}): !!! 断言失败: 元素 '{selector}' 不包含文本 '{value}'")
                        raise AssertionError(f"Assertion failed for selector '{selector}'")
            
            await asyncio.sleep(3) # 保持浏览器打开 3 秒即可查看结果
            await browser.close()
            
            # 通过 Redis 发送数据库更新请求：任务状态改为 completed
            await update_test_run_status(redis_client, test_run_id, 'completed')
            await publish_status(redis_client, test_run_id, 'task_completed', f"任务 {test_case_name}执行完成")

    except Exception as e:
        # 通过 Redis 发送数据库更新请求：任务状态改为 failed
        await update_test_run_status(redis_client, test_run_id, 'failed')
        await publish_status(redis_client, test_run_id, 'task_failed', f"任务 {test_case_name} 执行失败: {str(e)}")
        raise
    finally:
        await redis_client.close()

