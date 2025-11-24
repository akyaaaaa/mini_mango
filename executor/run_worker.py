import asyncio
import functools
from rq import Queue
from redis import Redis
import tasks
import traceback
import websockets 
import os         
import socket     
import argparse
# ---配置---
# 并发限制：同时运行的浏览器数量。
# 根据您机器的 CPU 和 RAM 进行调整。
MAX_CONCURRENT_TASKS = 5

# Redis连接详细信息（必须匹配backend和tasks.py）
REDIS_HOST = 'redis-14866.crce178.ap-east-1-1.ec2.cloud.redislabs.com'
REDIS_PORT = 14866
REDIS_PASSWORD = 'EhYaj5toT2CGKHiIFwgDQ7SPt9FLC2oU'
REDIS_DB = 0


 # --- 新增: WebSocket 连接管理 ---
async def manage_websocket_connection(worker_id):
     # 使用您的模型主键 worker_id 构建 URL
     uri = f"ws://127.0.0.1:8000/ws/runner/executor/{worker_id}/"
     while True:
         try:
             async with websockets.connect(uri) as websocket:
                 print(f"Successfully connected to WebSocket: {uri}")
                 # 等待连接关闭，如果关闭则会触发外层的重连逻辑
                 await websocket.wait_closed()
         except Exception as e:
             print(f"WebSocket connection failed: {e}. Retrying in 5 seconds...")
             await asyncio.sleep(5)

# ---worker---

async def worker_main():
    """
    我们的自定义异步工作线程的主要入口点。
    """
    print("--- Custom Async Worker Started ---")
    print(f"Concurrency limit: {MAX_CONCURRENT_TASKS}")

    # 连接到 RQ 使用的同一个 Redis DB
    redis_conn = Redis(host=REDIS_HOST, port=REDIS_PORT, password=REDIS_PASSWORD, db=REDIS_DB)
    # 获取“默认”队列
    q = Queue('default', connection=redis_conn)

    # 信号量用于限制并发任务数，表示允许5个并发任务
    semaphore = asyncio.Semaphore(MAX_CONCURRENT_TASKS)
    
    running_tasks = set()
    loop = asyncio.get_running_loop()

    # 开启后始终会受到监控。
    while True:
        # `acquire()` 方法尝试获取一个资源许可。
        # 为什么不先抢任务呢？因为消费者（worker）先确保消费能力，再去获取产品
        await semaphore.acquire()

        # 使用静态“dequeue_any”方法，这是 RQ 工作人员内部使用的方法。
        # 这是一个阻塞调用，因此我们在执行器中运行它，以免阻塞我们的异步循环。
        # 我们使用 functools.partial 将参数传递给执行器中的函数。
        dequeue_func = functools.partial(Queue.dequeue_any, [q], timeout=None, connection=redis_conn)
        '''
        - `dequeue_func` 封装了 `Queue.dequeue_any([q], timeout=None, connection=redis_conn)`
        - 这会连接到Redis服务器，监听 `rq:queue:default` 队列
        - 如果队列为空，会一直等待（阻塞），直到有任务进来
        - loop.run_in_executor第一个参数如果传入 `None`，使用事件循环的默认线程池执行器
        '''
        job_tuple = await loop.run_in_executor(None, dequeue_func)

        if job_tuple:
            job, queue = job_tuple # 解压元组以获取作业对象
            
            # 从 job.args 中提取用例名称
            test_case_name = job.args[2] if len(job.args) > 2 else 'unknown'
            
            print(f"Dequeued job {job.id} (TestCase: {test_case_name}). Launching as a concurrent task. (Concurrent tasks: {MAX_CONCURRENT_TASKS - semaphore._value})")
            
            # 将实际工作包装在单独的协程中, 并传递 test_case_name
            task = asyncio.create_task(run_job_wrapper(job, semaphore, test_case_name))
            running_tasks.add(task)
            # `add_done_callback(callback)` 在任务完成时自动调用指定的函数
            # 回调函数接收一个参数：完成的任务对象本身，等价于running_tasks.discard(task),即完成后自动从running_tasks.discard(task)删去
            task.add_done_callback(running_tasks.discard)
        else:
            # 如果 dequeue_any 返回 None （例如超时，即使我们将其设置为无限期阻塞），
            # 释放信号量并稍等片刻。
            semaphore.release()
            await asyncio.sleep(1)


async def run_job_wrapper(job, semaphore: asyncio.Semaphore, test_case_name='unknown'):
    """
    A wrapper that executes the job and ensures the semaphore is released.
    """
    try:
        # 实际异步任务执行
        await tasks.run_test_from_redis(job.id, *job.args, **job.kwargs)
    except Exception:
        # 如果任务失败，我们最好将其移至失败队列。
        # 现在，我们只打印错误。
        print(f"!!! Job {job.id} (TestCase: {test_case_name}) failed. See traceback below. !!!")
        traceback.print_exc()
        # 如果您手动执行此操作，您可能需要在此处使用 job.set_status('failed')
    finally:
        # 重要提示：任务完成后始终释放信号量
        semaphore.release()
        print(f"Finished job {job.id} (TestCase: {test_case_name}). Released semaphore. (Concurrent tasks: {MAX_CONCURRENT_TASKS - semaphore._value})")


if __name__ == "__main__":
    # 步骤1: 设置命令行参数解析器
    parser = argparse.ArgumentParser(description="Run a Mini Mango Executor Worker.")
    parser.add_argument(
        '--name',
        type=str,
        required=True,  # 设为必需参数，强制为每个 worker 命名
        help="A unique name for this worker instance (e.g., 'worker-alpha')."
    )
    args = parser.parse_args()
    # 步骤2: 基于主机名和传入的 name 生成 worker_id
    hostname = socket.gethostname()
    
    worker_id = f"{hostname}-{args.name}"
    print(f"--- Starting Executor with Worker ID: {worker_id} ---")

    # 步骤3: 启动主逻辑，loop为事件循环器
    loop = asyncio.get_event_loop()
    try:
        # 并行运行 worker 逻辑和 WebSocket 管理逻辑run_until_complete意思是等待两个任务完成，实际上会无限循环
        loop.run_until_complete(
            asyncio.gather(
                manage_websocket_connection(worker_id),
                worker_main()
            )
        )
    except KeyboardInterrupt:
        print(f"\n--- Executor {worker_id} shutting down ---")