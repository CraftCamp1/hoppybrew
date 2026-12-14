/**
 * The CSV reader and writer (#548): quoted fields with commas, quotes and line
 * breaks, CRLF, a byte-order mark, and null / 0 on the way out.
 */
import { describe, expect, it } from 'vitest'

import { csvField, parseCsv, toCsv } from '@/lib/csv'

describe('parseCsv', () => {
  it('splits plain fields and records', () => {
    expect(parseCsv('a,b,c\n1,2,3')).toEqual([
      ['a', 'b', 'c'],
      ['1', '2', '3'],
    ])
  })

  it('keeps commas, doubled quotes and line breaks inside quotes', () => {
    expect(parseCsv('name,description\n"Say ""hi"", IPA","one,\ntwo\r\nthree"\n')).toEqual([
      ['name', 'description'],
      ['Say "hi", IPA', 'one,\ntwo\r\nthree'],
    ])
  })

  it('reads CRLF and lone CR line ends, and skips blank lines', () => {
    expect(parseCsv('a,b\r\n1,2\r\n\r\n3,4\r5,6\r\n')).toEqual([
      ['a', 'b'],
      ['1', '2'],
      ['3', '4'],
      ['5', '6'],
    ])
  })

  it('drops a UTF-8 byte-order mark', () => {
    expect(parseCsv('﻿Name,Code\nLager,1A')).toEqual([
      ['Name', 'Code'],
      ['Lager', '1A'],
    ])
  })

  it('keeps empty fields, a quoted empty field and a trailing empty field', () => {
    expect(parseCsv('a,,c,\n"",x\n')).toEqual([
      ['a', '', 'c', ''],
      ['', 'x'],
    ])
    expect(parseCsv('""')).toEqual([['']])
    expect(parseCsv('')).toEqual([])
  })
})

describe('csvField and toCsv', () => {
  it('writes nothing for null and undefined, and 0 as 0', () => {
    expect(csvField(null)).toBe('')
    expect(csvField(undefined)).toBe('')
    expect(csvField(0)).toBe('0')
    expect(csvField(1.05)).toBe('1.05')
  })

  it('quotes a field with a comma, a quote or a line break, and only then', () => {
    expect(csvField('plain text')).toBe('plain text')
    expect(csvField('a,b')).toBe('"a,b"')
    expect(csvField('say "hi"')).toBe('"say ""hi"""')
    expect(csvField('one\ntwo')).toBe('"one\ntwo"')
    expect(csvField('one\rtwo')).toBe('"one\rtwo"')
  })

  it('round-trips through parseCsv', () => {
    const rows = [
      ['id', 'text', 'n'],
      ['1', 'a, "b"\nc', '0'],
      ['2', '', ''],
    ]
    expect(parseCsv(toCsv(rows))).toEqual(rows)
  })
})
