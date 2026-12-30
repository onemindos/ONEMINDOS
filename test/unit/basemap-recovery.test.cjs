// SPDX-License-Identifier: Apache-2.0
const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const { test } = require('node:test');
const { recover, source, verifyArchive, verifySource } =
  require('../../.github/actions/fetch-basemap-inputs/recover.cjs');

function responses() {
  const result = { status: 'completed', conclusion: 'success', head_sha: source.revision };
  const run = {
    ...result, id: source.runId, run_attempt: source.attempt, repository: { id: source.repositoryId },
    head_repository: { id: source.repositoryId }, workflow_id: source.workflowId,
    path: source.path, event: 'workflow_dispatch', head_branch: source.branch,
  };
  const job = { ...result, id: source.jobId, name: 'basemap-inputs',
    run_id: source.runId, run_attempt: source.attempt };
  const artifact = {
    id: source.artifactId, name: source.name, created_at: source.created, expires_at: source.expires,
    size_in_bytes: source.bytes, digest: source.digest, expired: false,
    workflow_run: { id: source.runId, repository_id: source.repositoryId,
      head_repository_id: source.repositoryId, head_branch: source.branch, head_sha: source.revision },
  };
  return { run, job, artifact };
}

test('the exact pair can be recovered before its expiry and rejected at expiry', () => {
  const { run, job, artifact } = responses();
  assert.doesNotThrow(() => verifySource(run, job, artifact, Date.parse(source.expires) - 1));
  assert.throws(() => verifySource(run, job, artifact, Date.parse(source.expires)), /expired/);
  artifact.expired = true;
  assert.throws(() => verifySource(run, job, artifact, Date.parse(source.created)), /expired/);
});

test('a same-name artifact, wrong provenance, or changed digest fails closed', () => {
  for (const change of [
    x => { x.run.head_repository.id++; },
    x => { x.run.head_sha = 'other'; },
    x => { x.run.workflow_id++; },
    x => { x.run.run_attempt++; },
    x => { x.job.conclusion = 'failure'; },
    x => { x.artifact.id++; },
    x => { x.artifact.workflow_run.id++; },
    x => { x.artifact.expires_at = source.created; },
    x => { x.artifact.digest = 'sha256:other'; },
  ]) {
    const data = responses();
    change(data);
    assert.throws(() => verifySource(data.run, data.job, data.artifact, Date.parse(source.created)),
      /Unexpected basemap/);
  }
});

test('raw ZIP bytes must match their full digest even at the right length', () => {
  const original = Buffer.from('synthetic zip');
  const expected = { bytes: original.length,
    digest: 'sha256:' + createHash('sha256').update(original).digest('hex') };
  assert.deepEqual(verifyArchive(original, expected), original);
  assert.throws(() => verifyArchive(Buffer.from('modified zip!'), expected), /checksum/);
  assert.throws(() => verifyArchive(Buffer.from('short'), expected), /length/);
});

test('missing pinned artifact never reaches download or a substitute locator', async () => {
  const { run, job } = responses();
  const getArtifact = async ({ artifact_id }) => {
    assert.equal(artifact_id, source.artifactId);
    throw new Error('missing artifact');
  };
  const actions = {
    getWorkflowRunAttempt: async () => ({ data: run }),
    getJobForWorkflowRun: async () => ({ data: job }),
    getArtifact,
    downloadArtifact: async () => assert.fail('unexpected download'),
  };
  await assert.rejects(recover({ rest: { actions } },
    { payload: { repository: { id: source.repositoryId } } }, '/unused'), /missing artifact/);
});
