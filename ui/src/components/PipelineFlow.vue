<script setup>
import Icon from './Icon.vue'

defineProps({
  stats: { type: Object, default: () => ({}) },
})

function fmtRelative(iso) {
  if (!iso) return 'never'
  const diff = (Date.now() - new Date(iso).getTime()) / 1000
  if (diff < 60) return `${Math.round(diff)}s ago`
  if (diff < 3600) return `${Math.round(diff / 60)}m ago`
  if (diff < 86400) return `${Math.round(diff / 3600)}h ago`
  return `${Math.round(diff / 86400)}d ago`
}
</script>

<template>
  <div class="pipeline">
    <div class="stage source">
      <div class="stage-head">
        <Icon name="cloud" :size="22" />
        <span class="stage-label">Source</span>
      </div>
      <div class="stage-name">Azure Blob</div>
      <div class="stage-stat">
        <span class="num">{{ stats.source_blobs ?? '—' }}</span>
        <span class="unit">datasets</span>
      </div>
    </div>

    <div class="connector">
      <div class="arrow"><Icon name="arrow-right" :size="20" /></div>
      <div class="label">extract</div>
    </div>

    <div class="stage process">
      <div class="stage-head">
        <Icon name="play" :size="22" />
        <span class="stage-label">Ingest</span>
      </div>
      <div class="stage-name">FastAPI worker</div>
      <div class="stage-stat">
        <span class="num">{{ stats.active_pipelines ?? '—' }}</span>
        <span class="unit">runs</span>
      </div>
    </div>

    <div class="connector">
      <div class="arrow"><Icon name="arrow-right" :size="20" /></div>
      <div class="label">load</div>
    </div>

    <div class="stage sink">
      <div class="stage-head">
        <Icon name="server" :size="22" />
        <span class="stage-label">Sink</span>
      </div>
      <div class="stage-name">PostgreSQL</div>
      <div class="stage-stat">
        <span class="num">{{ stats.total_records ?? '—' }}</span>
        <span class="unit">records</span>
      </div>
    </div>

    <div class="last-run" v-if="stats.last_run_at">
      <Icon name="clock" :size="13" />
      <span>last run {{ fmtRelative(stats.last_run_at) }}</span>
      <span v-if="stats.last_run_dataset" class="muted-dot">·</span>
      <code v-if="stats.last_run_dataset">{{ stats.last_run_dataset }}</code>
    </div>
  </div>
</template>

<style scoped>
.pipeline {
  background: linear-gradient(180deg, #1f2430 0%, #2a3142 100%);
  color: #fff;
  border-radius: 14px;
  padding: 22px;
  display: grid;
  grid-template-columns: 1fr auto 1fr auto 1fr;
  gap: 14px;
  align-items: stretch;
  position: relative;
  overflow: hidden;
}
.pipeline::before {
  content: '';
  position: absolute;
  inset: 0;
  background:
    radial-gradient(circle at 20% 20%, rgba(0, 120, 212, 0.18) 0%, transparent 40%),
    radial-gradient(circle at 80% 80%, rgba(39, 174, 96, 0.12) 0%, transparent 40%);
  pointer-events: none;
}

.stage {
  position: relative;
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-radius: 12px;
  padding: 14px 16px;
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}
.stage.source  { border-left: 3px solid #0078d4; }
.stage.process { border-left: 3px solid #f2c037; }
.stage.sink    { border-left: 3px solid #27ae60; }

.stage-head {
  display: flex;
  align-items: center;
  gap: 8px;
  color: rgba(255, 255, 255, 0.75);
}
.stage-label {
  font-size: 11px;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.08em;
}
.stage-name {
  font-size: 15px;
  font-weight: 600;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.stage-stat {
  margin-top: auto;
  display: flex;
  align-items: baseline;
  gap: 6px;
}
.stage-stat .num {
  font-size: 26px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}
.stage-stat .unit {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.55);
}

.connector {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 4px;
  position: relative;
  z-index: 1;
}
.arrow {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.08);
  display: flex;
  align-items: center;
  justify-content: center;
  color: rgba(255, 255, 255, 0.7);
}
.connector .label {
  font-size: 10px;
  text-transform: uppercase;
  letter-spacing: 0.1em;
  color: rgba(255, 255, 255, 0.45);
}

.last-run {
  grid-column: 1 / -1;
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: rgba(255, 255, 255, 0.55);
  margin-top: 6px;
}
.last-run code {
  background: rgba(255, 255, 255, 0.08);
  color: #fff;
  padding: 1px 6px;
  border-radius: 4px;
  font-size: 11.5px;
}
.muted-dot { opacity: 0.35; }

@media (max-width: 820px) {
  .pipeline {
    grid-template-columns: 1fr;
    gap: 8px;
    padding: 16px;
  }
  .connector {
    transform: rotate(90deg);
    height: 24px;
  }
}
</style>
