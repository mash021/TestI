<script setup>
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import client from '../api/client'
import Icon from '../components/Icon.vue'
import PipelineFlow from '../components/PipelineFlow.vue'

const router = useRouter()
const datasets = ref([])
const blobs = ref([])
const stats = ref({})
const loading = ref(false)
const importing = ref('')
const error = ref('')

async function refresh() {
  loading.value = true
  error.value = ''
  try {
    const [a, b, s] = await Promise.all([
      client.get('/datasets'),
      client.get('/datasets/blobs'),
      client.get('/stats'),
    ])
    datasets.value = a.data
    blobs.value = b.data
    stats.value = s.data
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
      <h1>Data Pipeline</h1>
      <p class="muted">Azure Blob → Ingestion → PostgreSQL · monitor your data flow</p>
    </div>
    <button
      class="icon-btn"
      :class="{ spinning: loading }"
      @click="refresh"
      :disabled="loading"
      title="Refresh"
      aria-label="Refresh"
    >
      <Icon v-if="!loading" name="refresh" />
      <span v-else class="spinner"></span>
    </button>
  </header>

  <PipelineFlow :stats="stats" style="margin-bottom: 22px" />

  <div v-if="error" class="alert error" style="margin-bottom:16px">{{ error }}</div>

  <section class="card" style="margin-bottom: 22px">
    <div class="section-head">
      <h2>
        <Icon name="activity" :size="16" class="head-ico" />
        Active pipelines
      </h2>
      <span class="muted">{{ datasets.length }} running</span>
    </div>

    <ul v-if="datasets.length" class="row-list">
      <li
        v-for="ds in datasets"
        :key="ds.id"
        class="row"
        @click="open(ds)"
      >
        <div class="pipeline-mini">
          <span class="node src" title="Source"><Icon name="cloud" :size="12" /></span>
          <span class="line"></span>
          <span class="node dst" title="Sink"><Icon name="server" :size="12" /></span>
        </div>
        <div class="row-main">
          <div class="row-title">
            {{ ds.name }}
            <span class="status-pill" title="Pipeline status">
              <span class="dot"></span> active
            </span>
          </div>
          <div class="row-sub">
            <code>{{ ds.source_blob }}</code>
            <span class="dot-sep">·</span>
            <Icon name="clock" :size="11" />
            <span>{{ fmtDate(ds.imported_at) }}</span>
          </div>
        </div>
        <div class="row-stat">
          <div class="stat-num">{{ ds.record_count }}</div>
          <div class="stat-label">records</div>
        </div>
        <div class="row-actions" @click.stop>
          <button class="icon-btn" @click="open(ds)" title="Inspect data" aria-label="Inspect">
            <Icon name="open" />
          </button>
          <button
            class="icon-btn danger"
            @click="remove(ds)"
            title="Drop pipeline"
            aria-label="Drop"
          >
            <Icon name="trash" />
          </button>
        </div>
      </li>
    </ul>
    <p v-else class="muted">
      No active pipelines yet — trigger one from the available sources below.
    </p>
  </section>

  <section class="card">
    <div class="section-head">
      <h2>
        <Icon name="cloud" :size="16" class="head-ico" />
        Available sources
      </h2>
      <span class="muted">{{ blobs.length }} in container</span>
    </div>

    <ul v-if="blobs.length" class="row-list">
      <li v-for="b in blobs" :key="b.name" class="row blob-row">
        <div class="row-icon src-icon"><Icon name="cloud" :size="18" /></div>
        <div class="row-main">
          <div class="row-title"><code>{{ b.name }}</code></div>
          <div class="row-sub">
            <span v-if="b.size">{{ b.size }} B</span>
            <span v-if="b.size" class="dot-sep">·</span>
            <Icon name="clock" :size="11" />
            <span>{{ fmtDate(b.last_modified) }}</span>
          </div>
        </div>
        <div class="row-status">
          <span v-if="b.is_imported" class="tag success">
            <Icon name="check-circle" :size="11" /> loaded
          </span>
          <span v-else class="tag muted">pending</span>
        </div>
        <div class="row-actions">
          <button
            class="primary with-icon"
            :disabled="b.is_imported || importing === b.name"
            @click="importBlob(b)"
            :title="b.is_imported ? 'Already loaded' : 'Trigger pipeline run'"
          >
            <span v-if="importing === b.name" class="spinner"></span>
            <template v-else>
              <Icon name="play" :size="13" />
              <span>{{ b.is_imported ? 'Done' : 'Run' }}</span>
            </template>
          </button>
        </div>
      </li>
    </ul>
    <p v-else class="muted">No blobs found in the configured container.</p>
  </section>
</template>

<style scoped>
.page-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 14px;
  flex-wrap: wrap;
  margin-bottom: 22px;
}
.page-header h1 { margin: 0 0 4px; font-size: 22px; }
.page-header p { margin: 0; }
@media (max-width: 720px) {
  .page-header h1 { font-size: 19px; }
}
.section-head {
  display: flex; align-items: center; justify-content: space-between;
  margin-bottom: 14px;
}
.section-head h2 { margin: 0; font-size: 16px; }
code {
  font-size: 12.5px;
  background: var(--surface-2);
  padding: 2px 8px;
  border-radius: 4px;
}
.icon-btn.spinning :deep(.icon) {
  animation: spin 0.8s linear infinite;
}

.row-list {
  list-style: none;
  padding: 0;
  margin: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.row {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 12px 14px;
  border: 1px solid var(--border);
  border-radius: 10px;
  background: var(--surface);
  transition: border-color 120ms, background 120ms;
  cursor: pointer;
}
.row:hover {
  border-color: var(--primary);
  background: var(--surface-2);
}
.blob-row { cursor: default; }
.blob-row:hover { border-color: var(--border); background: var(--surface); }

.row-icon {
  width: 36px;
  height: 36px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--primary-50);
  color: var(--primary);
  border-radius: 8px;
  flex-shrink: 0;
}
.row-icon.src-icon {
  background: #e7f0fb;
  color: #0078d4;
}

.pipeline-mini {
  display: flex;
  align-items: center;
  flex-shrink: 0;
}
.pipeline-mini .node {
  width: 24px;
  height: 24px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #fff;
}
.pipeline-mini .node.src { background: #0078d4; }
.pipeline-mini .node.dst { background: #27ae60; }
.pipeline-mini .line {
  width: 18px;
  height: 2px;
  background: linear-gradient(90deg, #0078d4 0%, #27ae60 100%);
  position: relative;
}
.pipeline-mini .line::after {
  content: '';
  position: absolute;
  inset: 0;
  background: linear-gradient(90deg, transparent 0%, rgba(255,255,255,0.7) 50%, transparent 100%);
  animation: flow 1.8s linear infinite;
}
@keyframes flow {
  0%   { transform: translateX(-100%); }
  100% { transform: translateX(100%); }
}

.status-pill {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 11px;
  font-weight: 500;
  color: var(--success);
  background: #e6f7ee;
  padding: 2px 8px;
  border-radius: 999px;
  margin-left: 8px;
  vertical-align: middle;
}
.status-pill .dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--success);
  box-shadow: 0 0 0 0 rgba(39, 174, 96, 0.55);
  animation: pulse 1.6s ease-out infinite;
}
@keyframes pulse {
  0%   { box-shadow: 0 0 0 0 rgba(39, 174, 96, 0.55); }
  70%  { box-shadow: 0 0 0 6px rgba(39, 174, 96, 0); }
  100% { box-shadow: 0 0 0 0 rgba(39, 174, 96, 0); }
}

.head-ico {
  vertical-align: middle;
  margin-right: 6px;
  color: var(--text-muted);
}
.section-head h2 { display: inline-flex; align-items: center; }

.tag {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}
.row-main {
  flex: 1;
  min-width: 0;
}
.row-title {
  font-weight: 600;
  font-size: 14px;
  color: var(--text);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.row-sub {
  font-size: 12.5px;
  color: var(--text-muted);
  margin-top: 2px;
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}
.dot-sep { opacity: 0.5; }

.row-stat {
  text-align: right;
  min-width: 64px;
}
.stat-num {
  font-weight: 700;
  font-size: 18px;
  line-height: 1.1;
}
.stat-label {
  font-size: 11px;
  color: var(--text-muted);
  text-transform: uppercase;
  letter-spacing: 0.04em;
}

.row-status { flex-shrink: 0; }

.row-actions {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}

@media (max-width: 720px) {
  .row { gap: 10px; padding: 10px 12px; }
  .row-icon { width: 30px; height: 30px; }
  .row-stat { display: none; }
  .row-sub code { display: none; }
  .pipeline-mini .line { width: 12px; }
  .pipeline-mini .node { width: 22px; height: 22px; }
  .status-pill { display: none; }
}
</style>
