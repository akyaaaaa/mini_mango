<template>
  <div id="app-container">
    <header class="app-header">
      <h1>Mini Tester K</h1>
    </header>

    <main class="main-content">
      <!-- 用例面板 -->
      <div class="panel test-case-panel">
        <div class="panel-header">
          <h2>测试用例</h2>
          <div class="actions">
            <button @click="showNewCaseModal = true" class="btn btn-add">
              新增用例
            </button>
            <button @click="runSelectedTestCases" :disabled="selectedTestCases.length === 0 || !isConnected" class="btn btn-execute">
              运行选中 ({{ selectedTestCases.length }})
            </button>
          </div>
        </div>
        <div class="panel-body">
          <div v-if="loadingTestCases" class="loading-placeholder">加载中...</div>
          <div v-else-if="testCases.length === 0" class="loading-placeholder">暂无测试用例</div>
          <div v-else class="test-case-list">
            <div v-for="testCase in paginatedTestCases" :key="testCase.id" class="test-case-item">
              <input 
                type="checkbox" 
                :value="testCase.id" 
                v-model="selectedTestCases"
                class="case-checkbox"
              />
              <div class="case-info">
                <strong class="case-name">{{ testCase.name }}</strong>
                <span v-if="testCase.description" class="case-description">{{ testCase.description }}</span>
              </div>
              <button @click="deleteTestCase(testCase.id)" class="btn-delete">删除</button>
            </div>
          </div>
        </div>
        <div class="panel-footer">
            <div class="select-all-container">
                <input type="checkbox" v-model="isAllOnPageSelected" id="select-all-checkbox" />
                <label for="select-all-checkbox">勾选当前页</label>
            </div>
            <div class="pagination-controls">
                <select v-model="itemsPerPage" class="items-per-page-select">
                    <option :value="5">5条/页</option>
                    <option :value="10">10条/页</option>
                </select>
                <button @click="prevPage" :disabled="currentPage === 1" class="btn-page">上一页</button>
                <span>第 {{ currentPage }} / {{ totalPages || 1 }} 页</span>
                <button @click="nextPage" :disabled="currentPage >= totalPages" class="btn-page">下一页</button>
            </div>
        </div>
      </div>

      <!-- 日志面板 -->
      <div class="panel log-panel">
        <div class="panel-header">
          <h2>执行日志</h2>
        </div>
        <div class="panel-body">
          <textarea v-model="logs" readonly class="log-textarea"></textarea>
        </div>
      </div>
    </main>

    <!-- 新增/编辑用例的模态框 -->
    <TestCaseModal 
      v-if="showNewCaseModal" 
      @close="showNewCaseModal = false"
      @save="handleSaveTestCase"
    />
  </div>
</template>

<script setup>
import { ref, onMounted, onBeforeUnmount, computed, watch } from 'vue';
import TestCaseModal from './components/TestCaseModal.vue';

// Reactive State
const logs = ref('');
const isConnected = ref(false);
const testCases = ref([]);
const selectedTestCases = ref([]);
const loadingTestCases = ref(false);
const showNewCaseModal = ref(false);
let socket = null;

// --- Pagination State ---
const currentPage = ref(1);
const itemsPerPage = ref(5);

// --- Computed Properties ---
const totalPages = computed(() => {
  if (testCases.value.length === 0) return 1;
  return Math.ceil(testCases.value.length / itemsPerPage.value);
});

const paginatedTestCases = computed(() => {
  const start = (currentPage.value - 1) * itemsPerPage.value;
  const end = start + itemsPerPage.value;
  return testCases.value.slice(start, end);
});

const isAllOnPageSelected = computed({
  get() {
    const visibleIds = paginatedTestCases.value.map(tc => tc.id);
    if (visibleIds.length === 0) return false;
    return visibleIds.every(id => selectedTestCases.value.includes(id));
  },
  set(value) {
    selectAllOnPage(value);
  }
});

// --- Methods ---

const selectAllOnPage = (shouldSelect) => {
  const visibleIds = paginatedTestCases.value.map(tc => tc.id);
  
  if (shouldSelect) {
    const newSelected = [...new Set([...selectedTestCases.value, ...visibleIds])];
    selectedTestCases.value = newSelected;
  } else {
    selectedTestCases.value = selectedTestCases.value.filter(id => !visibleIds.includes(id));
  }
};

const prevPage = () => {
  if (currentPage.value > 1) {
    currentPage.value--;
  }
};

const nextPage = () => {
  if (currentPage.value < totalPages.value) {
    currentPage.value++;
  }
};

// Watcher to reset page on changing itemsPerPage
watch(itemsPerPage, () => {
  currentPage.value = 1;
});

// Watcher to adjust current page if it becomes invalid after data changes
watch(totalPages, (newTotal) => {
  if (currentPage.value > newTotal && newTotal > 0) {
    currentPage.value = newTotal;
  }
});


// --- API & WebSocket Methods ---

const loadTestCases = async () => {
  try {
    loadingTestCases.value = true;
    const response = await fetch('http://127.0.0.1:8000/api/test-cases/');
    if (response.ok) {
      testCases.value = await response.json();
    } else {
      logs.value += '!!! 获取测试用例列表失败\n';
    }
  } catch (error) {
    logs.value += `!!! 获取测试用例列表失败: ${error.message}\n`;
  } finally {
    loadingTestCases.value = false;
  }
};

const handleSaveTestCase = async (newCaseData) => {
  try {
    const response = await fetch('http://127.0.0.1:8000/api/test-cases/', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...newCaseData, is_active: true })
    });
    
    if (response.ok) {
      logs.value += '>>> 测试用例保存成功\n';
      showNewCaseModal.value = false;
      await loadTestCases(); // 重新加载列表
    } else {
      logs.value += '!!! 保存测试用例失败\n';
    }
  } catch (error) {
    logs.value += `!!! 保存测试用例失败: ${error.message}\n`;
  }
};

const deleteTestCase = async (testCaseId) => {
  if (!confirm('确定要删除这个测试用例吗？')) return;
  
  try {
    const response = await fetch(`http://127.0.0.1:8000/api/test-cases/${testCaseId}/`, {
      method: 'DELETE'
    });
    
    if (response.ok) {
      logs.value += `>>> 测试用例 ${testCaseId} 删除成功\n`;
      await loadTestCases(); // 重新加载列表
      selectedTestCases.value = selectedTestCases.value.filter(id => id !== testCaseId);
    } else {
      logs.value += `!!! 删除测试用例 ${testCaseId} 失败\n`;
    }
  } catch (error) {
    logs.value += `!!! 删除测试用例失败: ${error.message}\n`;
  }
};

const runSelectedTestCases = () => {
  if (!socket || socket.readyState !== WebSocket.OPEN) {
    logs.value += '!!! WebSocket 未连接，无法发送任务。\n';
    return;
  }
  
  const casesToRun = testCases.value.filter(tc => selectedTestCases.value.includes(tc.id));
  
  if (casesToRun.length === 0) {
    logs.value += '!!! 请先选择要执行的测试用例\n';
    return;
  }
  
  logs.value = '>>> 开始执行选中的测试用例...\n';
  
  casesToRun.forEach((testCase) => {
    const task = {
      type: 'run_test',
      test_case_id: testCase.id,
      steps: testCase.steps_data,
    };
    socket.send(JSON.stringify(task));
    logs.value += `>>> 发送用例: ${testCase.name}\n`;
  });
};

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
    logs.value += '!!! WebSocket 连接已断开。5秒后尝试重连...\n';
    setTimeout(connectWebSocket, 5000);
  };

  socket.onerror = (error) => {
    logs.value += `!!! WebSocket 发生错误: ${error.message || '未知错误'}\n`;
  };
};

// --- Lifecycle Hooks ---
onMounted(() => {
  logs.value = '>>> 正在连接到后端...\n';
  connectWebSocket();
  loadTestCases();
});

onBeforeUnmount(() => {
  if (socket) {
    socket.onclose = null; // 防止在组件卸载后还尝试重连
    socket.close();
  }
});
</script>

<style>
/* --- 全局和布局 --- */
:root {
  --primary-color: #42b983;
  --secondary-color: #3498db;
  --danger-color: #e74c3c;
  --light-gray: #ecf0f1;
  --medium-gray: #bdc3c7;
  --dark-gray: #2c3e50;
  --white-color: #ffffff;
  --panel-bg: var(--white-color);
  --app-bg: #f4f6f8;
}

body {
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
  margin: 0;
  background-color: var(--app-bg);
}

#app-container {
  display: flex;
  flex-direction: column;
  height: 100vh;
  padding: 0 25px; /* 增加左右边距 */
}

.app-header {
  text-align: center;
  padding: 20px 0; /* 增加上下边距 */
  color: var(--dark-gray);
  flex-shrink: 0;
}

.main-content {
  display: flex;
  gap: 25px; /* 增大面板间距 */
  flex-grow: 1;
  overflow: hidden;
  padding-bottom: 25px;
}

/* --- 面板通用样式 --- */
.panel {
  border: 1px solid var(--medium-gray);
  border-radius: 12px; /* 更大的圆角 */
  background-color: var(--panel-bg);
  box-shadow: 0 4px 12px rgba(0,0,0,0.08);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.test-case-panel {
  flex: 1 1 55%; /* 调整基础宽度 */
}

.log-panel {
  flex: 1 1 45%;
}

.panel-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 15px 20px; /* 增大header内边距 */
  border-bottom: 1px solid var(--light-gray);
  flex-shrink: 0;
  flex-wrap: wrap; /* 允许换行 */
  gap: 15px; /* 为换行和同行元素提供间距 */
}

.panel-header h2 {
  margin: 0;
  font-size: 1.3rem;
  color: var(--dark-gray);
}

.panel-body {
  padding: 20px; /* 增大body内边距 */
  overflow-y: auto;
  flex-grow: 1;
}

/* --- 按钮通用样式 --- */
.btn {
  padding: 9px 16px;
  border: none;
  border-radius: 6px;
  cursor: pointer;
  font-weight: 600;
  transition: all 0.2s ease;
  white-space: nowrap;
}
.btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.btn-add { background-color: var(--primary-color); color: white; }
.btn-execute { background-color: var(--secondary-color); color: white; }
.btn-delete {
  background-color: var(--danger-color);
  color: white;
  font-size: 12px;
  padding: 5px 10px;
  flex-shrink: 0; /* 防止按钮被压缩 */
  align-self: flex-start; /* 按钮顶部对齐 */
}

.actions {
  display: flex;
  gap: 12px; /* 增大按钮间距 */
}

/* --- 用例列表 --- */
.test-case-list {
  display: flex;
  flex-direction: column;
  gap: 12px; /* 增大列表项间距 */
}

.test-case-item {
  display: flex;
  align-items: center; /* 保持居中对齐 */
  flex-wrap: nowrap; /* 禁止换行，确保水平布局 */
  gap: 15px;
  padding: 15px; /* 增大列表项内边距 */
  border: 1px solid #e8e8e8;
  border-radius: 8px;
  background-color: #fdfdfd;
  transition: box-shadow 0.2s ease, border-color 0.2s ease;
  min-height: 60px; /* 设置最小高度，确保所有item高度一致 */
}
.test-case-item:hover {
  border-color: #d0d0d0;
  box-shadow: 0 2px 8px rgba(0,0,0,0.06);
}

.case-checkbox {
  width: 18px;
  height: 18px;
  flex-shrink: 0;
  margin-top: 2px; /* 微调对齐 */
  align-self: flex-start;
}

.case-info {
  display: flex;
  flex-direction: column;
  gap: 5px; /* 增大标题和描述的间距 */
  flex-grow: 1;
  overflow: hidden;
  min-width: 0; /* 允许flex子项缩小 */
}

.case-name {
  font-weight: 600;
  font-size: 1.05rem; /* 稍微增大字体 */
  color: #333;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 100%; /* 相对于父容器 */
}

.case-description {
  font-size: 0.9rem; /* 稍微增大字体 */
  color: #666;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.loading-placeholder {
  text-align: center;
  color: #7f8c8d;
  padding: 40px;
  font-style: italic;
  font-size: 1.1rem;
}

/* --- 日志区域 --- */
.log-panel .panel-body {
  padding: 0; /* 移除此处的padding以防止双滚动条 */
  display: flex; /* 使用flex布局来根除溢出问题 */
}

.log-textarea {
  width: 100%;
  flex-grow: 1; /* 自动填充剩余空间 */
  box-sizing: border-box;
  border: none; /* 移除自身边框，融入面板 */
  border-radius: 0;
  padding: 15px;
  font-family: "SF Mono", "Fira Code", "Consolas", monospace;
  background-color: transparent; /* 背景透明，使用父容器背景 */
  resize: none;
  font-size: 0.95rem;
  line-height: 1.6;
  outline: none; /* 移除焦点时的轮廓 */
}

/* --- Panel Footer & Pagination --- */
.panel-footer {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 10px 20px;
  border-top: 1px solid var(--light-gray);
  flex-shrink: 0;
  background-color: #f9fafb;
  flex-wrap: wrap;
  gap: 15px;
}

.select-all-container {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 0.9rem;
  color: #333;
}

.select-all-container label {
  white-space: nowrap;
}

#select-all-checkbox {
  width: 16px;
  height: 16px;
}

.pagination-controls {
  display: flex;
  align-items: center;
  gap: 12px;
}

.items-per-page-select {
  padding: 5px 8px;
  border-radius: 6px;
  border: 1px solid var(--medium-gray);
  background-color: var(--white-color);
}

.btn-page {
  padding: 5px 12px;
  border: 1px solid var(--medium-gray);
  border-radius: 6px;
  background-color: var(--white-color);
  cursor: pointer;
  transition: background-color 0.2s;
  white-space: nowrap;
}
.btn-page:hover:not(:disabled) {
  background-color: #f0f0f0;
}
.btn-page:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.pagination-controls span {
  font-size: 0.9rem;
  color: #666;
  white-space: nowrap;
}
</style>
