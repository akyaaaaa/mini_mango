# executor/gui_app.py

import sys
import asyncio
import functools
import socket
import traceback
import json
from rq import Queue
from rq.exceptions import DequeueTimeout
from redis import Redis
import websockets

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLineEdit, QPushButton, QTextEdit, QLabel, QStatusBar, QGroupBox, QFormLayout, QSpinBox
)
from PySide6.QtCore import QThread, QObject, Signal, Slot

# 导入您原来的 tasks.py，因为任务执行逻辑还在里面
import tasks

# --- 配置 (与 run_worker.py 相同) ---
# 已移除硬编码常量，后续将从UI和配置文件读取
BACKEND_HOST = "127.0.0.1"  # 如果后端在另一台电脑，请将这里修改为后端的局域网 IP 地址

# ==============================================================================
# 1. 将核心后台逻辑封装到 Worker 对象中
# ==============================================================================
class Worker(QObject):
    log_received = Signal(str)
    status_changed = Signal(str)
    finished = Signal()

    def __init__(self, worker_id, redis_config, concurrency, backend_host):
        super().__init__()
        self.worker_id = worker_id
        self.redis_config = redis_config
        self.concurrency = concurrency
        self.backend_host = backend_host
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
        """
        管理执行器与后端的 WebSocket 连接
        
        功能：
        1. 建立并维护 WebSocket 连接
        2. 定期发送心跳消息（每10秒）
        3. 连接断开时自动重连
        """
        uri = f"ws://{self.backend_host}:8000/ws/runner/executor/{self.worker_id}/"
        
        while self._is_running:
            try:
                async with websockets.connect(uri) as websocket:
                    self.status_changed.emit(f"✓ 已连接到后端: {uri}")
                    
                    # 启动心跳任务
                    heartbeat_task = asyncio.create_task(self.send_heartbeat(websocket))
                    
                    try:
                        # 等待连接关闭
                        await websocket.wait_closed()
                    finally:
                        # 连接关闭时，取消心跳任务
                        heartbeat_task.cancel()
                        try:
                            await heartbeat_task
                        except asyncio.CancelledError:
                            pass
                            
            except (websockets.exceptions.ConnectionClosed, ConnectionRefusedError, asyncio.CancelledError) as e:
                if isinstance(e, asyncio.CancelledError):
                    break  # 如果是取消，则跳出循环
                self.status_changed.emit(f"✗ 连接失败: {e}. 5秒后重试...")
                await asyncio.sleep(5)
            except Exception as e:
                self.status_changed.emit(f"✗ WebSocket未知错误: {e}. 5秒后重试...")
                await asyncio.sleep(5)
        
        self.status_changed.emit("已断开")
    
    async def send_heartbeat(self, websocket):
        """
        定期发送心跳消息
        
        心跳间隔：10秒
        作用：让后端知道执行器还活着，更新 last_seen 时间
        """
        while self._is_running:
            try:
                await asyncio.sleep(10)  # 每10秒发送一次
                
                await websocket.send(json.dumps({
                    'type': 'heartbeat',
                    'timestamp': asyncio.get_event_loop().time()
                }))
                
                self.log_received.emit("♥ 心跳已发送")
                
            except Exception as e:
                self.log_received.emit(f"✗ 心跳发送失败: {e}")
                break

    async def worker_main(self):
        # 使用传入的配置来连接 Redis
        redis_conn = Redis(**self.redis_config)
        q = Queue('default', connection=redis_conn)
        # 使用传入的并发数
        semaphore = asyncio.Semaphore(self.concurrency)
        
        self.log_received.emit(f"--- 异步执行器已启动 ---\n并发数限制: {self.concurrency}")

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
                    # 传递 worker_id 给任务执行器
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
        """
        任务执行包装器
        
        参数：
        - job: RQ 任务对象
        - semaphore: 并发控制信号量
        - test_case_name: 测试用例名称
        """
        try:
            # 传递 worker_id 给任务函数
            await tasks.run_test_from_redis(job.id, *job.args, worker_id=self.worker_id, **job.kwargs)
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
    CONFIG_FILE = 'executor_config.json'

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Mini Mango 执行器")
        self.setGeometry(100, 100, 800, 600)

        # --- 控件定义 ---
        
        # 1. 配置区域
        config_group = QGroupBox("配置")
        config_layout = QFormLayout()
        
        self.redis_host_input = QLineEdit()
        self.redis_port_input = QLineEdit()
        self.redis_password_input = QLineEdit()
        self.redis_password_input.setEchoMode(QLineEdit.Password)
        self.concurrency_spinbox = QSpinBox()
        self.concurrency_spinbox.setRange(1, 100)
        self.backend_host_input = QLineEdit()
        
        config_layout.addRow("Redis 主机:", self.redis_host_input)
        config_layout.addRow("Redis 端口:", self.redis_port_input)
        config_layout.addRow("Redis 密码:", self.redis_password_input)
        config_layout.addRow("后端主机:", self.backend_host_input)
        config_layout.addRow("最大并发数:", self.concurrency_spinbox)
        
        self.save_config_button = QPushButton("保存配置")
        config_layout.addRow(self.save_config_button)

        config_group.setLayout(config_layout)

        # 2. 执行器控制区域
        control_group = QGroupBox("执行器控制")
        control_layout = QVBoxLayout()
        
        worker_name_layout = QHBoxLayout()
        self.worker_name_input = QLineEdit()
        self.worker_name_input.setPlaceholderText("为这个执行器输入一个唯一名称 (例如, worker-1)")
        worker_name_layout.addWidget(QLabel("执行器名称:"))
        worker_name_layout.addWidget(self.worker_name_input)

        button_layout = QHBoxLayout()
        self.start_button = QPushButton("启动执行器")
        self.stop_button = QPushButton("停止执行器")
        self.stop_button.setEnabled(False)
        button_layout.addWidget(self.start_button)
        button_layout.addWidget(self.stop_button)

        control_layout.addLayout(worker_name_layout)
        control_layout.addLayout(button_layout)
        control_group.setLayout(control_layout)
        
        # 3. 日志区域
        self.log_output = QTextEdit()
        self.log_output.setReadOnly(True)
        
        # --- 主布局 ---
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.addWidget(config_group)
        main_layout.addWidget(control_group)
        main_layout.addWidget(QLabel("日志:"))
        main_layout.addWidget(self.log_output)

        # --- 状态栏 ---
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage("准备就绪")

        # --- 信号与槽连接 ---
        self.start_button.clicked.connect(self.start_worker)
        self.stop_button.clicked.connect(self.stop_worker)
        self.save_config_button.clicked.connect(self.save_config)
        
        self.worker_thread = None
        self.worker = None

        # 启动时加载配置
        self.load_config()

    @Slot()
    def load_config(self):
        try:
            with open(self.CONFIG_FILE, 'r') as f:
                config = json.load(f)
            self.redis_host_input.setText(config.get('redis_host', ''))
            self.redis_port_input.setText(str(config.get('redis_port', '6379')))
            self.redis_password_input.setText(config.get('redis_password', ''))
            self.concurrency_spinbox.setValue(config.get('concurrency', 5))
            self.backend_host_input.setText(config.get('backend_host', '127.0.0.1'))
            self.status_bar.showMessage("配置已加载")
        except (FileNotFoundError, json.JSONDecodeError):
            # 如果文件不存在或为空，则使用默认值并保存
            self.status_bar.showMessage("未找到配置文件，将使用默认值。")
            self.concurrency_spinbox.setValue(5)
            self.backend_host_input.setText("127.0.0.1")
            self.save_config()

    @Slot()
    def save_config(self):
        config = {
            'redis_host': self.redis_host_input.text(),
            'redis_port': int(self.redis_port_input.text() or 0),
            'redis_password': self.redis_password_input.text(),
            'concurrency': self.concurrency_spinbox.value(),
            'backend_host': self.backend_host_input.text(),
        }
        try:
            with open(self.CONFIG_FILE, 'w') as f:
                json.dump(config, f, indent=4)
            self.status_bar.showMessage("配置已保存！")
        except Exception as e:
            self.status_bar.showMessage(f"保存配置失败: {e}")

    @Slot()
    def start_worker(self):
        worker_name = self.worker_name_input.text().strip()
        if not worker_name:
            self.status_bar.showMessage("错误: 执行器名称不能为空。")
            return

        try:
            redis_config = {
                "host": self.redis_host_input.text(),
                "port": int(self.redis_port_input.text()),
                "password": self.redis_password_input.text() or None,
                "db": 0
            }
            concurrency = self.concurrency_spinbox.value()
            backend_host = self.backend_host_input.text()
        except ValueError:
            self.status_bar.showMessage("错误: 端口号必须是有效的数字。")
            return

        hostname = socket.gethostname()
        worker_id = f"{hostname}-{worker_name}"
        
        self.status_bar.showMessage(f"正在启动执行器 {worker_id}...")
        
        self.worker_thread = QThread()
        # 使用从UI获取的配置来实例化Worker
        self.worker = Worker(worker_id, redis_config, concurrency, backend_host)
        self.worker.moveToThread(self.worker_thread)
        
        self.worker_thread.started.connect(self.worker.run)
        self.worker.finished.connect(self.worker_finished)
        self.worker.log_received.connect(self.append_log)
        self.worker.status_changed.connect(self.update_status)
        
        self.worker_thread.start()

        # 禁用所有配置输入和控制按钮
        self.set_controls_enabled(False)

    def set_controls_enabled(self, enabled):
        """统一设置控件的启用/禁用状态"""
        self.redis_host_input.setEnabled(enabled)
        self.redis_port_input.setEnabled(enabled)
        self.redis_password_input.setEnabled(enabled)
        self.concurrency_spinbox.setEnabled(enabled)
        self.backend_host_input.setEnabled(enabled)
        self.save_config_button.setEnabled(enabled)
        self.worker_name_input.setEnabled(enabled)
        self.start_button.setEnabled(enabled)
        self.stop_button.setEnabled(not enabled)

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
        self.set_controls_enabled(True) # 重新启用所有控件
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
    # MainWindow 的 __init__ 方法被调用
    window = MainWindow()
    window.show()
    # 启动 Qt 的事件循环。程序会在这里“暂停”，并开始监听你的所有操作，比如鼠标移动、点击、键盘输入等。
    sys.exit(app.exec())
