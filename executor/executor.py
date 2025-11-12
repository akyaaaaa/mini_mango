import asyncio
import json
import websockets
import uuid # Add this import
from playwright.async_api import async_playwright
from datetime import datetime
import os
import configparser

# 后端WebSocket服务的地址
BACKEND_URL = "ws://127.0.0.1:8000/ws/runner/executor/"

# 执行器配置文件路径
CONFIG_FILE = "executor_config.json"

def get_persistent_worker_id():
    """获取持久化的执行器ID"""
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                config = json.load(f)
                return config.get('worker_id', str(uuid.uuid4()))
        except (json.JSONDecodeError, KeyError):
            pass
    
    # 首次运行，生成新的ID并保存
    worker_id = str(uuid.uuid4())
    worker_config = {
        'worker_id': worker_id,
        'created_at': datetime.now().isoformat(),
        'name': f'Executor-{worker_id[:8]}'
    }
    
    with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
        json.dump(worker_config, f, indent=2, ensure_ascii=False)
    
    return worker_id

# 获取持久化的执行器ID
WORKER_ID = get_persistent_worker_id()

async def run_test(websocket, test_run_id,steps):
    """
  接收到测试步骤后，启动Playwright执行任务
  """
    await websocket.send(json.dumps({
        "type": "status", 
        "test_run_id": test_run_id,  # 包含 test_run_id
        "message": f"执行器 {WORKER_ID} 收到任务，正在启动浏览器..."
    }))
    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=False)  # headless=False可以让我们看到浏览器界面
            page = await browser.new_page()

            # 按顺序执行每一个步骤
            for step in steps:
                action = step.get("action")
                selector = step.get("selector")
                value = step.get("value")

                # await websocket.send(json.dumps({"type": "status", "message": f"执行器 {WORKER_ID} 正在执行: {action}"}))
                await websocket.send(json.dumps({
                    "type": "status",
                    "test_run_id": test_run_id,  # 添加这一行
                    "message": f"执行器 {WORKER_ID} 正在执行: {action}"
                }))
                if action == "GOTO":
                    await page.goto(value)
                elif action == "CLICK":
                    await page.click(selector)
                elif action == "INPUT":
                    await page.fill(selector, value)
                elif action == "ASSERT_TEXT":
                    content = await page.text_content(selector)
                    if value in content:
                        await websocket.send(json.dumps({"type": "status", "message": f"执行器 {WORKER_ID} 断言成功: 元素 '{selector}' 包含文本 '{value}'"}))
                    else:
                        await websocket.send(json.dumps({"type": "status", "message": f"!!! 执行器 {WORKER_ID} 断言失败: 元素 '{selector}' 不包含文本 '{value}'"}))
                        break  # 断言失败，终止测试

            await asyncio.sleep(3)  # 等待3秒，方便我们观察结果
            await browser.close()
            # await websocket.send(json.dumps({"type": "status", "message": f"执行器 {WORKER_ID} 测试执行完毕。"}))
            await websocket.send(json.dumps({
                "type": "task_completed",
                "test_run_id": test_run_id,
                "message": f"任务 {test_run_id} 执行完成"
            }))

    except Exception as e:
        # await websocket.send(json.dumps({"type": "status", "message": f"!!! 执行器 {WORKER_ID} 执行出错: {e}"}))
        await websocket.send(json.dumps({
            "type": "task_failed", 
            "test_run_id": test_run_id,
            "message": f"任务 {test_run_id} 执行失败: {e}"
        }))

async def main():
    """
  主函数，负责连接WebSocket并接收任务
  """
    while True:
        try:
            async with websockets.connect(BACKEND_URL) as websocket:
                # 注册执行器
                await websocket.send(json.dumps(
                    {
                        "type": "register",
                        "worker_id": WORKER_ID,
                        "name": f"执行器-{WORKER_ID[:8]}",  # 添加 name 字段
                        "capabilities": ["browser_automation", "web_testing"]  # 可选
                    }
                    ))
                print(f"执行器 {WORKER_ID} 成功连接到后端服务并注册，等待任务...")
                # async for 中 message 用过就会消失，执行器启动后就一直在等待消息
                async for message in websocket:
                    try:
                        data = json.loads(message)
                        message_type = data.get('type')
                        if message_type == 'execute_task':
                            # 传递 test_run_id 给 run_test 函数
                            await run_test(websocket, data.get('test_run_id'), data.get('steps'))
                        print(f"执行器 {WORKER_ID} 收到任务: {message}")
                    except json.JSONDecodeError:
                        print(f"执行器 {WORKER_ID} 无法解析收到的消息: {message}")

        except (websockets.exceptions.ConnectionClosedError, ConnectionRefusedError):
            print(f"执行器 {WORKER_ID} 连接断开，将在5秒后重试...")
            await asyncio.sleep(5)
        except Exception as e:
            print(f"执行器 {WORKER_ID} 发生未知错误: {e}")
            print("将在5秒后重试...")
            await asyncio.sleep(5)


if __name__ == "__main__":
    print(f"执行器 {WORKER_ID} 启动...")
    asyncio.run(main())
