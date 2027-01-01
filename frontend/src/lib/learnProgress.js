import { RUNGS, RUNG_STEPS } from './learnContent.js'
import { TOPICS, TOPIC_STEPS } from './learnTopics.js'

const lessons = new Set(RUNGS.map(rung => rung.id))
const topics = new Set(TOPICS.map(topic => topic.id))

function uniqueStrings(values) {
  return Array.isArray(values) ? [...new Set(values.filter(value => typeof value === 'string'))] : []
}

export function readProgress(raw) {
  let saved
  try { saved = JSON.parse(raw) } catch { return null }
  if (!saved || typeof saved !== 'object' || Array.isArray(saved)) return null
  const completed = uniqueStrings(saved.completed).filter(id => lessons.has(id))
  const steps = {}
  for (const [key, index] of Object.entries(saved.steps || {})) {
    const list = key.startsWith('topic:') ? TOPIC_STEPS[key.slice(6)] : RUNG_STEPS[key]
    if (Array.isArray(list) && Number.isInteger(index) && index >= 0 && index < list.length) steps[key] = index
  }
  return {
    started: Boolean(saved.started || completed.length || Object.keys(steps).some(key => lessons.has(key))),
    placement: saved.placement,
    completed, steps,
    skipped: uniqueStrings(saved.skipped).filter(id => lessons.has(id) && !completed.includes(id)),
    topics: uniqueStrings(saved.topics).filter(id => topics.has(id)),
    stumbles: uniqueStrings(saved.stumbles),
  }
}

export function unlockedIndex(progress) {
  const visited = new Set([...(progress?.completed || []), ...(progress?.skipped || [])])
  const first = RUNGS.findIndex(rung => !visited.has(rung.id))
  return first < 0 ? RUNGS.length - 1 : first
}