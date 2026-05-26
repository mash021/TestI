<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import client from '../api/client'
import RecordModal from '../components/RecordModal.vue'
import Icon from '../components/Icon.vue'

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
      <button class="back with-icon" @click="back">
        <Icon name="arrow-left" :size="15" />
        <span>Datasets</span>
      </button>
      <h1 v-if="dataset">{{ dataset.name }}</h1>
      <p v-if="dataset" class="muted">
        Source: <code>{{ dataset.source_blob }}</code>
        · {{ dataset.record_count }} records
        <span v-if="dataset.imported_at"> · imported {{ new Date(dataset.imported_at).toLocaleString() }}</span>
      </p>
    </div>
    <button class="primary with-icon" @click="openCreate" title="Create a new record">
      <Icon name="plus" :size="16" />
      <span>New record</span>
    </button>
  </header>

  <div v-if="error" class="alert error" style="margin-bottom:16px">{{ error }}</div>

  <section class="card">
    <div class="toolbar" style="margin-bottom: 14px">
      <div class="search-input">
        <Icon name="search" :size="15" />
        <input v-model="search" placeholder="Search inside payload…" />
      </div>
      <span class="muted">{{ total }} matching records</span>
      <span style="flex:1"></span>
      <button
        class="icon-btn"
        @click="page = Math.max(1, page - 1)"
        :disabled="page === 1"
        title="Previous page"
        aria-label="Previous page"
      >
        <Icon name="chevron-left" />
      </button>
      <span class="muted">Page {{ page }} / {{ totalPages }}</span>
      <button
        class="icon-btn"
        @click="page = Math.min(totalPages, page + 1)"
        :disabled="page >= totalPages"
        title="Next page"
        aria-label="Next page"
      >
        <Icon name="chevron-right" />
      </button>
    </div>

    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>ID</th>
            <th v-for="c in columns" :key="c">{{ c }}</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in records" :key="r.id">
            <td>
              <code>{{ r.external_id || r.id.slice(0, 8) }}</code>
              <div v-if="r.notes" class="muted note">{{ r.notes }}</div>
            </td>
            <td v-for="c in columns" :key="c">{{ r.payload?.[c] ?? '—' }}</td>
            <td style="text-align:right; white-space:nowrap">
              <button class="icon-btn" @click="openEdit(r)" title="Edit" aria-label="Edit">
                <Icon name="edit" />
              </button>
              <button
                class="icon-btn danger"
                style="margin-left: 4px"
                @click="removeRecord(r)"
                title="Delete"
                aria-label="Delete"
              >
                <Icon name="trash" />
              </button>
            </td>
          </tr>
          <tr v-if="!records.length && !loading">
            <td :colspan="columns.length + 2" style="text-align:center" class="muted">
              No records found
            </td>
          </tr>
        </tbody>
      </table>
    </div>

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
  margin-bottom: 22px; gap: 16px; flex-wrap: wrap;
}
.page-header h1 { margin: 6px 0 4px; font-size: 22px; }
.page-header p { margin: 0; }
@media (max-width: 720px) {
  .page-header h1 { font-size: 19px; }
  .page-header p { font-size: 12px; word-break: break-all; }
}
.back {
  background: transparent; border: none; color: var(--primary);
  padding: 2px 0; margin-bottom: 4px;
}
.back:hover { background: transparent; text-decoration: underline; }
code {
  font-size: 12.5px;
  background: var(--surface-2);
  padding: 1px 6px;
  border-radius: 4px;
}
.search-input {
  position: relative;
  max-width: 320px;
  flex: 1 1 200px;
  min-width: 0;
}
.search-input .icon {
  position: absolute;
  left: 10px;
  top: 50%;
  transform: translateY(-50%);
  color: var(--text-muted);
  pointer-events: none;
}
.search-input input {
  padding-left: 32px;
}
.note {
  font-size: 12px;
  margin-top: 2px;
  max-width: 280px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
