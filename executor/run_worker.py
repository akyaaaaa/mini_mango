import asyncio
import functools
from rq import Queue
from redis import Redis
import tasks
import traceback

# --- Configuration ---
# Concurrency limit: How many browsers to run at the same time.
# Adjust based on your machine's CPU and RAM.
MAX_CONCURRENT_TASKS = 5

# Redis connection details (must match backend and tasks.py)
REDIS_HOST = 'redis-14866.crce178.ap-east-1-1.ec2.cloud.redislabs.com'
REDIS_PORT = 14866
REDIS_PASSWORD = 'EhYaj5toT2CGKHiIFwgDQ7SPt9FLC2oU'
REDIS_DB = 0

# --- Worker Implementation ---

async def worker_main():
    """
    The main entry point for our custom asynchronous worker.
    """
    print("--- Custom Async Worker Started ---")
    print(f"Concurrency limit: {MAX_CONCURRENT_TASKS}")

    # Connect to the same Redis DB that RQ uses
    redis_conn = Redis(host=REDIS_HOST, port=REDIS_PORT, password=REDIS_PASSWORD, db=REDIS_DB)
    # Get the 'default' queue
    q = Queue('default', connection=redis_conn)

    # A semaphore is used to limit the number of concurrent tasks
    semaphore = asyncio.Semaphore(MAX_CONCURRENT_TASKS)
    
    running_tasks = set()
    loop = asyncio.get_running_loop()

    while True:
        await semaphore.acquire() # Wait until a slot is free

        # Use the static `dequeue_any` method, which is what RQ workers use internally.
        # This is a blocking call, so we run it in an executor to not block our async loop.
        # We use functools.partial to pass arguments to the function in the executor.
        dequeue_func = functools.partial(Queue.dequeue_any, [q], timeout=None, connection=redis_conn)
        job_tuple = await loop.run_in_executor(None, dequeue_func)

        if job_tuple:
            job, queue = job_tuple # Unpack the tuple to get the job object
            print(f"Dequeued job {job.id}. Launching as a concurrent task. (Concurrent tasks: {MAX_CONCURRENT_TASKS - semaphore._value})")
            
            # Wrap the actual work in a separate coroutine
            task = asyncio.create_task(run_job_wrapper(job, semaphore))
            running_tasks.add(task)
            # The callback will remove the task from the set when it's done
            task.add_done_callback(running_tasks.discard)
        else:
            # If dequeue_any returns None (e.g., on timeout, though we set it to block indefinitely),
            # release the semaphore and wait a bit.
            semaphore.release()
            await asyncio.sleep(1)


async def run_job_wrapper(job, semaphore: asyncio.Semaphore):
    """
    A wrapper that executes the job and ensures the semaphore is released.
    """
    try:
        # The actual async task execution
        await tasks.run_test_from_redis(job.id, *job.args, **job.kwargs)
    except Exception:
        # If the task fails, we should ideally move it to a failed queue.
        # For now, we just print the error.
        print(f"!!! Job {job.id} failed. See traceback below. !!!")
        traceback.print_exc()
        # You might want to use job.set_status('failed') here if you handle it manually
    finally:
        # IMPORTANT: Always release the semaphore when the task is done
        semaphore.release()
        print(f"Finished job {job.id}. Released semaphore. (Concurrent tasks: {MAX_CONCURRENT_TASKS - semaphore._value})")


if __name__ == "__main__":
    try:
        asyncio.run(worker_main())
    except KeyboardInterrupt:
        print("\n--- Worker shutting down ---")