<template>
  <div id="app">
    <header>
      <h1>Mini Mango</h1>
    </header>
    <main>
      <!-- 用例管理区域 -->
      <div class="test-case-management">
        <h2>测试用例管理</h2>
        
        <!-- 保存当前步骤为用例 -->
        <div class="save-test-case">
          <div class="form-group">
            <input v-model="newTestCaseName" placeholder="用例名称" class="test-case-input" />
            <textarea v-model="newTestCaseDesc" placeholder="用例描述（可选）" class="test-case-textarea"></textarea>
            <button @click="saveTestCase" :disabled="steps.length === 0 || !newTestCaseName.trim()" class="btn-save">
              保存为测试用例
            </button>
          </div>
        </div>
        
        <!-- 用例列表 -->
        <div class="test-case-list">
          <h3>可用测试用例</h3>
          <div v-if="loadingTestCases" class="loading">加载中...</div>
          <div v-else-if="testCases.length === 0" class="no-test-cases">暂无测试用例</div>
          <div v-else>
            <div v-for="testCase in testCases" :key="testCase.id" class="test-case-item">
              <label class="test-case-label">
                <input 
                  type="checkbox" 
                  :value="testCase.id" 
                  v-model="selectedTestCases"
                  class="test-case-checkbox"
                />
                <span class="test-case-info">
                  <strong>{{ testCase.name }}</strong>
                  <span v-if="testCase.description" class="test-case-description">{{ testCase.description }}</span>
                  <span class="test-case-steps-count">({{ testCase.steps_data.length }}个步骤)</span>
                </span>
              </label>
              <button @click="deleteTestCase(testCase.id)" class="btn-delete-small">删除</button>
            </div>
          </div>
        </div>
        
        <!-- 执行选中的用例 -->
        <div class="execute-selected" v-if="testCases.length > 0">
          <button @click="runSelectedTestCases" :disabled="selectedTestCases.length === 0 || !isConnected" class="btn-execute">
            执行选中的用例 ({{ selectedTestCases.length }}个)
          </button>
        </div>
      </div>

      <!-- 测试步骤设计区域 -->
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

      <!-- 控制按钮 -->
      <div class="controls">
        <button @click="runTest" :disabled="steps.length === 0 || !isConnected" class="btn-primary">
          {{ isConnected ? '开始测试' : '连接中...' }}
        </button>
        <button @click="loadTestCases" class="btn-refresh">刷新用例列表</button>
      </div>

      <!-- 执行日志 -->
      <div class="logs">
        <h2>执行日志</h2>
        <textarea v-model="logs" readonly></textarea>
      </div>
    </main>
  </div>
</template>

<script setup>
import { ref, onMounted, onBeforeUnmount } from 'vue';

const availableActions = ['GOTO', 'CLICK', 'INPUT', 'ASSERT_TEXT'];
const steps = ref([]);
const logs = ref('');
const isConnected = ref(false);
let socket = null;

// 用例相关
const testCases = ref([]);
const selectedTestCases = ref([]);
const newTestCaseName = ref('');
const newTestCaseDesc = ref('');
const loadingTestCases = ref(false);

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

// 获取所有测试用例
const loadTestCases = async () => {
  try {
    loadingTestCases.value = true;
    const response = await fetch('http://127.0.0.1:8000/api/test-cases/');
    if (response.ok) {
      testCases.value = await response.json();
      logs.value += '>>> 测试用例列表刷新成功\n';
    } else {
      logs.value += '!!! 获取测试用例列表失败\n';
    }
  } catch (error) {
    console.error('获取测试用例失败:', error);
    logs.value += '!!! 获取测试用例列表失败: ' + error.message + '\n';
  } finally {
    loadingTestCases.value = false;
  }
};

// 保存当前步骤为测试用例
const saveTestCase = async () => {
  if (!newTestCaseName.value.trim()) {
    alert('请输入用例名称');
    return;
  }
  
  if (steps.value.length === 0) {
    alert('请先添加测试步骤');
    return;
  }
  
  try {
    const response = await fetch('http://127.0.0.1:8000/api/test-cases/', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        name: newTestCaseName.value,
        description: newTestCaseDesc.value,
        steps_data: steps.value,
        is_active: true
      })
    });
    
    if (response.ok) {
      const newCase = await response.json();
      testCases.value.push(newCase);
      newTestCaseName.value = '';
      newTestCaseDesc.value = '';
      logs.value += '>>> 测试用例保存成功\n';
    } else {
      logs.value += '!!! 保存测试用例失败\n';
    }
  } catch (error) {
    console.error('保存测试用例失败:', error);
    logs.value += '!!! 保存测试用例失败: ' + error.message + '\n';
  }
};

// 删除测试用例
const deleteTestCase = async (testCaseId) => {
  if (!confirm('确定要删除这个测试用例吗？')) {
    return;
  }
  
  try {
    const response = await fetch(`http://127.0.0.1:8000/api/test-cases/${testCaseId}/`, {
      method: 'DELETE'
    });
    
    if (response.ok) {
      testCases.value = testCases.value.filter(tc => tc.id !== testCaseId);
      selectedTestCases.value = selectedTestCases.value.filter(id => id !== testCaseId);
      logs.value += '>>> 测试用例删除成功\n';
    } else {
      logs.value += '!!! 删除测试用例失败\n';
    }
  } catch (error) {
    console.error('删除测试用例失败:', error);
    logs.value += '!!! 删除测试用例失败: ' + error.message + '\n';
  }
};

// 执行选中的测试用例
const runSelectedTestCases = () => {
  if (socket && socket.readyState === WebSocket.OPEN) {
    const selectedCases = testCases.value.filter(tc => 
    // selectedTestCases.value.includes(...)：检查这个 id 是否存在于已选 ID 数组中
      selectedTestCases.value.includes(tc.id)
    );
    
    if (selectedCases.length === 0) {
      logs.value += '!!! 请先选择要执行的测试用例\n';
      return;
    }
    
    logs.value = '>>> 开始执行选中的测试用例...\n';
    
    // 依次执行选中的用例
    selectedCases.forEach((testCase) => {
      const task = {
        type: 'run_test',
        test_case_id: testCase.id,
        steps: testCase.steps_data,
        test_case_name: testCase.name
      };
      socket.send(JSON.stringify(task));
      logs.value += `>>> 发送用例: ${testCase.name}\n`;
    });
  } else {
    logs.value += '!!! WebSocket 未连接，无法发送任务。\n';
  }
};

const runTest = () => {
  if (socket && socket.readyState === WebSocket.OPEN) {
    logs.value = '>>> 发送测试任务...\n';
    const task = {
      type: 'run_test',
      steps: steps.value
    };
    socket.send(JSON.stringify(task));
  } else {
    logs.value += '!!! WebSocket 未连接，无法发送任务。\n';
  }
};

// WebSocket连接管理
const connectWebSocket = () => {
  socket = new WebSocket('ws://127.0.0.1:8000/ws/runner/frontend/');

  socket.onopen = () => {
    isConnected.value = true;
    logs.value += '>>> WebSocket 连接成功！\n';
  };

  socket.onmessage = (event) => {
    const data = JSON.parse(event.data);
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
    // 自动重连
    setTimeout(connectWebSocket, 5000);
  };

  socket.onerror = (error) => {
    logs.value += `!!! WebSocket 发生错误: ${error.message}\n`;
  };
};

onMounted(() => {
  logs.value = '>>> 正在尝试连接到后端...\n';
  connectWebSocket();
  loadTestCases();
});

onBeforeUnmount(() => {
  if (socket) {
    socket.close();
  }
});
</script>

<style>
#app {
  font-family: Avenir, Helvetica, Arial, sans-serif;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
  color: #2c3e50;
  margin: 20px;
  max-width: 1200px;
  margin-left: auto;
  margin-right: auto;
}

header { 
  text-align: center; 
  margin-bottom: 20px; 
}

main { 
  display: flex; 
  flex-direction: column; 
  gap: 20px; 
}

.test-case-management, .test-case-designer, .controls, .logs {
  border: 1px solid #ccc;
  padding: 15px;
  border-radius: 8px;
}

.test-case-management h2, .test-case-designer h2, .logs h2 {
  margin-top: 0; 
  color: #2c3e50;
}

.form-group {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-bottom: 15px;
}

.test-case-input, .test-case-textarea {
  padding: 8px;
  border: 1px solid #ddd;
  border-radius: 4px;
  font-size: 14px;
}

.test-case-input {
  height: 35px;
}

.test-case-textarea {
  min-height: 60px;
  resize: vertical;
}

.test-case-list h3 {
  margin-top: 0;
  margin-bottom: 10px;
}

.test-case-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 10px;
  border: 1px solid #eee;
  border-radius: 4px;
  margin-bottom: 8px;
  background-color: #f9f9f9;
}

.test-case-label {
  display: flex;
  align-items: flex-start;
  cursor: pointer;
  flex: 1;
}

.test-case-checkbox {
  margin-right: 10px;
  margin-top: 3px;
}

.test-case-info {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.test-case-description {
  font-size: 12px;
  color: #666;
  font-style: italic;
}

.test-case-steps-count {
  font-size: 11px;
  color: #888;
}

.btn-save, .btn-execute, .btn-refresh {
  padding: 10px 15px;
  border: none;
  border-radius: 4px;
  cursor: pointer;
  font-weight: bold;
  transition: background-color 0.2s;
}

.btn-save {
  background-color: #27ae60;
  color: white;
}

.btn-save:hover:not(:disabled) {
  background-color: #219a52;
}

.btn-save:disabled {
  background-color: #ccc;
  cursor: not-allowed;
}

.btn-execute {
  background-color: #8e44ad;
  color: white;
  width: 100%;
  padding: 12px;
  font-size: 16px;
}

.btn-execute:hover:not(:disabled) {
  background-color: #7d3c98;
}

.btn-execute:disabled {
  background-color: #bdc3c7;
  cursor: not-allowed;
}

.btn-refresh {
  background-color: #f39c12;
  color: white;
}

.btn-refresh:hover {
  background-color: #e67e22;
}

.btn-delete-small {
  background-color: #e74c3c;
  color: white;
  border: none;
  border-radius: 4px;
  padding: 4px 8px;
  cursor: pointer;
  font-size: 12px;
}

.btn-delete-small:hover {
  background-color: #c0392b;
}

.loading, .no-test-cases {
  text-align: center;
  color: #7f8c8d;
  font-style: italic;
  padding: 20px;
}

.step { 
  display: flex; 
  gap: 10px; 
  margin-bottom: 10px; 
  align-items: center; 
}

.step input, .step select { 
  padding: 8px; 
  border: 1px solid #ddd; 
  border-radius: 4px; 
  font-size: 14px; 
}

.step input[type="text"] { 
  flex: 1; 
}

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

.btn-remove { 
  background-color: #e74c3c; 
}

.btn-add { 
  background-color: #3498db; 
}

.btn-primary {
  background-color: #42b983;
  font-size: 16px;
  padding: 12px 20px;
}

.controls {
  display: flex;
  gap: 10px;
  justify-content: center;
}

.controls button {
  flex: 1;
  max-width: 200px;
}

@media (max-width: 768px) {
  #app {
    margin: 10px;
    padding: 0 10px;
  }
  
  .controls {
    flex-direction: column;
  }
  
  .controls button {
    max-width: none;
  }
  
  .test-case-item {
    flex-direction: column;
    align-items: flex-start;
    gap: 10px;
  }
}
</style>
