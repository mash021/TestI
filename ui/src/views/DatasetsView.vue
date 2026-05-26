<script setup>
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import client from '../api/client'

const router = useRouter()
const datasets = ref([])
const blobs = ref([])
const loading = ref(false)
const importing = ref('')
const error = ref('')

async function refresh() {
  loading.value = true
  error.value = ''
  try {
    const [a, b] = await Promise.all([
      client.get('/datasets'),
      client.get('/datasets/blobs'),
    ])
    datasets.value = a.data
    blobs.value = b.data
  } catch (e) {
    error.value = e?.response?.data?.detail || 'Failed to load datasets'
  } finally {
    loading.value = false
  }
}

async function importBlob(blob) {
  importing.value = blob.name
  error.value = ''
  try {
    await client.post('/datasets/import', { blob_name: blob.name })
    await refresh()
  } catch (e) {
    error.value = e?.response?.data?.detail || 'Import failed'
  } finally {
    importing.value = ''
  }
}

async function remove(ds) {
  if (!confirm(`Delete dataset "${ds.name}" and all its records?`)) return
  try {
    await client.delete(`/datasets/${ds.id}`)
    await refresh()
  } catch (e) {
    error.value = e?.response?.data?.detail || 'Delete failed'
  }
}

function open(ds) {
  router.push({ name: 'dataset-detail', params: { id: ds.id } })
}

function fmtDate(s) {
  if (!s) return '—'
  return new Date(s).toLocaleString()
}

onMounted(refresh)
</script>

<template>
  <header class="page-header">
    <div>
      <h1>Datasets</h1>
      <p class="muted">Datasets imported from Azure Blob Storage into the CRM</p>
    </div>
    <button @click="refresh" :disabled="loading">
      <span v-if="loading" class="spinner"></span>
      <span v-else>↻ Refresh</span>
    </button>
  </header>

  <div v-if="error" class="alert error" style="margin-bottom:16px">{{ error }}</div>

  <section class="card" style="margin-bottom: 22px">
    <div class="section-head">
      <h2>Imported datasets</h2>
      <span class="muted">{{ datasets.length }} total</span>
    </div>
    <table v-if="datasets.length">
      <thead>
        <tr>
          <th>Name</th>
          <th>Source blob</th>
          <th>Records</th>
          <th>Imported</th>
          <th></th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="ds in datasets" :key="ds.id">
          <td>
            <a href="#" @click.prevent="open(ds)"><strong>{{ ds.name }}</strong></a>
            <div v-if="ds.description" class="muted">{{ ds.description }}</div>
          </td>
          <td><code>{{ ds.source_blob }}</code></td>
          <td>{{ ds.record_count }}</td>
          <td>{{ fmtDate(ds.imported_at) }}</td>
          <td style="text-align:right; white-space:nowrap">
            <button @click="open(ds)">Open</button>
            <button class="danger" style="margin-left:8px" @click="remove(ds)">Delete</button>
          </td>
        </tr>
      </tbody>
    </table>
    <p v-else class="muted">No datasets yet — import one from the list below.</p>
  </section>

  <section class="card">
    <div class="section-head">
      <h2>Available blobs in Azure</h2>
      <span class="muted">{{ blobs.length }} found</span>
    </div>
    <table v-if="blobs.length">
      <thead>
        <tr>
          <th>Blob</th>
          <th>Size</th>
          <th>Last modified</th>
          <th>Status</th>
          <th></th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="b in blobs" :key="b.name">
          <td><code>{{ b.name }}</code></td>
          <td>{{ b.size ?? '—' }}</td>
          <td>{{ fmtDate(b.last_modified) }}</td>
          <td>
            <span v-if="b.is_imported" class="tag success">Imported</span>
            <span v-else class="tag muted">Available</span>
          </td>
          <td style="text-align:right">
            <button
              class="primary"
              :disabled="b.is_imported || importing === b.name"
              @click="importBlob(b)"
            >
              <span v-if="importing === b.name" class="spinner"></span>
              <span v-else>Import</span>
            </button>
          </td>
        </tr>
      </tbody>
    </table>
    <p v-else class="muted">No blobs found in the configured container.</p>
  </section>
</template>

<style scoped>
.page-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  margin-bottom: 22px;
}
.page-header h1 { margin: 0 0 4px; font-size: 22px; }
.page-header p { margin: 0; }
.section-head {
  display: flex; align-items: center; justify-content: space-between;
  margin-bottom: 14px;
}
.section-head h2 { margin: 0; font-size: 16px; }
code {
  font-size: 12.5px;
  background: var(--surface-2);
  padding: 1px 6px;
  border-radius: 4px;
}
</style>
