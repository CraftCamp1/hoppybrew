#!/usr/bin/env node
/**
 * License gate and SBOM for the frontend's shipped dependencies (#359).
 *
 * Walks the production dependency tree from services/nuxt3-shadcn/package.json
 * through node_modules (devDependencies are build tools and are not shipped),
 * checks each package's `license` against scripts/licenses/policy.json, and
 * writes a CycloneDX 1.5 SBOM. Exits 1 when a package is neither allowed nor a
 * named exception, and when an exception no longer matches anything (so a
 * removed dependency takes its exception with it).
 *
 * Usage: node scripts/licenses/check_frontend.mjs [sbom-out.json]
 * Run from the repository root, after `yarn install` in services/nuxt3-shadcn.
 */
import fs from 'node:fs'
import path from 'node:path'
import { licenseAllowed } from './spdx.mjs'

const repo = process.cwd()
const app = path.join(repo, 'services/nuxt3-shadcn')
const policyFile = process.env.LICENSE_POLICY || path.join(repo, 'scripts/licenses/policy.json')
const policy = JSON.parse(fs.readFileSync(policyFile, 'utf8'))
const sbomOut = process.argv[2]

function resolvePackage(name, from) {
  let dir = path.resolve(from)
  for (;;) {
    const candidate = path.join(dir, 'node_modules', name, 'package.json')
    if (fs.existsSync(candidate)) return candidate
    const up = path.dirname(dir)
    if (up === dir || !up.startsWith(app)) return null
    dir = up
  }
}

function licenseOf(pkg) {
  if (typeof pkg.license === 'string') return pkg.license
  if (pkg.license && typeof pkg.license.type === 'string') return pkg.license.type
  if (Array.isArray(pkg.licenses)) {
    return pkg.licenses.map((l) => (typeof l === 'string' ? l : l.type)).join(' OR ')
  }
  return 'UNKNOWN'
}

const root = JSON.parse(fs.readFileSync(path.join(app, 'package.json'), 'utf8'))
const queue = Object.keys(root.dependencies || {}).map((name) => [name, app])
const found = new Map()
const missing = []
while (queue.length) {
  const [name, from] = queue.shift()
  const file = resolvePackage(name, from)
  if (!file) {
    // An optional dependency for another platform is legitimately absent.
    missing.push(name)
    continue
  }
  if (found.has(file)) continue
  const pkg = JSON.parse(fs.readFileSync(file, 'utf8'))
  found.set(file, { name: pkg.name, version: pkg.version, license: licenseOf(pkg) })
  for (const dep of Object.keys(pkg.dependencies || {})) queue.push([dep, path.dirname(file)])
}

const packages = [...found.values()].sort((a, b) => a.name.localeCompare(b.name) || a.version.localeCompare(b.version))
const refused = []
const excepted = new Set()
for (const p of packages) {
  if (licenseAllowed(p.license, policy.allowed)) continue
  if (policy.exceptions[p.name]) {
    excepted.add(p.name)
    continue
  }
  refused.push(p)
}
// Exceptions marked `"backend": true` are the backend check's to police.
const staleFrontend = Object.keys(policy.exceptions).filter(
  (name) => !policy.exceptions[name].backend && !excepted.has(name)
)

const tally = {}
for (const p of packages) tally[p.license] = (tally[p.license] || 0) + 1
console.log(`${packages.length} shipped frontend packages`)
for (const [lic, n] of Object.entries(tally).sort((a, b) => b[1] - a[1])) console.log(`  ${String(n).padStart(4)}  ${lic}`)
for (const name of excepted) console.log(`exception: ${name} -- ${policy.exceptions[name].reason} (${policy.exceptions[name].issue})`)

if (sbomOut) {
  const sbom = {
    bomFormat: 'CycloneDX',
    specVersion: '1.5',
    version: 1,
    metadata: {
      timestamp: new Date().toISOString(),
      component: { type: 'application', name: 'hoppybrew-frontend', version: root.version || '0.0.0' },
    },
    components: packages.map((p) => ({
      type: 'library',
      name: p.name,
      version: p.version,
      purl: `pkg:npm/${p.name.startsWith('@') ? '%40' + p.name.slice(1) : p.name}@${p.version}`,
      licenses: /^[A-Za-z0-9.+-]+$/.test(p.license)
        ? [{ license: { id: p.license } }]
        : [{ expression: p.license }],
    })),
  }
  fs.writeFileSync(sbomOut, JSON.stringify(sbom, null, 2) + '\n')
  console.log(`SBOM: ${sbomOut} (${packages.length} components)`)
}

let failed = false
if (refused.length) {
  failed = true
  console.error('\nNot allowed by scripts/licenses/policy.json:')
  for (const p of refused) console.error(`  ${p.name}@${p.version}  ${p.license}`)
}
if (staleFrontend.length) {
  failed = true
  console.error(`\nException(s) that match nothing any more -- remove from policy.json: ${staleFrontend.join(', ')}`)
}
process.exit(failed ? 1 : 0)
