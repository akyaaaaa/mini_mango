<template>
  <div class="modal-overlay" @click.self="$emit('close')">
    <div class="modal-content">
      <h2 class="modal-title">新增/编辑测试用例</h2>
      
      <!-- 用例信息 -->
      <div class="form-group">
        <input v-model="caseName" placeholder="用例名称" class="form-input" />
        <textarea v-model="caseDesc" placeholder="用例描述（可选）" class="form-textarea"></textarea>
      </div>

      <!-- 步骤设计器 -->
      <div class="step-designer">
        <h3 class="step-title">测试步骤</h3>
        <div class="steps-container">
          <div v-for="(step, index) in steps" :key="index" class="step-item">
            <span class="step-index">步骤 {{ index + 1 }}:</span>
            <select v-model="step.action" class="step-select">
              <option v-for="action in availableActions" :key="action" :value="action">
                {{ action }}
              </option>
            </select>
            <input
              v-if="step.action !== 'GOTO'"
              type="text"
              v-model="step.selector"
              placeholder="CSS 选择器"
              class="step-input"
            />
            <input
              type="text"
              v-model="step.value"
              :placeholder="valuePlaceholder(step.action)"
              class="step-input"
            />
            <button @click="removeStep(index)" class="btn-remove-step">×</button>
          </div>
        </div>
        <button @click="addStep" class="btn-add-step">添加步骤</button>
      </div>

      <!-- 模态框操作 -->
      <div class="modal-actions">
        <button @click="$emit('close')" class="btn btn-secondary">取消</button>
        <button @click="handleSave" :disabled="steps.length === 0 || !caseName.trim()" class="btn btn-primary">
          保存用例
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref } from 'vue';

// 从父组件接收的事件
const emit = defineEmits(['close', 'save']);

// 内部状态
const caseName = ref('');
const caseDesc = ref('');
const steps = ref([]);
const availableActions = ['GOTO', 'CLICK', 'INPUT', 'ASSERT_TEXT'];

// 方法
const valuePlaceholder = (action) => {
  switch (action) {
    case 'GOTO': return 'URL (例如: https://www.google.com)';
    case 'INPUT': return '要输入的文本';
    case 'ASSERT_TEXT': return '需要断言包含的文本';
    default: return '值 (通常为空)';
  }
};

const addStep = () => {
  steps.value.push({ action: 'GOTO', selector: '', value: '' });
};

const removeStep = (index) => {
  steps.value.splice(index, 1);
};

const handleSave = () => {
  if (!caseName.value.trim() || steps.value.length === 0) {
    alert('请填写用例名称并至少添加一个步骤。');
    return;
  }
  // 触发 save 事件，将数据传递给父组件
  emit('save', {
    name: caseName.value,
    description: caseDesc.value,
    steps_data: steps.value,
  });
};
</script>

<style scoped>
.modal-overlay {
  position: fixed;
  top: 0;
  left: 0;
  width: 100%;
  height: 100%;
  background-color: rgba(0, 0, 0, 0.6);
  display: flex;
  justify-content: center;
  align-items: center;
  z-index: 1000;
}

.modal-content {
  background: white;
  padding: 25px;
  border-radius: 10px;
  width: 90%;
  max-width: 700px;
  max-height: 90vh;
  display: flex;
  flex-direction: column;
  box-shadow: 0 5px 15px rgba(0,0,0,0.3);
}

.modal-title {
  margin-top: 0;
  margin-bottom: 20px;
  color: #333;
  text-align: center;
}

.form-group {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-bottom: 20px;
}

.form-input, .form-textarea {
  padding: 10px;
  border: 1px solid #ccc;
  border-radius: 5px;
  font-size: 1rem;
}

.form-textarea {
  min-height: 70px;
  resize: vertical;
}

.step-designer {
  display: flex;
  flex-direction: column;
  flex-grow: 1;
  overflow: hidden;
  margin-bottom: 20px;
}

.step-title {
  margin-top: 0;
  margin-bottom: 10px;
  font-size: 1.1rem;
  color: #444;
}

.steps-container {
  overflow-y: auto;
  padding-right: 10px; /* for scrollbar */
  border: 1px solid #eee;
  padding: 10px;
  border-radius: 5px;
  background-color: #f9f9f9;
}

.step-item {
  display: flex;
  gap: 8px;
  align-items: center;
  margin-bottom: 10px;
  padding: 8px;
  background: #fff;
  border-radius: 4px;
  border: 1px solid #e0e0e0;
}

.step-index {
  font-size: 0.9rem;
  color: #555;
  white-space: nowrap;
}

.step-select, .step-input {
  padding: 8px;
  border: 1px solid #ccc;
  border-radius: 4px;
}

.step-input {
  flex: 1;
}

.btn-remove-step {
  background: none;
  border: none;
  color: #e74c3c;
  font-size: 1.5rem;
  cursor: pointer;
  padding: 0 10px;
  line-height: 1;
}

.btn-add-step {
  margin-top: 10px;
  align-self: flex-start;
}

.modal-actions {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  margin-top: 10px;
}

.btn {
  padding: 10px 20px;
  border: none;
  border-radius: 5px;
  cursor: pointer;
  font-weight: bold;
}

.btn-primary {
  background-color: #3498db;
  color: white;
}
.btn-primary:disabled {
  background-color: #a9d6f5;
  cursor: not-allowed;
}

.btn-secondary {
  background-color: #bdc3c7;
  color: #333;
}
</style>
