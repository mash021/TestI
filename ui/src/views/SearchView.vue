<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import client from '../api/client'
import Icon from '../components/Icon.vue'

const route = useRoute()
const router = useRouter()

// ---------------------------------------------------------------------------
// Quick (free-text) search state
// ---------------------------------------------------------------------------

const q = ref(route.query.q || '')
const loading = ref(false)
const error = ref('')
const result = ref({ datasets: [], records: [] })

const hasResults = computed(
  () => result.value.datasets.length > 0 || result.value.records.length > 0,
)

let debounce
function onInput() {
  router.replace({ name: 'search', query: { q: q.value } })
}

async function runSearch(query) {
  if (!query || !query.trim()) {
    result.value = { datasets: [], records: [] }
    return
  }
  loading.value = true
  error.value = ''
  try {
    const { data } = await client.get('/search', { params: { q: query, limit: 50 } })
    result.value = data
  } catch (e) {
    error.value = e?.response?.data?.detail || 'Search failed'
  } finally {
    loading.value = false
  }
}

function highlight(text) {
  const query = q.value
  if (!query) return text
  const safe = query.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  return (text || '').replace(
    new RegExp(`(${safe})`, 'gi'),
    '<mark>$1</mark>',
  )
}

function openDataset(d) {
  router.push({ name: 'dataset-detail', params: { id: d.id } })
}
function openRecord(r) {
  router.push({ name: 'dataset-detail', params: { id: r.dataset_id } })
}

watch(
  () => route.query.q,
  (val) => {
    q.value = val || ''
    clearTimeout(debounce)
    debounce = setTimeout(() => runSearch(q.value), 200)
  },
  { immediate: true },
)

// ---------------------------------------------------------------------------
// Advanced filter state
// ---------------------------------------------------------------------------

const showAdvanced = ref(false)
const datasets = ref([])
const selectedDataset = ref('')
const matchMode = ref('all')
const fields = ref([])
const filters = ref([newFilter()])
const sortField = ref('')
const sortDir = ref('desc')
const advLoading = ref(false)
const advError = ref('')
const advResult = ref({ items: [], total: null, took_ms: 0, sql_preview: null })

const OPS = [
  { value: 'eq', label: 'equals' },
  { value: 'ne', label: 'not equals' },
  { value: 'contains', label: 'contains' },
  { value: 'starts_with', label: 'starts with' },
  { value: 'ends_with', label: 'ends with' },
  { value: 'gt', label: '>' },
  { value: 'gte', label: '>=' },
  { value: 'lt', label: '<' },
  { value: 'lte', label: '<=' },
  { value: 'in', label: 'in (csv)' },
  { value: 'between', label: 'between (a,b)' },
  { value: 'exists', label: 'has key' },
  { value: 'not_exists', label: 'missing key' },
  { value: 'is_null', label: 'is null' },
]
const VALUE_LESS_OPS = new Set(['exists', 'not_exists', 'is_null'])

function newFilter() {
  return { field: '', op: 'eq', value: '' }
}

function addFilter() {
  filters.value.push(newFilter())
}
function removeFilter(i) {
  filters.value.splice(i, 1)
  if (!filters.value.length) filters.value.push(newFilter())
}

async function loadDatasets() {
  try {
    const { data } = await client.get('/datasets')
    datasets.value = data
  } catch {
    /* surfaced elsewhere */
  }
}

async function loadFields() {
  try {
    const params = selectedDataset.value
      ? { dataset_id: selectedDataset.value }
      : {}
    const { data } = await client.get('/search/fields', { params })
    fields.value = data
  } catch {
    fields.value = []
  }
}

watch(selectedDataset, loadFields)

function buildRule(f) {
  const r = { field: f.field.trim(), op: f.op }
  if (VALUE_LESS_OPS.has(f.op)) return r
  if (f.op === 'in') {
    r.values = (f.value || '').split(',').map((s) => s.trim()).filter(Boolean)
  } else if (f.op === 'between') {
    const parts = (f.value || '').split(',').map((s) => s.trim())
    r.values = parts.slice(0, 2).map(Number)
  } else if (['gt', 'gte', 'lt', 'lte'].includes(f.op)) {
    r.value = Number(f.value)
  } else {
    r.value = f.value
  }
  return r
}

async function applyFilters() {
  advError.value = ''
  advLoading.value = true
  try {
    const payload = {
      dataset_id: selectedDataset.value || null,
      filters: filters.value.filter((f) => f.field).map(buildRule),
      match: matchMode.value,
      sort: sortField.value
        ? [{ field: sortField.value, dir: sortDir.value }]
        : [],
      limit: 50,
      include_total: true,
    }
    const { data } = await client.post('/search/advanced', payload)
    advResult.value = data
  } catch (e) {
    advError.value =
      e?.response?.data?.error?.message ||
      e?.response?.data?.detail ||
      'Filter failed'
  } finally {
    advLoading.value = false
  }
}

function clearFilters() {
  filters.value = [newFilter()]
  sortField.value = ''
  advResult.value = { items: [], total: null, took_ms: 0, sql_preview: null }
}

function openAdvancedHit(r) {
  router.push({ name: 'dataset-detail', params: { id: r.dataset_id } })
}

function rowPreview(payload) {
  if (!payload) return ''
  const keys = Object.keys(payload).slice(0, 4)
  return keys.map((k) => `${k}: ${formatVal(payload[k])}`).join(' · ')
}
function formatVal(v) {
  if (v == null) return ''
  if (typeof v === 'object') return JSON.stringify(v).slice(0, 30)
  const s = String(v)
  return s.length > 40 ? s.slice(0, 40) + '…' : s
}

onMounted(() => {
  loadDatasets()
  loadFields()
})
</script>

<template>
  <header class="page-header">
    <div>
      <h1>Search</h1>
      <p class="muted">Find datasets and records across the whole CRM</p>
    </div>
    <button class="btn-secondary" @click="showAdvanced = !showAdvanced">
      <Icon name="sliders" :size="14" />
      {{ showAdvanced ? 'Hide advanced' : 'Advanced filters' }}
    </button>
  </header>

  <!-- Quick (free-text) search -->
  <div class="card search-card" style="margin-bottom: 18px">
    <Icon name="search" :size="18" class="search-card-icon" />
    <input
      v-model="q"
      @input="onInput"
      placeholder="Type to search across all datasets and records…"
      :autofocus="!showAdvanced"
    />
  </div>

  <!-- Advanced filter panel -->
  <section v-if="showAdvanced" class="card adv-panel">
    <div class="adv-head">
      <h2><Icon name="filter" :size="16" /> Advanced filter</h2>
      <span class="muted">Structured rules — backed by JSONB GIN index</span>
    </div>

    <div class="adv-row">
      <label>
        Dataset
        <select v-model="selectedDataset">
          <option value="">All datasets</option>
          <option v-for="d in datasets" :key="d.id" :value="d.id">
            {{ d.name }} ({{ d.record_count }})
          </option>
        </select>
      </label>
      <label>
        Match
        <select v-model="matchMode">
          <option value="all">all (AND)</option>
          <option value="any">any (OR)</option>
        </select>
      </label>
      <label>
        Sort by
        <select v-model="sortField">
          <option value="">— default —</option>
          <option v-for="f in fields" :key="f.field" :value="f.field">
            {{ f.field }}
          </option>
        </select>
      </label>
      <label v-if="sortField">
        Direction
        <select v-model="sortDir">
          <option value="desc">desc</option>
          <option value="asc">asc</option>
        </select>
      </label>
    </div>

    <div class="rules">
      <div v-for="(f, i) in filters" :key="i" class="rule">
        <select v-model="f.field" class="rule-field">
          <option value="" disabled>Pick field…</option>
          <option v-for="fld in fields" :key="fld.field" :value="fld.field">
            {{ fld.field }}<span v-if="fld.type"> ({{ fld.type }})</span>
          </option>
        </select>
        <select v-model="f.op" class="rule-op">
          <option v-for="o in OPS" :key="o.value" :value="o.value">{{ o.label }}</option>
        </select>
        <input
          v-if="!VALUE_LESS_OPS.has(f.op)"
          v-model="f.value"
          :placeholder="
            f.op === 'in' ? 'a, b, c' : f.op === 'between' ? 'min, max' : 'value'
          "
          class="rule-val"
          @keyup.enter="applyFilters"
        />
        <span v-else class="rule-val muted">— no value —</span>
        <button
          class="icon-btn rule-rm"
          @click="removeFilter(i)"
          title="Remove"
          aria-label="Remove rule"
        >
          <Icon name="trash" :size="14" />
        </button>
      </div>
      <button class="btn-ghost add-rule" @click="addFilter">
        <Icon name="plus" :size="14" /> Add filter
      </button>
    </div>

    <div class="adv-actions">
      <button class="btn-primary" :disabled="advLoading" @click="applyFilters">
        <Icon v-if="advLoading" name="loader" :size="14" class="spin" />
        <Icon v-else name="search" :size="14" />
        Apply filters
      </button>
      <button class="btn-secondary" @click="clearFilters">
        <Icon name="x" :size="14" /> Clear
      </button>
      <span v-if="advResult.total !== null && advResult.total !== undefined" class="muted">
        {{ advResult.total }} match{{ advResult.total === 1 ? '' : 'es' }} ·
        {{ advResult.took_ms }}ms
      </span>
    </div>

    <div v-if="advError" class="alert error">{{ advError }}</div>

    <pre v-if="advResult.sql_preview" class="sql-preview" :title="advResult.sql_preview">{{ advResult.sql_preview }}</pre>
  </section>

  <!-- Advanced results -->
  <section v-if="showAdvanced && advResult.items.length" class="card adv-results">
    <div class="section-head">
      <h2>Filter results</h2>
      <span class="muted">{{ advResult.items.length }} of {{ advResult.total }} shown</span>
    </div>
    <ul class="hits">
      <li v-for="r in advResult.items" :key="r.id" @click="openAdvancedHit(r)">
        <div class="hit-head">
          <span class="tag">{{ r.dataset_name }}</span>
          <code v-if="r.external_id">{{ r.external_id }}</code>
          <span class="spacer"></span>
          <button class="icon-btn" @click.stop="openAdvancedHit(r)" title="Open" aria-label="Open">
            <Icon name="open" :size="14" />
          </button>
        </div>
        <p class="snippet">{{ rowPreview(r.payload) }}</p>
      </li>
    </ul>
  </section>

  <!-- Quick search results -->
  <div v-if="!showAdvanced">
    <div v-if="error" class="alert error" style="margin-bottom: 16px">{{ error }}</div>

    <div v-if="loading" class="muted" style="margin-bottom: 16px">
      <span class="spinner"></span> Searching…
    </div>

    <div v-if="!q" class="muted">Start typing to search.</div>
    <div v-else-if="!loading && !hasResults" class="muted">
      No results for <strong>{{ q }}</strong>.
    </div>

    <section v-if="result.datasets.length" class="card" style="margin-bottom: 18px">
      <div class="section-head">
        <h2>Datasets</h2>
        <span class="muted">{{ result.datasets.length }} matching</span>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Name</th>
              <th class="hide-sm">Source blob</th>
              <th>Records</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="d in result.datasets" :key="d.id">
              <td>
                <a href="#" @click.prevent="openDataset(d)">
                  <strong v-html="highlight(d.name)"></strong>
                </a>
                <div v-if="d.description" class="muted" v-html="highlight(d.description)"></div>
              </td>
              <td class="hide-sm"><code v-html="highlight(d.source_blob)"></code></td>
              <td>{{ d.record_count }}</td>
              <td style="text-align: right">
                <button class="icon-btn" @click="openDataset(d)" title="Open" aria-label="Open">
                  <Icon name="open" />
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section v-if="result.records.length" class="card">
      <div class="section-head">
        <h2>Records</h2>
        <span class="muted">{{ result.records.length }} matching</span>
      </div>
      <ul class="hits">
        <li v-for="r in result.records" :key="r.id" @click="openRecord(r)">
          <div class="hit-head">
            <span class="tag">{{ r.dataset_name }}</span>
            <code v-if="r.external_id">{{ r.external_id }}</code>
            <span class="spacer"></span>
            <button
              class="icon-btn"
              @click.stop="openRecord(r)"
              title="Open dataset"
              aria-label="Open dataset"
            >
              <Icon name="open" :size="14" />
            </button>
          </div>
          <p class="snippet" v-html="highlight(r.snippet)"></p>
        </li>
      </ul>
    </section>
  </div>
</template>

<style scoped>
.page-header {
  margin-bottom: 22px;
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 12px;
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

.search-card { position: relative; padding: 0; }
.search-card .search-card-icon {
  position: absolute; left: 16px; top: 50%; transform: translateY(-50%);
  color: var(--text-muted); pointer-events: none;
}
.search-card input {
  border: none; background: transparent; font-size: 15px;
  padding: 16px 18px 16px 44px; border-radius: 12px;
}
.search-card input:focus { box-shadow: none; }

/* ---------------- Advanced panel ---------------- */
.adv-panel { margin-bottom: 18px; }
.adv-head {
  display: flex; align-items: center; justify-content: space-between;
  margin-bottom: 14px;
}
.adv-head h2 {
  margin: 0; font-size: 15px; display: flex; align-items: center; gap: 8px;
}
.adv-row {
  display: grid;
  grid-template-columns: 2fr 1fr 1fr 1fr;
  gap: 10px;
  margin-bottom: 14px;
}
.adv-row label {
  display: flex; flex-direction: column; gap: 4px;
  font-size: 12px; color: var(--text-muted);
}
.adv-row select {
  font-size: 13px;
}

.rules {
  display: flex; flex-direction: column; gap: 8px;
  background: var(--surface-2);
  padding: 12px;
  border-radius: 10px;
  margin-bottom: 14px;
}
.rule {
  display: grid;
  grid-template-columns: minmax(140px, 1.5fr) minmax(120px, 1fr) minmax(140px, 2fr) auto;
  gap: 8px;
  align-items: center;
}
.rule select, .rule input {
  font-size: 13px;
  background: var(--surface);
}
.rule-val.muted {
  font-style: italic;
  padding: 6px 10px;
}
.rule-rm {
  width: 30px; height: 30px;
}
.add-rule {
  align-self: flex-start;
  background: transparent;
  color: var(--primary);
  border: 1px dashed var(--border);
  padding: 6px 12px;
  border-radius: 8px;
  font-size: 13px;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
}
.add-rule:hover { background: var(--surface); }

.adv-actions {
  display: flex; align-items: center; gap: 10px; flex-wrap: wrap;
}
.sql-preview {
  margin-top: 12px;
  font-family: ui-monospace, 'SF Mono', Menlo, monospace;
  font-size: 11.5px;
  color: var(--text-muted);
  background: var(--surface-2);
  padding: 8px 10px;
  border-radius: 8px;
  overflow-x: auto;
  white-space: pre-wrap;
  word-break: break-all;
}

.spin { animation: spin 1s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }

/* ---------------- Result hits (shared) ---------------- */
.hits {
  list-style: none; padding: 0; margin: 0;
  display: flex; flex-direction: column; gap: 10px;
}
.hits li {
  padding: 12px 14px; border: 1px solid var(--border); border-radius: 10px;
  background: var(--surface); cursor: pointer;
  transition: border-color 120ms, box-shadow 120ms, background 120ms;
}
.hits li:hover { border-color: var(--primary); background: var(--surface-2); }
.hit-head {
  display: flex; align-items: center; gap: 10px; margin-bottom: 8px; min-width: 0;
}
.hit-head .spacer { flex: 1; }
.hit-head code {
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 220px;
}
.snippet {
  margin: 0;
  font-family: ui-monospace, 'SF Mono', Menlo, monospace;
  font-size: 12.5px;
  color: var(--text-muted);
  line-height: 1.55;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  word-break: break-word;
}
.snippet :deep(mark),
:deep(mark) {
  background: #fff3a8;
  color: inherit;
  padding: 0 2px;
  border-radius: 3px;
}

@media (max-width: 720px) {
  .page-header {
    flex-direction: column; align-items: flex-start;
  }
  .adv-row {
    grid-template-columns: 1fr 1fr;
  }
  .rule {
    grid-template-columns: 1fr 1fr;
  }
  .rule-val {
    grid-column: 1 / -1;
  }
  .rule-rm {
    position: absolute;
    /* fallback for narrow screens: still removable */
  }
}
</style>
