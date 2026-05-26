<script setup>
import { computed, ref } from 'vue'
import Icon from './Icon.vue'

const props = defineProps({
  record: { type: Object, default: null },
})
const emit = defineEmits(['cancel', 'save'])

const externalId = ref(props.record?.external_id || '')
const notes = ref(props.record?.notes || '')
const payloadText = ref(
  JSON.stringify(props.record?.payload || {}, null, 2),
)
const error = ref('')
const saving = ref(false)

const isEdit = computed(() => !!props.record)

async function save() {
  error.value = ''
  let payload
  try {
    payload = JSON.parse(payloadText.value || '{}')
    if (typeof payload !== 'object' || Array.isArray(payload)) {
      throw new Error('Payload must be a JSON object')
    }
  } catch (e) {
    error.value = `Invalid JSON: ${e.message}`
    return
  }
  saving.value = true
  try {
    await emit('save', {
      external_id: externalId.value || null,
      notes: notes.value || null,
      payload,
    })
  } catch (e) {
    error.value = e?.response?.data?.detail || e.message
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div class="modal-backdrop" @click.self="emit('cancel')">
    <div class="modal">
      <header style="display:flex; align-items:center; justify-content:space-between">
        <h3 style="margin:0; display:flex; align-items:center; gap:8px">
          <Icon :name="isEdit ? 'edit' : 'plus'" :size="16" />
          {{ isEdit ? 'Edit record' : 'New record' }}
        </h3>
        <button
          class="icon-btn"
          @click="emit('cancel')"
          title="Close"
          aria-label="Close"
        >
          <Icon name="x" />
        </button>
      </header>
      <div class="body">
        <div style="display:flex; flex-direction:column; gap:14px">
          <div>
            <label>External ID</label>
            <input v-model="externalId" placeholder="optional reference id" />
          </div>
          <div>
            <label>Payload (JSON)</label>
            <textarea v-model="payloadText" rows="10" spellcheck="false" style="font-family: ui-monospace, monospace; font-size: 13px;"></textarea>
          </div>
          <div>
            <label>Notes</label>
            <textarea v-model="notes" rows="2"></textarea>
          </div>
          <div v-if="error" class="alert error">{{ error }}</div>
        </div>
      </div>
      <footer>
        <button @click="emit('cancel')">Cancel</button>
        <button class="primary with-icon" :disabled="saving" @click="save">
          <span v-if="saving" class="spinner"></span>
          <template v-else>
            <Icon name="check" :size="15" />
            <span>Save</span>
          </template>
        </button>
      </footer>
    </div>
  </div>
</template>
