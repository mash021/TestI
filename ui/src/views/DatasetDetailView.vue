<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import client from '../api/client'
import RecordModal from '../components/RecordModal.vue'

const props = defineProps({ id: { type: String, required: true } })
const router = useRouter()

const dataset = ref(null)
const records = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = 25
const search = ref('')
const loading = ref(false)
const error = ref('')

const modalOpen = ref(false)
const editingRecord = ref(null)

const columns = computed(() => {
  const cols = new Set()
  for (const r of records.value) {
    Object.keys(r.payload || {}).forEach((k) => cols.add(k))
  }
  return Array.from(cols).slice(0, 6)
})

const totalPages = computed(() => Math.max(1, Math.ceil(total.value / pageSize)))

async function loadDataset() {
  dataset.value = (await client.get(`/datasets/${props.id}`)).data
}

async function loadRecords() {
  loading.value = true
  error.value = ''
  try {
    const { data } = await client.get(`/datasets/${props.id}/records`, {
      params: { page: page.value, page_size: pageSize, search: search.value || undefined },
    })
    records.value = data.items
    total.value = data.total
  } catch (e) {
    error.value = e?.response?.data?.detail || 'Failed to load records'
  } finally {
    loading.value = false
  }
}

function openCreate() {
  editingRecord.value = null
  modalOpen.value = true
}
function openEdit(r) {
  editingRecord.value = r
  modalOpen.value = true
}

async function saveRecord(payload) {
  if (editingRecord.value) {
    await client.patch(
      `/datasets/${props.id}/records/${editingRecord.value.id}`,
      payload,
    )
  } else {
    await client.post(`/datasets/${props.id}/records`, payload)
  }
  modalOpen.value = false
  await Promise.all([loadDataset(), loadRecords()])
}

async function removeRecord(r) {
  if (!confirm('Delete this record?')) return
  await client.delete(`/datasets/${props.id}/records/${r.id}`)
  await Promise.all([loadDataset(), loadRecords()])
}

function back() { router.push('/datasets') }

let searchTimer
watch(search, () => {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(() => { page.value = 1; loadRecords() }, 250)
})
watch(page, loadRecords)

onMounted(async () => {
  await loadDataset()
  await loadRecords()
})
</script>

<template>
  <header class="page-header">
    <div>
      <button class="back" @click="back">← Datasets</button>
      <h1 v-if="dataset">{{ dataset.name }}</h1>
      <p v-if="dataset" class="muted">
        Source: <code>{{ dataset.source_blob }}</code>
        · {{ dataset.record_count }} records
        <span v-if="dataset.imported_at"> · imported {{ new Date(dataset.imported_at).toLocaleString() }}</span>
      </p>
    </div>
    <button class="primary" @click="openCreate">+ New record</button>
  </header>

  <div v-if="error" class="alert error" style="margin-bottom:16px">{{ error }}</div>

  <section class="card">
    <div class="toolbar" style="margin-bottom: 14px">
      <input v-model="search" placeholder="Search inside payload…" style="max-width: 320px" />
      <span class="muted">{{ total }} matching records</span>
      <span style="flex:1"></span>
      <button @click="page = Math.max(1, page - 1)" :disabled="page === 1">‹</button>
      <span class="muted">Page {{ page }} / {{ totalPages }}</span>
      <button @click="page = Math.min(totalPages, page + 1)" :disabled="page >= totalPages">›</button>
    </div>

    <table>
      <thead>
        <tr>
          <th>External ID</th>
          <th v-for="c in columns" :key="c">{{ c }}</th>
          <th>Notes</th>
          <th></th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="r in records" :key="r.id">
          <td><code>{{ r.external_id || r.id.slice(0, 8) }}</code></td>
          <td v-for="c in columns" :key="c">{{ r.payload?.[c] ?? '—' }}</td>
          <td>{{ r.notes || '—' }}</td>
          <td style="text-align:right; white-space:nowrap">
            <button @click="openEdit(r)">Edit</button>
            <button class="danger" style="margin-left:8px" @click="removeRecord(r)">Delete</button>
          </td>
        </tr>
        <tr v-if="!records.length && !loading">
          <td :colspan="columns.length + 3" style="text-align:center" class="muted">
            No records found
          </td>
        </tr>
      </tbody>
    </table>

    <div v-if="loading" class="muted" style="padding: 14px"><span class="spinner"></span> Loading…</div>
  </section>

  <RecordModal
    v-if="modalOpen"
    :record="editingRecord"
    @cancel="modalOpen = false"
    @save="saveRecord"
  />
</template>

<style scoped>
.page-header {
  display: flex; align-items: flex-end; justify-content: space-between;
  margin-bottom: 22px; gap: 16px;
}
.page-header h1 { margin: 6px 0 4px; font-size: 22px; }
.page-header p { margin: 0; }
.back {
  background: transparent; border: none; color: var(--primary);
  padding: 2px 0; margin-bottom: 4px;
}
code {
  font-size: 12.5px;
  background: var(--surface-2);
  padding: 1px 6px;
  border-radius: 4px;
}
</style>
