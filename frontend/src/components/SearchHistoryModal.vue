<script setup lang="ts">
import { ref } from 'vue'
import { PlusCircle, Search, X } from 'lucide-vue-next'
import { apiRequest } from '../api/client'
import { useSessionStore } from '../stores/useSessionStore'
import { useTaskStore } from '../stores/useTaskStore'
import type { SearchHit } from '../types'

const emit = defineEmits<{ (e: 'close'): void }>()

const sessionStore = useSessionStore()
const taskStore = useTaskStore()

const query = ref('')
const hits = ref<SearchHit[]>([])
const loading = ref(false)
const searched = ref(false)

async function runSearch() {
  if (!query.value.trim()) return
  loading.value = true
  searched.value = true
  try {
    const res = await apiRequest(`/api/search?q=${encodeURIComponent(query.value.trim())}`)
    hits.value = res.hits || []
  } catch (err: any) {
    taskStore.notify(err.message || '检索失败', 'error')
  } finally {
    loading.value = false
  }
}

function attachRecall(hit: SearchHit) {
  sessionStore.addRecalledSnippet(`第${hit.episode}卷 T${hit.turn}`, hit.full_excerpt)
  taskStore.notify(`已附带召回：第${hit.episode}卷 T${hit.turn}`, 'info')
}
</script>

<template>
  <div class="ios-modal-backdrop" @click.self="emit('close')">
    <div class="ios-modal-sheet">
      <div class="ios-modal-header">
        <h2>往卷原文检索</h2>
        <button class="ios-btn ios-btn-icon" aria-label="关闭" @click="emit('close')">
          <X :size="16" :stroke-width="1.75" aria-hidden="true" />
        </button>
      </div>

      <div class="ios-modal-body">
        <form class="search-bar" @submit.prevent="runSearch">
          <input v-model="query" class="ios-input" placeholder="输入人物、道具、地名或台词关键词…" autofocus />
          <button type="submit" class="ios-btn ios-btn-primary" :disabled="loading">
            <Search :size="14" :stroke-width="1.75" aria-hidden="true" /><span>{{ loading ? '检索中…' : '检索' }}</span>
          </button>
        </form>

        <div class="hit-list">
          <div v-for="hit in hits" :key="`${hit.session_id}_${hit.msg_id}`" class="hit-card ios-card">
            <div class="hit-head">
              <span class="hit-meta">第{{ hit.episode }}卷 · T{{ hit.turn }} · {{ hit.role === 'user' ? '玩家' : 'GM' }}</span>
              <button class="ios-btn ios-btn-soft sm-btn" @click="attachRecall(hit)">
                <PlusCircle :size="12" :stroke-width="1.75" aria-hidden="true" /><span>本轮附带召回</span>
              </button>
            </div>
            <p class="hit-snippet">{{ hit.snippet }}</p>
          </div>
          <div v-if="searched && !loading && hits.length === 0" class="empty-msg">未找到匹配片段</div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.search-bar { display: flex; gap: 8px; margin-bottom: 14px; }
.hit-list { display: flex; flex-direction: column; gap: 8px; }
.hit-card { padding: 10px 12px; }
.hit-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 6px; }
.hit-meta { font-size: 12px; font-weight: 600; color: var(--ios-label-secondary); }
.hit-snippet { margin: 0; font-size: 13px; line-height: 1.5; }
.sm-btn { height: 26px; padding: 0 8px; font-size: 12px; }
.empty-msg { text-align: center; padding: 24px; color: var(--ios-label-secondary); }
</style>
