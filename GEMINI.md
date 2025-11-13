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
7.  架构为“生产者-消费者”模式。

       1. 解耦 (Decoupling)：后端 作为 生产者，唯一的职责就是把任务（比如“请执行这套测试步骤”）扔进 Redis
          队列里，然后就可以不管了。执行器 作为 消费者，唯一的职责就是不断地从 Redis
          队列里取任务来执行。两者之间完全独立，互不关心对方是否在线。
       2. 选择合适的工具：您提到了 rq worker，这让我确定使用 rq (Redis Queue) 这个库。它是 Python
          中非常流行和轻量级的任务队列库，并且通过 django-rq 可以与 Django 项目无缝集成。
       3. 解决状态回报问题：解耦后，执行器 不再与 后端
          有直接连接，那么它如何将“执行到第几步了”、“任务成功/失败”这些状态实时返回给前端呢？答案是使用 发布/订阅
          (Pub/Sub) 模式。
           * 执行器 在执行任务时，将状态更新发布到一个特定的 Redis 频道（我命名为 task_status）。
           * 后端 启动一个独立的监听进程，专门 订阅 这个频道。一旦收到消息，就通过它与前端保持的 WebSocket
             连接，将消息转发给前端。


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

执行器是一个 Redis 队列 (RQ) worker。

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

4.  **运行 RQ worker：**
    
    ```bash
    rq worker --url "redis://:EhYaj5toT2CGKHiIFwgDQ7SPt9FLC2oU@redis-14866.crce178.ap-east-1-1.ec2.cloud.redislabs.com:14866" -w rq.worker.SimpleWorker
    ```
    **注意：** 为了安全起见，建议使用环境变量管理 Redis URL 和凭据，而不是将其硬编码在命令中。

worker 将连接到 Redis 并开始处理队列中的作业。您可以运行多个执行器实例以并行处理任务。

## 开发约定

*   **后端**：遵循标准的 Django 约定。`runner` 应用程序包含 WebSocket consumer 和 `listen_for_updates` 管理命令，用于处理实时通信。
*   **前端**：使用 Vue.js 的 Composition API (`<script setup>`)。
*   **执行器**：执行器是一个 `rq` worker。核心任务逻辑在 `tasks.py` 中定义。此文件包含 `run_test_from_redis` 函数，该函数由后端排队并由 worker 执行。