from task import process_data
from redis import Redis
from rq import Queue

# 替换成你的实际信息！
REDIS_HOST = "redis-14866.crce178.ap-east-1-1.ec2.cloud.redislabs.com"
REDIS_PORT = 14866
REDIS_PASSWORD = "EhYaj5toT2CGKHiIFwgDQ7SPt9FLC2oU"

redis_conn = Redis(
    host=REDIS_HOST,
    port=REDIS_PORT,
    password=REDIS_PASSWORD,
    socket_timeout=5,
)

q = Queue(connection=redis_conn)

# 提交任务
job = q.enqueue(process_data, "user_123")
print("Job ID:", job.id)
print("Status:", job.get_status())