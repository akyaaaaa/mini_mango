import json
import redis
from playwright.sync_api import sync_playwright
import os

# Redis connection details (should match backend configuration)
REDIS_HOST = 'redis-14866.crce178.ap-east-1-1.ec2.cloud.redislabs.com'
REDIS_PORT = 14866
REDIS_PASSWORD = 'EhYaj5toT2CGKHiIFwgDQ7SPt9FLC2oU'
REDIS_DB = 0

def get_redis_connection():
    return redis.Redis(
        host=REDIS_HOST,
        port=REDIS_PORT,
        db=REDIS_DB,
        password=REDIS_PASSWORD
    )

def publish_status(r, test_run_id, message_type, message):
    """Publishes a status update to the Redis 'task_status' channel."""
    payload = {
        'type': message_type,
        'test_run_id': test_run_id,
        'message': message
    }
    r.publish('task_status', json.dumps(payload))

def run_test_from_redis(test_run_id, steps):
    """
    The main task function executed by the RQ worker.
    Receives test steps, runs them using Playwright, and sends status updates via Redis Pub/Sub.
    """
    r = get_redis_connection()
    
    publish_status(r, test_run_id, 'status_update', "任务已开始，正在启动浏览器...")

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=False)
            page = browser.new_page()

            for step in steps:
                action = step.get("action")
                selector = step.get("selector")
                value = step.get("value")

                publish_status(r, test_run_id, 'status_update', f"正在执行: {action}")

                if action == "GOTO":
                    page.goto(value)
                elif action == "CLICK":
                    page.click(selector)
                elif action == "INPUT":
                    page.fill(selector, value)
                elif action == "ASSERT_TEXT":
                    content = page.text_content(selector)
                    if value in content:
                        publish_status(r, test_run_id, 'status_update', f"断言成功: 元素 '{selector}' 包含文本 '{value}'")
                    else:
                        publish_status(r, test_run_id, 'status_update', f"!!! 断言失败: 元素 '{selector}' 不包含文本 '{value}'")
                        raise AssertionError(f"Assertion failed for selector '{selector}'")

            browser.close()
            publish_status(r, test_run_id, 'task_completed', f"任务 {test_run_id} 执行完成")

    except Exception as e:
        publish_status(r, test_run_id, 'task_failed', f"任务 {test_run_id} 执行失败: {e}")
        # Re-raise the exception to make the job fail in RQ
        raise
