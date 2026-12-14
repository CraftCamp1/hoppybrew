#!/usr/bin/env node
/**
 * ESLint ratchet (issue #247).
 *
 * `yarn lint` (eslint --max-warnings=0) cannot gate pull requests yet: main
 * carries a backlog of several hundred problems, almost all of them template
 * formatting. This script is the gate until that backlog is gone. It runs the
 * same lint as `yarn lint`, counts the problems and compares the count with
 * the number committed in eslint-baseline.json:
 *
 *   - more problems than the baseline  -> exit 1 (the change added some)
 *   - the same number                  -> exit 0
 *   - fewer                            -> exit 0, and says how to lower the
 *                                         baseline so the gain is kept
 *
 * The baseline only ever goes down. When it reaches 0, replace this check with
 * plain `yarn lint` and delete the script and the baseline file.
 *
 *   yarn lint:ratchet            check against the baseline
 *   yarn lint:ratchet --update   write the current counts as the new baseline
 */
import { readFileSync, writeFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { ESLint } from 'eslint'

const projectDir = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const baselinePath = resolve(projectDir, 'eslint-baseline.json')
const BASELINE_NAME = 'services/nuxt3-shadcn/eslint-baseline.json'
// Keep in step with the `lint` script in package.json.
const EXTENSIONS = ['.ts', '.tsx', '.js', '.jsx', '.vue']

const update = process.argv.includes('--update')
const inCI = !!process.env.GITHUB_ACTIONS

async function countProblems() {
  const eslint = new ESLint({ cwd: projectDir, extensions: EXTENSIONS })
  const results = await eslint.lintFiles(['.'])
  const counts = { errors: 0, warnings: 0, rules: {} }
  for (const file of results) {
    counts.errors += file.errorCount
    counts.warnings += file.warningCount
    for (const message of file.messages) {
      // Problems without a rule id are parse errors and unused disable comments.
      const rule = message.ruleId ?? '(no rule)'
      counts.rules[rule] = (counts.rules[rule] ?? 0) + 1
    }
  }
  return counts
}

const total = (counts) => counts.errors + counts.warnings
const describe = (counts) => `${total(counts)} problems (${counts.errors} errors, ${counts.warnings} warnings)`

function writeBaseline(counts) {
  const rules = Object.fromEntries(Object.entries(counts.rules).sort(([a], [b]) => a.localeCompare(b)))
  const baseline = {
    '//': 'ESLint ratchet baseline (#247). Written by `yarn lint:ratchet --update`; only ever lower it. `rules` is there to name the rule that grew when the check fails.',
    errors: counts.errors,
    warnings: counts.warnings,
    rules,
  }
  writeFileSync(baselinePath, `${JSON.stringify(baseline, null, 2)}\n`)
}

function readBaseline() {
  let baseline
  try {
    baseline = JSON.parse(readFileSync(baselinePath, 'utf8'))
  } catch (err) {
    console.error(`ESLint ratchet: cannot read ${BASELINE_NAME} (${err.message}).`)
    console.error('Create it with: cd services/nuxt3-shadcn && yarn lint:ratchet --update')
    process.exit(2)
  }
  if (!Number.isInteger(baseline.errors) || !Number.isInteger(baseline.warnings)) {
    console.error(`ESLint ratchet: ${BASELINE_NAME} needs integer "errors" and "warnings".`)
    process.exit(2)
  }
  return { errors: baseline.errors, warnings: baseline.warnings, rules: baseline.rules ?? {} }
}

const current = await countProblems()

if (update) {
  writeBaseline(current)
  console.log(`ESLint ratchet: baseline set to ${describe(current)}. Commit ${BASELINE_NAME}.`)
  process.exit(0)
}

const baseline = readBaseline()
const grown = Object.entries(current.rules)
  .map(([rule, count]) => [rule, baseline.rules[rule] ?? 0, count])
  .filter(([, before, now]) => now > before)

if (current.errors > baseline.errors || total(current) > total(baseline)) {
  const lines = [
    `ESLint ratchet FAILED: ${describe(current)}, the baseline allows ${describe(baseline)}.`,
    '',
    'This change adds lint problems. Rules with more problems than the baseline:',
    ...grown.map(([rule, before, now]) => `  ${rule}: ${before} -> ${now}`),
    '',
    'To fix (in services/nuxt3-shadcn):',
    '  yarn eslint <the files you changed>      shows the problems in those files',
    '  yarn eslint --fix <the files you changed> repairs the formatting ones',
    '',
    `Do not raise the numbers in ${BASELINE_NAME} to get past this check: the`,
    'baseline is the backlog that already existed, and it only goes down.',
  ]
  console.error(lines.join('\n'))
  if (inCI) console.log(`::error title=ESLint ratchet::${describe(current)}, the baseline allows ${describe(baseline)}. See the job log for the rules that grew.`)
  process.exit(1)
}

if (total(current) < total(baseline) || current.errors < baseline.errors) {
  const lines = [
    `ESLint ratchet OK: ${describe(current)}, down from the baseline of ${describe(baseline)}.`,
    '',
    'Lower the baseline so the improvement cannot be given back:',
    '  cd services/nuxt3-shadcn && yarn lint:ratchet --update',
    `and commit ${BASELINE_NAME}.`,
  ]
  console.log(lines.join('\n'))
  if (inCI) console.log(`::notice title=ESLint ratchet::${total(current)} problems, baseline ${total(baseline)}. Run "yarn lint:ratchet --update" in services/nuxt3-shadcn and commit ${BASELINE_NAME} to keep the gain.`)
  process.exit(0)
}

console.log(`ESLint ratchet OK: ${describe(current)}, same as the baseline.`)
if (grown.length) {
  // Same totals, different mix: not a failure, but worth seeing.
  console.log(`Rules that grew while others shrank: ${grown.map(([rule, before, now]) => `${rule} ${before} -> ${now}`).join(', ')}`)
}
