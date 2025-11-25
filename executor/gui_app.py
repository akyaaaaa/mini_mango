# executor/gui_app.py

import sys
import asyncio
import functools
import socket
import traceback
from rq import Queue
from rq.exceptions import DequeueTimeout
from redis import Redis
import websockets

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLineEdit, QPushButton, QTextEdit, QLabel, QStatusBar
)
from PySide6.QtCore import QThread, QObject, Signal, Slot

# 导入您原来的 tasks.py，因为任务执行逻辑还在里面
import tasks

# --- 配置 (与 run_worker.py 相同) ---
MAX_CONCURRENT_TASKS = 5
REDIS_HOST = 'redis-14866.crce178.ap-east-1-1.ec2.cloud.redislabs.com'
REDIS_PORT = 14866
REDIS_PASSWORD = 'EhYaj5toT2CGKHiIFwgDQ7SPt9FLC2oU'
REDIS_DB = 0
BACKEND_HOST = "127.0.0.1"  # 如果后端在另一台电脑，请将这里修改为后端的局域网 IP 地址

# ==============================================================================
# 1. 将核心后台逻辑封装到 Worker 对象中
# ==============================================================================
class Worker(QObject):
    log_received = Signal(str)
    status_changed = Signal(str)
    finished = Signal()

    def __init__(self, worker_id):
        super().__init__()
        self.worker_id = worker_id
        self._is_running = True
        self.async_loop = None

    @Slot()
    def run(self):
        try:
            self.async_loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self.async_loop)
            self.async_loop.run_until_complete(self.main_async_loop())
        except Exception as e:
            self.log_received.emit(f"!!! CRITICAL WORKER ERROR: {e}\n{traceback.format_exc()}")
        finally:
            self.log_received.emit("--- Background task loop has ended. ---")
            self.finished.emit()

    def stop(self):
        self._is_running = False
        if self.async_loop and self.async_loop.is_running():
            self.log_received.emit("--- Sending cancellation request to async tasks... ---")
            # 找到所有正在运行的任务并取消它们
            tasks_to_cancel = asyncio.all_tasks(loop=self.async_loop)
            for task in tasks_to_cancel:
                task.cancel()
        else:
            self.log_received.emit("--- Worker already stopped or loop not running. ---")

    async def main_async_loop(self):
        try:
            await asyncio.gather(
                self.manage_websocket_connection(),
                self.worker_main()
            )
        except asyncio.CancelledError:
            self.log_received.emit("--- Async tasks were cancelled successfully. ---")

    async def manage_websocket_connection(self):
        uri = f"ws://{BACKEND_HOST}:8000/ws/runner/executor/{self.worker_id}/"
        while self._is_running:
            try:
                async with websockets.connect(uri) as websocket:
                    self.status_changed.emit(f"已连接到后端: {uri}")
                    await websocket.wait_closed()
            except (websockets.exceptions.ConnectionClosed, ConnectionRefusedError, asyncio.CancelledError) as e:
                if isinstance(e, asyncio.CancelledError):
                    break # 如果是取消，则跳出循环
                self.status_changed.emit(f"连接失败: {e}. 5秒后重试...")
                await asyncio.sleep(5)
            except Exception as e:
                 self.status_changed.emit(f"WebSocket未知错误: {e}. 5秒后重试...")
                 await asyncio.sleep(5)
        self.status_changed.emit("已断开")

    async def worker_main(self):
        redis_conn = Redis(host=REDIS_HOST, port=REDIS_PORT, password=REDIS_PASSWORD, db=REDIS_DB)
        q = Queue('default', connection=redis_conn)
        semaphore = asyncio.Semaphore(MAX_CONCURRENT_TASKS)
        
        self.log_received.emit(f"--- 异步执行器已启动 ---\n并发数限制: {MAX_CONCURRENT_TASKS}")

        while self._is_running:
            try:
                await semaphore.acquire()
                if not self._is_running:
                    semaphore.release()
                    break

                dequeue_func = functools.partial(Queue.dequeue_any, [q], timeout=1, connection=redis_conn)
                job_tuple = await asyncio.to_thread(dequeue_func)

                if job_tuple:
                    job, queue = job_tuple
                    test_case_name = job.args[2] if len(job.args) > 2 else 'unknown'
                    self.log_received.emit(f"收到任务 {job.id} (用例: {test_case_name}).")
                    asyncio.create_task(self.run_job_wrapper(job, semaphore, test_case_name))
                else:
                    semaphore.release()
            except DequeueTimeout:
                # This is an expected timeout when the queue is empty.
                semaphore.release()
            except asyncio.CancelledError:
                semaphore.release()
                break # 响应取消请求
            except Exception as e:
                self.log_received.emit(f"Worker main loop error: {e}")
                semaphore.release()

    async def run_job_wrapper(self, job, semaphore, test_case_name):
        try:
            await tasks.run_test_from_redis(job.id, *job.args, **job.kwargs)
            self.log_received.emit(f"完成任务 {job.id} (用例: {test_case_name}).")
        except Exception:
            self.log_received.emit(f"!!! 任务 {job.id} (用例: {test_case_name}) 失败. 详情如下. !!!")
            self.log_received.emit(traceback.format_exc())
        finally:
            semaphore.release()


# ==============================================================================
# 2. 定义主窗口 GUI
# ==============================================================================
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Mini Mango 执行器")
        self.setGeometry(100, 100, 800, 600)

        # --- 控件定义 ---
        self.worker_name_input = QLineEdit()
        self.worker_name_input.setPlaceholderText("为这个执行器输入一个唯一名称 (例如, worker-1)")
        
        self.start_button = QPushButton("启动执行器")
        self.stop_button = QPushButton("停止执行器")
        self.stop_button.setEnabled(False)
        
        self.log_output = QTextEdit()
        self.log_output.setReadOnly(True)
        
        # --- 布局 ---
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        top_layout = QHBoxLayout()
        top_layout.addWidget(QLabel("执行器名称:"))
        top_layout.addWidget(self.worker_name_input)
        button_layout = QHBoxLayout()
        button_layout.addWidget(self.start_button)
        button_layout.addWidget(self.stop_button)
        main_layout.addLayout(top_layout)
        main_layout.addLayout(button_layout)
        main_layout.addWidget(QLabel("日志:"))
        main_layout.addWidget(self.log_output)

        # --- 状态栏 ---
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage("准备就绪")

        # --- 信号与槽连接 ---
        self.start_button.clicked.connect(self.start_worker)
        self.stop_button.clicked.connect(self.stop_worker)
        
        self.worker_thread = None
        self.worker = None

    @Slot()
    def start_worker(self):
        worker_name = self.worker_name_input.text().strip()
        if not worker_name:
            self.status_bar.showMessage("错误: 执行器名称不能为空。")
            return
        hostname = socket.gethostname()
        worker_id = f"{hostname}-{worker_name}"
        self.status_bar.showMessage(f"正在启动执行器 {worker_id}...")
        self.worker_thread = QThread()
        self.worker = Worker(worker_id)
        self.worker.moveToThread(self.worker_thread)
        self.worker_thread.started.connect(self.worker.run)
        self.worker.finished.connect(self.worker_finished)
        self.worker.log_received.connect(self.append_log)
        self.worker.status_changed.connect(self.update_status)
        self.worker_thread.start()
        self.start_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.worker_name_input.setEnabled(False)

    @Slot()
    def stop_worker(self):
        if self.worker:
            self.status_bar.showMessage("正在停止执行器...")
            self.worker.stop()
            self.worker_thread.quit()
            # 等待最多3秒，以防万一
            if not self.worker_thread.wait(3000):
                self.append_log("!!! Warning: Worker thread did not terminate gracefully. !!!")
                self.worker_thread.terminate() # 作为最后手段
        
    @Slot()
    def worker_finished(self):
        self.append_log("--- 后台工作线程已结束。 ---")
        if self.worker_thread is not None:
             self.worker_thread.quit()
             self.worker_thread.wait()
        self.worker_thread = None
        self.worker = None
        self.start_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        self.worker_name_input.setEnabled(True)
        self.status_bar.showMessage("执行器已停止")

    @Slot(str)
    def append_log(self, message):
        self.log_output.append(message)

    @Slot(str)
    def update_status(self, message):
        self.status_bar.showMessage(message)
        
    def closeEvent(self, event):
        self.append_log("--- 正在关闭应用程序... ---")
        self.stop_worker()
        event.accept()


# ==============================================================================
# 3. 应用程序主入口
# ==============================================================================
if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
