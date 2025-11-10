<template>
    <div id="app">
      <header>
        <h1>Mini Mango</h1>
      </header>
      <main>
        <div class="test-case-designer">
          <h2>测试用例步骤</h2>
          <div v-for="(step, index) in steps" :key="index" class="step">
            <span>步骤 {{ index + 1 }}:</span>
            <select v-model="step.action">
              <option v-for="action in availableActions" :key="action" :value="action">
                {{ action }}
              </option>
            </select>
            <input
              v-if="step.action !== 'GOTO'"
              type="text"
              v-model="step.selector"
              placeholder="CSS 选择器 (例如: #my-button)"
            />
            <input
              type="text"
              v-model="step.value"
              :placeholder="valuePlaceholder(step.action)"
            />
            <button @click="removeStep(index)" class="btn-remove">删除</button>
          </div>
          <button @click="addStep" class="btn-add">添加步骤</button>
        </div>

        <div class="controls">
          <button @click="runTest" :disabled="steps.length === 0 || !isConnected">
            {{ isConnected ? '开始测试' : '连接中...' }}
          </button>
        </div>

        <div class="logs">
          <h2>执行日志</h2>
          <textarea v-model="logs" readonly></textarea>
        </div>
      </main>
    </div>
  </template>

<script setup>
  import { ref, onMounted, computed } from 'vue';

  const availableActions = ['GOTO', 'CLICK', 'INPUT', 'ASSERT_TEXT'];
  const steps = ref([]);
  const logs = ref('');
  const isConnected = ref(false);
  let socket = null;

  const valuePlaceholder = (action) => {
    switch (action) {
      case 'GOTO':
        return 'URL (例如: https://www.google.com)';
      case 'INPUT':
        return '要输入的文本';
      case 'ASSERT_TEXT':
        return '需要断言包含的文本';
      default:
        return '值 (通常为空)';
    }
  };

  const addStep = () => {
    steps.value.push({
      action: 'GOTO',
      selector: '',
      value: ''
    });
  };

  const removeStep = (index) => {
    steps.value.splice(index, 1);
  };

  const runTest = () => {
    if (socket && socket.readyState === WebSocket.OPEN) {
      logs.value = '>>> 发送测试任务...\n';
      const task = {
        type: 'run_test', // 新增消息类型
        steps: steps.value
      };
      socket.send(JSON.stringify(task));
    } else {
      logs.value += '!!! WebSocket 未连接，无法发送任务。\n';
    }
  };

  onMounted(() => {
    logs.value = '>>> 正在尝试连接到后端...\n';
    socket = new WebSocket('ws://127.0.0.1:8000/ws/runner/frontend/');

    socket.onopen = () => {
      isConnected.value = true;
      logs.value += '>>> WebSocket 连接成功！\n';
    };

    socket.onmessage = (event) => {
      const data = JSON.parse(event.data); // 解析JSON数据
      switch (data.type) {
        case 'task_created':
          logs.value += `[任务创建] ${data.message}\n`;
          break;
        case 'status_update':
          logs.value += `[任务 ${data.test_run_id} 状态] ${data.message}\n`;
          break;
        case 'task_finished_notification':
          logs.value += `[任务 ${data.test_run_id} 结束] 状态: ${data.status}, 消息: ${data.message}\n`;
          break;
        default:
          logs.value += `[未知消息] ${event.data}\n`;
      }
    };

    socket.onclose = () => {
      isConnected.value = false;
      logs.value += '!!! WebSocket 连接已断开。\n';
    };

    socket.onerror = (error) => {
      logs.value += `!!! WebSocket 发生错误: ${error.message}\n`;
    };
  });
</script>

  <style>
  #app {
    font-family: Avenir, Helvetica, Arial, sans-serif;
    -webkit-font-smoothing: antialiased;
    -moz-osx-font-smoothing: grayscale;
    color: #2c3e50;
    margin: 20px;
    max-width: 900px;
    margin-left: auto;
    margin-right: auto;
  }
  header { text-align: center; margin-bottom: 20px; }
  main { display: flex; flex-direction: column; gap: 20px; }
  .test-case-designer, .controls, .logs {
    border: 1px solid #ccc;
    padding: 15px;
    border-radius: 8px;
  }
  h2 { margin-top: 0; }
  .step { display: flex; gap: 10px; margin-bottom: 10px; align-items: center; }
  .step input, .step select { padding: 8px; border: 1px solid #ddd; border-radius: 4px; font-size: 14px; }
  .step input[type="text"] { flex: 1; }
  .logs textarea {
    width: 100%;
    height: 300px;
    box-sizing: border-box;
    border: 1px solid #ddd;
    border-radius: 4px;
    padding: 10px;
    font-family: monospace;
    background-color: #f5f5f5;
    resize: vertical;
  }
  button {
    padding: 10px 15px;
    border: none;
    border-radius: 4px;
    cursor: pointer;
    font-weight: bold;
    background-color: #42b983;
    color: white;
    transition: background-color 0.2s;
  }
  button:hover {
    opacity: 0.9;
  }
  button:disabled {
    background-color: #ccc;
    cursor: not-allowed;
  }
  .btn-remove { background-color: #e74c3c; }
  .btn-add { background-color: #3498db; }
  </style>