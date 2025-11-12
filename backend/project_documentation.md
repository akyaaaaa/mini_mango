# Mini Mango 项目文档

## 项目概述

Mini Mango 是一个基于 Django 的 Web 自动化测试平台，支持测试用例的创建、管理和执行。项目采用前后端分离架构，后端使用 Django + Django Channels 提供 WebSocket 实时通信和 REST API 接口，前端使用 Vue 3 构建用户界面，执行器使用 Playwright 进行浏览器自动化测试。

## 项目架构

```
mini_mango/
├── backend/                 # Django 后端项目
│   ├── runner/             # 核心应用模块
│   │   ├── models.py       # 数据模型定义
│   │   ├── views.py        # REST API 视图
│   │   ├── consumers.py    # WebSocket 消费者
│   │   ├── serializers.py  # 数据序列化器
│   │   └── ...
│   └── mini_mango_backend/ # Django 配置
├── frontend/               # Vue 3 前端项目
│   └── frontend-app/
└── executor/               # 测试执行器
```

## 核心组件

### 1. 后端 (Django)

#### 数据模型

**TestCase (测试用例模型)**
- `name`: 用例名称
- `description`: 用例描述
- `steps_data`: JSON格式的测试步骤数据
- `is_active`: 是否启用
- `created_at/updated_at`: 创建和更新时间

**Executor (执行器模型)**
- `worker_id`: 执行器唯一标识符
- `name`: 执行器名称
- `status`: 状态 (online/offline/busy)
- `capabilities`: 执行能力列表
- `last_seen/created_at`: 最后心跳和创建时间

**TestCaseRun (测试执行记录模型)**
- `steps_data`: 执行的步骤数据
- `status`: 执行状态 (pending/running/completed/failed)
- `executor`: 关联的执行器
- `test_case`: 关联的测试用例
- `created_at/updated_at`: 创建和更新时间

#### WebSocket 通信

使用 Django Channels 实现 WebSocket 实时通信：
- 前端连接: `ws://127.0.0.1:8000/ws/runner/frontend/`
- 执行器连接: `ws://127.0.0.1:8000/ws/runner/executor/`

#### REST API 接口

- `GET /api/test-cases/` - 获取所有测试用例
- `POST /api/test-cases/` - 创建新测试用例
- `GET/PUT/DELETE /api/test-cases/{id}/` - 获取/更新/删除单个测试用例
- `GET /api/test-runs/` - 获取测试执行记录
- `GET /api/executors/` - 获取所有执行器

### 2. 前端 (Vue 3)

#### 主要功能

- **测试用例管理**: 创建、保存、删除测试用例
- **测试步骤设计**: 可视化添加和编辑测试步骤
- **批量执行**: 支持选择多个用例批量执行
- **实时日志**: 显示测试执行状态和结果

#### 测试动作类型

- `GOTO`: 导航到指定URL
- `CLICK`: 点击指定元素
- `INPUT`: 在指定元素中输入文本
- `ASSERT_TEXT`: 断言元素包含指定文本

### 3. 执行器 (Playwright)

#### 核心功能

- 使用 Playwright 进行浏览器自动化
- 通过 WebSocket 与后端通信
- 支持持久化执行器ID
- 实时状态报告

#### 执行流程

1. 连接到后端WebSocket
2. 注册执行器信息
3. 等待任务分配
4. 接收测试步骤并执行
5. 实时报告执行状态
6. 任务完成后更新状态

## 工作流程

### 测试用例创建流程

1. 用户在前端界面设计测试步骤
2. 点击"保存为测试用例"
3. 前端调用REST API创建测试用例
4. 用例保存到数据库

### 测试执行流程

1. 用户选择测试用例并点击执行
2. 前端通过WebSocket发送执行请求
3. 后端创建TestCaseRun记录并设置为pending状态
4. 通知执行器组有新任务
5. 执行器抢单并执行测试
6. 实时报告执行状态
7. 任务完成后更新数据库状态

### 执行器注册流程

1. 执行器启动时生成或读取持久化ID
2. 连接到后端WebSocket
3. 发送注册消息
4. 后端创建或更新Executor记录
5. 执行器状态设为online

## 部署和运行

### 后端启动

```bash
# 使用Daphne启动ASGI服务器
daphne -p 8000 mini_mango_backend.asgi:application
```

### 前端启动

```bash
cd frontend/frontend-app
npm install
npm run dev
```

### 执行器启动

```bash
cd executor
python executor.py
```

## 依赖管理

### 后端依赖 (requirements.txt)
- Django~=4.0
- channels~=4.0
- daphne~=4.0
- djangorestframework~=3.0

### 执行器依赖 (executor/requirements.txt)
- websockets==1.44.0
- playwright==1.44.0

## 当前架构特点

### 优点
- 前后端分离，易于维护和扩展
- 实时通信，用户体验良好
- 支持多执行器并发执行
- 测试用例可复用和管理

### 潜在优化点
- 执行器采用抢单机制，可能存在IO等待浪费
- 任务分发依赖WebSocket，扩展性有限
- 缺乏任务队列和优先级管理

## Redis优化方案

### 优化目标
- 解决执行器IO等待期间的资源浪费
- 提高并发执行效率
- 实现真正的异步任务处理

### 优化方案
1. 引入Redis作为中央任务队列
2. 执行器从Redis队列获取任务而非WebSocket直接分发
3. 实现异步任务处理，支持单执行器并发处理多个任务
4. 保持现有WebSocket状态通知机制

### 预期效果
- 提高资源利用率
- 增强系统扩展性
- 改善并发执行性能
- 提供更好的任务管理能力
