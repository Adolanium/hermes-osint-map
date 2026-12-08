import assert from 'node:assert/strict'
import test from 'node:test'
import { MESSAGES, REDESIGN, registerStrings } from '../src/i18n.js'
import { DELIVERIES } from '../src/watch.js'

test('the redesign layer only rewords strings classic already has', () => {
  for (const [locale, layer] of Object.entries(REDESIGN)) {
    assert.ok(MESSAGES[locale], `no classic bundle for ${locale}`)
    for (const key of Object.keys(layer)) assert.ok(key in MESSAGES[locale], `${locale}.${key} is not a classic string`)
  }
})

test('the redesign layer uses the redesigned shell nouns', () => {
  for (const text of Object.values(REDESIGN.en)) assert.doesNotMatch(text, /[Ss]cheduled job|messaging channel|gateway|Capabilities|profile/)
})

test('every delivery label key has a classic string matching its fallback label', () => {
  for (const d of DELIVERIES.filter(d => d.labelKey)) assert.equal(MESSAGES.en[d.labelKey], d.label)
})

test('registers both shells when the host has plugin strings, and nothing otherwise', () => {
  const calls = []
  registerStrings({ i18n: { register: (...args) => calls.push(args) } })
  assert.deepEqual(calls, [[MESSAGES, { redesign: REDESIGN }]])
  assert.doesNotThrow(() => registerStrings({}))
})
