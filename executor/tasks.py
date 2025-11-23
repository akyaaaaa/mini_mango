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

async def run_test_from_redis(job_id, test_run_id, steps,test_case_name='unknown'):
    """
    主要的异步任务函数。
    使用官方的 redis-py 异步客户端（`redis.asyncio`）。
    """
    redis_client = Redis(host=REDIS_HOST, port=REDIS_PORT, password=REDIS_PASSWORD, db=REDIS_DB, decode_responses=True)
    
    await publish_status(redis_client, test_run_id, 'status_update', f"任务({test_case_name})已开始，正在启动浏览器...")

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
            await publish_status(redis_client, test_run_id, 'task_completed', f"任务 {test_case_name}执行完成")

    except Exception as e:
        await publish_status(redis_client, test_run_id, 'task_failed', f"任务 {test_case_name} 执行失败")
        raise
    finally:
        await redis_client.close()

