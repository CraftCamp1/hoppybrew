/**
 * The server's sentences are matched word for word, so one that changes there
 * would go back to English without anybody noticing.
 */
import { readFileSync, readdirSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { afterEach, describe, expect, it } from 'vitest'
import { setLanguage } from '@/lib/translate'
import { SERVER_TEXTS, fromServer } from '@/lib/translateServer'

const backend = resolve(__dirname, '../../../backend')

const pythonIn = (dir: string): string[] =>
  readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    if (entry.isDirectory()) return /^(tests|alembic|migrations|__pycache__|\.venv|venv)$/.test(entry.name) ? [] : pythonIn(join(dir, entry.name))
    return entry.name.endsWith('.py') ? [readFileSync(join(dir, entry.name), 'utf-8')] : []
  })

describe('the server texts', () => {
  // A sentence over two lines is two literals next to each other.
  const source = pythonIn(backend).join('\n').replace(/\\"/g, '"').replace(/"\s*\n?\s*(?:\+\s*)?f?"/g, '')

  /** What the code puts together: these are looked for piece by piece. */
  const PIECED: Record<string, string[]> = {
    '{0}: {1} °C above plan': ['°C {direction} plan', '"above" if'],
    '{0}: {1} °C below plan': ['°C {direction} plan', 'else "below"'],
    '{0} °C measured, target {1} °C ({2}).': [' °C measured, target ', ' ({view[\'step\'][\'name\']})'],
    '{0} °C measured, target {1} °C.': [' °C measured, target '],
    '{0} stock items expiring within 30 days': [' stock item{', ' expiring within 30 days'],
    '{0} stock item expiring within 30 days': [' stock item{', ' expiring within 30 days'],
    'planned for {0}, {1} days ago. Move it on, or archive it if it is finished.': ['"planned for" if', ' days ago. Move it on, or archive it if it is finished.'],
    'brewed {0}, {1} days ago. Move it on, or archive it if it is finished.': ['else "brewed"', ' days ago. Move it on, or archive it if it is finished.'],
  }

  it.each(SERVER_TEXTS)('are what the backend writes: %s', (text) => {
    for (const part of PIECED[text] ?? text.split(/\{\d+(?::t)?\}/)) expect(source.includes(part), part).toBe(true)
  })

  it('are listed once', () => {
    expect(new Set(SERVER_TEXTS).size).toBe(SERVER_TEXTS.length)
  })
})

describe('fromServer', () => {
  afterEach(() => setLanguage('en'))

  it('is the sentence itself in English, and for one it does not know', () => {
    expect(fromServer('iSpindel has stopped reporting')).toBe('iSpindel has stopped reporting')
    expect(fromServer('Something new')).toBe('Something new')
    expect(fromServer('')).toBe('')
  })

  it('keeps a device name even when it matches a server message', () => {
    setLanguage('sk', { Other: 'Misc', '{0}: battery low': 'Low battery on {0}' })
    expect(fromServer('Other: battery low')).toBe('Low battery on Other')
  })

  it('translates the sentence round its values, and a value that is one of its own', () => {
    setLanguage('sk', {
      'Last reading {0}. Check the battery and the Wi-Fi.': 'Posledné meranie {0}. Skontroluj batériu a Wi-Fi.',
      '{0} h ago': 'pred {0} h',
      '{0:t} is overdue': '{0:t}: po termíne',
      'Cleanup Day': 'Upratovanie',
      '{0} stock items expiring within 30 days': { one: '{0} položka', few: '{0} položky', other: '{0} položiek' },
    })
    expect(fromServer('Last reading 3 h ago. Check the battery and the Wi-Fi.')).toBe('Posledné meranie pred 3 h. Skontroluj batériu a Wi-Fi.')
    expect(fromServer('Cleanup Day is overdue')).toBe('Upratovanie: po termíne')
    expect(fromServer('4 stock items expiring within 30 days')).toBe('4 položky')
  })
})
