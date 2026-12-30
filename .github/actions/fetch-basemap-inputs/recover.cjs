// SPDX-License-Identifier: Apache-2.0
const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const { writeFile } = require('node:fs/promises');
const { join } = require('node:path');

const source = Object.freeze({
  owner: 'onemindos',
  repo: 'ONEMINDOS',
  repositoryId: 1453222341,
  workflowId: 415506587,
  path: '.github/workflows/image.yml',
  branch: 'fix/basemap-cities-download-retry',
  revision: 'ecb705f7ddcada621b8d7c85bfcda341e1f5f540',
  runId: 52695252458,
  attempt: 1,
  jobId: 163081391411,
  artifactId: 18217597084,
  name: 'basemap-inputs-1',
  created: '2026-12-30T06:31:41Z',
  expires: '2027-03-30T06:31:01Z',
  bytes: 11196079,
  digest: 'sha256:35a994b5726a27499d0d9b1622aca968ee77d4deb9eeb6bb94472b31be452fab',
});

function verifySource(run, job, artifact, now = Date.now()) {
  assert(
    run.id === source.runId && run.run_attempt === source.attempt &&
    run.repository?.id === source.repositoryId && run.head_repository?.id === source.repositoryId &&
    run.workflow_id === source.workflowId && run.path === source.path &&
    run.event === 'workflow_dispatch' && run.head_branch === source.branch &&
    run.head_sha === source.revision && run.status === 'completed' && run.conclusion === 'success',
    'Unexpected basemap producer run',
  );
  assert(
    job.id === source.jobId && job.name === 'basemap-inputs' && job.run_id === source.runId &&
    job.run_attempt === source.attempt && job.head_sha === source.revision &&
    job.status === 'completed' && job.conclusion === 'success',
    'Unexpected basemap producer job',
  );
  const association = artifact.workflow_run;
  assert(
    artifact.id === source.artifactId && artifact.name === source.name &&
    artifact.created_at === source.created && artifact.expires_at === source.expires &&
    artifact.size_in_bytes === source.bytes && artifact.digest === source.digest &&
    association?.id === source.runId && association.repository_id === source.repositoryId &&
    association.head_repository_id === source.repositoryId && association.head_branch === source.branch &&
    association.head_sha === source.revision,
    'Unexpected basemap artifact or run association',
  );
  assert(artifact.expired === false && now < Date.parse(source.expires), 'Basemap artifact has expired');
}

function verifyArchive(data, expected = source) {
  const bytes = Buffer.from(data);
  assert(bytes.length === expected.bytes, 'Unexpected basemap archive length');
  const digest = 'sha256:' + createHash('sha256').update(bytes).digest('hex');
  assert(digest === expected.digest, 'Basemap archive checksum mismatch');
  return bytes;
}

async function recover(github, context, directory) {
  assert(context.payload.repository?.id === source.repositoryId, 'Unexpected recovery repository');
  const { owner, repo } = source;
  const actions = github.rest.actions;
  const { data: run } = await actions.getWorkflowRunAttempt({
    owner, repo, run_id: source.runId, attempt_number: source.attempt,
  });
  const { data: job } = await actions.getJobForWorkflowRun({ owner, repo, job_id: source.jobId });
  const { data: artifact } = await actions.getArtifact({ owner, repo, artifact_id: source.artifactId });
  verifySource(run, job, artifact);
  // Use the supported cross-run REST download with the same job-scoped token
  // as download-artifact. Verify the archive ourselves before unpacking it.
  const { data } = await actions.downloadArtifact({
    owner, repo, artifact_id: source.artifactId, archive_format: 'zip',
  });
  await writeFile(join(directory, 'basemap-inputs.zip'), verifyArchive(data), { flag: 'wx', mode: 0o600 });
}

module.exports = { recover, source, verifyArchive, verifySource };
