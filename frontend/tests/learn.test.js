import test from 'node:test'
import assert from 'node:assert/strict'
import { readProgress, unlockedIndex } from '../src/lib/learnProgress.js'
import { compound, exposure, recovery } from '../src/lib/learnMath.js'
import { RUNGS, RUNG_STEPS } from '../src/lib/learnContent.js'
import { SOURCES, TOPICS, TOPIC_STEPS } from '../src/lib/learnTopics.js'
import { TERMS } from '../src/lib/learnGlossary.js'

test('lesson and topic curriculum has unique IDs, keyed answers and trusted source URLs', () => {
  assert.equal(new Set(RUNGS.map(rung => rung.id)).size, RUNGS.length)
  assert.equal(new Set(TOPICS.map(topic => topic.id)).size, TOPICS.length)
  for (const [id, topic] of [...RUNGS.map(rung => [rung.id, RUNG_STEPS[rung.id]]), ...TOPICS.map(topic => [topic.id, TOPIC_STEPS[topic.id]])]) {
    assert.ok(topic?.length, `missing steps for ${id}`)
    for (const step of topic) {
      if (!step.choices) continue
      assert.equal(step.choices.filter(choice => choice.gut).length, 1, `${id}:${step.concept}`)
      assert.equal(new Set(step.choices.map(choice => choice.v)).size, step.choices.length, `${id}:${step.concept}`)
      if (step.source) assert.equal(new URL(step.source.url).protocol, 'https:')
    }
  }
  assert.equal(TOPIC_STEPS.stocks.length, 5)
  assert.ok(TOPIC_STEPS.stocks.every(step => step.source.url === SOURCES.stocks.url))
  assert.equal(new Set(TERMS.map(term => term.id)).size, TERMS.length)
})

test('year-end fees reduce the next starting balance and inflation reduces purchasing power separately', () => {
  const rows = compound({ years: 2, growth: 10, fee: 1, inflation: 10 })
  assert.equal(rows.length, 3)
  assert.deepEqual(rows[0], { year: 0, gross: 10000, net: 10000, real: 10000 })
  assert.equal(rows[2].gross.toFixed(2), '12100.00')
  assert.equal(rows[2].net.toFixed(2), '11859.21')
  assert.equal(rows[2].real.toFixed(2), '9801.00')
  assert.equal(compound({ years: 1, growth: -10, fee: 0, inflation: 0 })[1].real, 9000)
})

test('recovery uses the lower balance and total loss has no finite recovery', () => {
  assert.equal(recovery(20), 25)
  assert.equal(recovery(50), 100)
  assert.equal(recovery(0), 0)
  assert.equal(recovery(100), null)
})

test('direct and indirect ownership are weighted, not added as raw percentages', () => {
  assert.equal(exposure(20, 10), 28)
  assert.equal(exposure(0, 15), 15)
  assert.equal(exposure(100, 15), 100)
})

test('skipping opens the next lesson without inflating completion or losing a topic bookmark', () => {
  const progress = readProgress(JSON.stringify({
    completed: ['ground', 'ground', 'retired'], skipped: ['ground', 'map'],
    topics: ['indices'], steps: { 'topic:lingo': 2, calls: -1 }, stumbles: ['Bid, ask & spread'],
  }))
  assert.deepEqual(progress.completed, ['ground'])
  assert.deepEqual(progress.skipped, ['map'])
  assert.equal(unlockedIndex(progress), 2)
  assert.equal(progress.steps['topic:lingo'], 2)
  assert.equal(progress.steps.calls, undefined)
  assert.deepEqual(progress.topics, ['indices'])
  assert.deepEqual(progress.stumbles, ['Bid, ask & spread'])
})

test('existing progress survives invalid or outdated stored fields without opening a blank player', () => {
  assert.equal(readProgress('{'), null)
  assert.equal(readProgress('null'), null)
  const progress = readProgress('{"steps":{"ground":9999},"completed":["map"],"stumbles":{},"topics":false}')
  assert.equal(unlockedIndex(progress), 0)
  assert.deepEqual(progress.steps, {})
  assert.deepEqual(progress.stumbles, [])
  assert.deepEqual(progress.topics, [])
})