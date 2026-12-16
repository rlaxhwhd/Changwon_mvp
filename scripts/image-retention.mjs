import { execFileSync } from 'node:child_process'

export function expiredTags(images, used) {
  const groups = new Map()
  for (const { Repository, Tag, ID, CreatedAt } of images) {
    if (!/^dreamcatch-(web|api)$/.test(Repository)) continue
    const key = Tag.replace(/^(before|verify)-/, '')
    const date = key.match(/^[a-z0-9][a-z0-9._-]*-(20\d{6})$/)?.[1]
    if (!date) continue
    const group = groups.get(key) ?? { time: '', tags: [] }
    // The before tag can point to an older build. Rank by release date first.
    const time = date + CreatedAt
    if (time > group.time) group.time = time
    group.tags.push({ ref: Repository + ':' + Tag, id: ID })
    groups.set(key, group)
  }
  return [...groups.values()].sort((a, b) => b.time.localeCompare(a.time))
    .slice(3).flatMap(group => group.tags).filter(tag => !used.has(tag.id))
}

export function cleanImages(apply = false) {
  const docker = (...args) => execFileSync('docker', args, { encoding: 'utf8' }).trim()
  if (process.env.DOCKER_HOST || docker('context', 'inspect', '--format', '{{.Endpoints.docker.Host}}')
      !== 'npipe:////./pipe/dockerDesktopLinuxEngine') {
    console.warn('Skipping image cleanup outside local Docker Desktop.')
    return
  }
  const lines = output => output.split(/\r?\n/).filter(Boolean)
  const images = lines(docker('image', 'ls', '--no-trunc', '--format', '{{json .}}')).map(line => JSON.parse(line))
  const containers = lines(docker('ps', '-aq', '--no-trunc'))
  const used = new Set(containers.length
    ? lines(docker('container', 'inspect', '--format', '{{.Image}}', ...containers)) : [])
  for (const { ref, id } of expiredTags(images, used)) {
    if (!apply) console.log('Would remove', ref)
    else if (docker('image', 'inspect', '--format', '{{.Id}}', ref) === id) {
      docker('image', 'rm', '--no-prune', ref)
      console.log('Removed', ref)
    }
  }
}

if (import.meta.main) cleanImages(process.argv.includes('--apply'))
