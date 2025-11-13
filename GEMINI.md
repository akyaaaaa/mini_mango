# GEMINI.md - Mini Mango 项目指南

本文档全面概述了 Mini Mango 项目、其架构以及构建、运行和开发应用程序的说明。

## 项目概览

Mini Mango 是一个基于 Web 的自动化工具，允许用户创建、管理和执行基于浏览器的测试。该项目以 Monorepo 形式组织，包含两个主要组件：

*   **`frontend`**：一个 Vue.js 单页应用程序，提供用于创建和管理测试用例的用户界面。
*   **`backend`**：一个 Django 应用程序，作为主要的 API 和 WebSocket 服务器，用于与前端进行实时通信。
*   **`executor`**：一个基于 Python 的 Redis 队列 (RQ) worker，使用 Playwright 执行浏览器自动化任务。

### 架构

这些组件通过 Redis 作为消息代理，以解耦的方式协同工作：

1.  **前端**提供用户界面，供用户定义测试步骤（例如，访问 URL、点击按钮、输入文本）。
2.  当运行测试时，前端通过 WebSocket 连接将测试步骤发送到**后端**。
3.  **后端**在数据库中创建测试运行记录，并将作业排队到 **Redis 队列**中。
4.  **执行器**（RQ worker）从 Redis 中取出作业，使用 Playwright 启动浏览器，并执行测试步骤。
5.  在执行过程中，执行器将实时状态更新发布到 **Redis Pub/Sub 频道**。
6.  **后端**中的一个监听进程订阅此频道，接收状态更新，并通过 WebSocket 将其转发到**前端**以显示在日志中。

这种架构实现了更好的可伸缩性和弹性，因为后端和执行器之间没有直接耦合。



## 构建和运行

以下是设置和运行 Mini Mango 项目每个组件的说明。

### 后端

后端是一个 Django 应用程序。

1.  **导航到后端目录：**
    ```bash
    cd backend
    ```

2.  **安装依赖项：**
    ```bash
    pip install -r requirements.txt
    ```

3.  **运行数据库迁移：**
    ```bash
    python manage.py migrate
    ```

4.  **启动服务器：**
    ```bash
    daphne -p 8000 mini_mango_backend.asgi:application
    ```

5.  **启动 Redis 状态监听器（在新终端中）：**
    此命令监听来自执行器的状态更新，并将其转发到前端。
    ```bash
    python manage.py listen_for_updates
    ```

后端服务器将在 `http://127.0.0.1:8000` 运行。

### 前端

前端是一个使用 Vite 构建的 Vue.js 应用程序。

1.  **导航到前端目录：**
    ```bash
    cd frontend/frontend-app
    ```

2.  **安装依赖项：**
    ```bash
    npm install
    ```

3.  **运行开发服务器：**
    ```bash
    npm run dev
    ```

前端应用程序将在 `http://localhost:5173`（如果 5173 端口已被占用，则为其他端口）可用。

### 执行器

执行器是一个自定义的、支持并发的异步 worker。它能够同时运行多个浏览器实例，在单个用例的IO等待期间，CPU资源会被用来处理其他用例，从而极大地提高了测试吞吐量。

1.  **导航到执行器目录：**
    ```bash
    cd executor
    ```

2.  **安装依赖项：**
    ```bash
    pip install -r requirements.txt
    ```

3.  **安装 Playwright 浏览器：**
    ```bash
    playwright install
    ```

4.  **运行自定义的异步 worker：**
    ```bash
    python run_worker.py
    ```
    worker 启动后，将开始从 Redis 队列中拉取任务，并根据 `run_worker.py` 中 `MAX_CONCURRENT_TASKS` 的设置（默认为5）来并发地执行它们。

## 开发约定

*   **后端**：遵循标准的 Django 约定。`runner` 应用程序包含 WebSocket consumer 和 `listen_for_updates` 管理命令，用于处理实时通信。
*   **前端**：使用 Vue.js 的 Composition API (`<script setup>`)。
*   **执行器**：执行器是一个由 `run_worker.py` 脚本驱动的自定义异步 worker。`run_worker.py` 负责管理 `asyncio` 事件循环和并发任务池，从 Redis 队列中拉取作业。核心的异步测试逻辑在 `tasks.py` 的 `run_test_from_redis` 函数中定义。