import assert from 'node:assert/strict'
import { test } from 'node:test'
import { expiredTags } from './image-retention.mjs'

test('keep three releases across repositories, including rollback tags and referenced images', () => {
  const image = (Tag, CreatedAt, Repository = 'dreamcatch-web') => ({ Tag, CreatedAt, Repository, ID: Tag })
  const images = [
    image('before-a-20261216', '01'), image('verify-a-20261216', '12'),
    image('a-20261216', '11', 'dreamcatch-api'), image('verify-b-20261216', '10'),
    image('verify-c-20261216', '09'), image('verify-d-20261216', '08'),
    image('before-d-20261216', '07'), image('local', '00'),
    image('keep-20260101', '00', 'unrelated'), image('baseline', '00'),
  ]
  const expired = expiredTags(images, new Set(['before-d-20261216']))
  assert.deepEqual(expired.map(tag => tag.ref), ['dreamcatch-web:verify-d-20261216'])
  assert.deepEqual(expiredTags(images.slice(0, 5), new Set()), [])
})
