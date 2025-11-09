import asyncio
import json
import websockets
from playwright.async_api import async_playwright

# 后端WebSocket服务的地址
BACKEND_URL = "ws://127.0.0.1:8000/ws/runner/executor/"


async def run_test(websocket, steps):
    """
  接收到测试步骤后，启动Playwright执行任务
  """
    await websocket.send("执行器收到任务，正在启动浏览器...")
    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=False)  # headless=False可以让我们看到浏览器界面
            page = await browser.new_page()

            # 按顺序执行每一个步骤
            for step in steps:
                action = step.get("action")
                selector = step.get("selector")
                value = step.get("value")

                await websocket.send(f"正在执行: {action}")

                if action == "GOTO":
                    await page.goto(value)
                elif action == "CLICK":
                    await page.click(selector)
                elif action == "INPUT":
                    await page.fill(selector, value)
                elif action == "ASSERT_TEXT":
                    content = await page.text_content(selector)
                    if value in content:
                        await websocket.send(f"断言成功: 元素 '{selector}' 包含文本 '{value}'")
                    else:
                        await websocket.send(f"!!! 断言失败: 元素 '{selector}' 不包含文本 '{value}'")
                        break  # 断言失败，终止测试

            await asyncio.sleep(3)  # 等待3秒，方便我们观察结果
            await browser.close()
            await websocket.send("测试执行完毕。")

    except Exception as e:
        await websocket.send(f"!!! 执行出错: {e}")


async def main():
    """
  主函数，负责连接WebSocket并接收任务
  """
    while True:
        try:
            async with websockets.connect(BACKEND_URL) as websocket:
                print("成功连接到后端服务，等待任务...")
                await websocket.send("执行器已上线")

                #  async for 会一直阻塞在等待新消息，有新消息才会执行，接收方通过 recv() 或 async for 消费消息后，这条消息就“消失”了
                async for message in websocket:
                    # 忽略自己发送的上线消息
                    if message == "执行器已上线":
                        continue
                    
                    print(f"收到任务: {message}")
                    try:
                        # send过来的message是一个字符串，需要转换为Python dict
                        data = json.loads(message)
                        if "steps" in data:
                            # 发现是测试任务，调用执行函数
                            await run_test(websocket, data["steps"])
                    except json.JSONDecodeError:
                        print(f"无法解析收到的消息: {message}")

        except (websockets.exceptions.ConnectionClosedError, ConnectionRefusedError):
            print("连接断开，将在5秒后重试...")
            await asyncio.sleep(5)
        except Exception as e:
            print(f"发生未知错误: {e}")
            print("将在5秒后重试...")
            await asyncio.sleep(5)


if __name__ == "__main__":
    print("执行器启动...")
    asyncio.run(main())
